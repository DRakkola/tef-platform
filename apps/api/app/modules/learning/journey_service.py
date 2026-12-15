"""Canonical next actions, durable plans, practice orchestration and review scheduling."""

import datetime as dt
import hashlib
import json
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import contains_eager, selectinload

from app.core.exceptions import AppException
from app.core.metrics import metrics
from app.modules.admin.models import ExerciseVersion
from app.modules.assessments.diagnostic_report import (
    DIAGNOSTIC_PRACTICE_THRESHOLD,
    build_diagnostic_report,
    load_diagnostic_result_questions,
)
from app.modules.assessments.enums import AssessmentType, AttemptStatus
from app.modules.assessments.models import Assessment, Attempt, AttemptAnswer, AttemptScore
from app.modules.billing.learning_access import ORAL_PRACTICE, LearningAccess, utc, zone
from app.modules.learning.journey_models import (
    LearningCompletion,
    LearningPracticeItem,
    LearningPracticeSession,
    QuickPracticeLaunch,
    ReviewOutcome,
    StudyPlan,
    StudyTask,
)
from app.modules.learning.journey_schemas import (
    PracticeDay,
    ReadingDiagnosticSummary,
    ReadingPracticePriority,
)
from app.modules.learning.models import (
    Exercise,
    ExerciseAttempt,
    ExerciseSkill,
    ReadinessProfile,
    SkillEvidence,
    SpacedReviewItem,
)
from app.modules.learning.practice_progress import comparable_trend
from app.modules.learning.readiness_engine import ReadinessEngine
from app.modules.speaking.studio import practice_filter
from app.modules.users.models import User

MODALITIES = ("reading", "listening", "writing", "speaking")
DISCLAIMER = "Estimations d’entraînement fondées sur les activités observées, sans valeur de certification officielle TEF."


class JourneyService:
    @staticmethod
    async def lock_user(db, user_id):
        await db.scalar(select(User.id).where(User.id == user_id).with_for_update())

    @staticmethod
    async def baseline(db, user_id):
        attempts = (
            await db.scalars(
                select(Attempt)
                .join(Attempt.assessment)
                .join(Attempt.score)
                .options(contains_eager(Attempt.assessment), contains_eager(Attempt.score))
                .where(
                    AttemptScore.estimated_level.is_not(None),
                    Attempt.user_id == user_id,
                    Assessment.is_diagnostic.is_(True),
                    Attempt.status == AttemptStatus.SUBMITTED,
                )
                .order_by(Attempt.submitted_at.desc())
                .limit(20)
            )
        ).all()
        for attempt in attempts:
            count = (
                await db.scalar(
                    select(func.count())
                    .select_from(AttemptAnswer)
                    .where(AttemptAnswer.attempt_id == attempt.id)
                )
                or 0
            )
            if count >= (attempt.assessment.adaptive_config or {}).get("min_items", 10):
                return attempt
        return None

    @staticmethod
    async def reading_diagnostic_summary(
        db, attempt: Attempt | None
    ) -> ReadingDiagnosticSummary | None:
        if (
            attempt is None
            or attempt.assessment.assessment_type != AssessmentType.READING
            or attempt.score is None
        ):
            return None
        answers = {
            answer.question_id: answer
            for answer in await db.scalars(
                select(AttemptAnswer)
                .where(AttemptAnswer.attempt_id == attempt.id)
                .options(selectinload(AttemptAnswer.question_version))
            )
        }
        questions = await load_diagnostic_result_questions(db, attempt.id, answers)
        report = build_diagnostic_report(attempt, questions, answers)
        if not report.complete or not report.estimated_level_label:
            return None
        scored_skills = attempt.score.skill_scores or {}
        priorities = sorted(
            (
                skill
                for skill in report.assessed_skills
                if skill.independent_documents >= 2
                and str(skill.skill_id) in scored_skills
                and skill.name != str(skill.skill_id)
                and skill.percentage < DIAGNOSTIC_PRACTICE_THRESHOLD
            ),
            key=lambda skill: (skill.percentage, -skill.independent_documents, skill.name),
        )
        return ReadingDiagnosticSummary(
            attempt_id=attempt.id,
            estimated_level_label=report.estimated_level_label,
            practice_priorities=[
                ReadingPracticePriority(skill_id=skill.skill_id, skill_name=skill.name)
                for skill in priorities[:3]
            ],
        )

    @staticmethod
    def path(kind, entity_id):
        return {
            "exercise": f"/practice/start?exercise={entity_id}",
            "assessment": f"/assessments/{entity_id}",
            "diagnostic": "/diagnostic",
            "review": f"/practice/reviews?item={entity_id}",
            "writing": f"/writing/tasks/{entity_id}",
            "speaking": f"/speaking?scenario={entity_id}",
        }.get(kind, "/practice")

    @classmethod
    def task_path(cls, task):
        if task.status == "completed" and task.completed_source_id:
            reference = task.completed_source_id
            return {
                "exercise": f"/practice/attempts/{reference}",
                "diagnostic": f"/diagnostic/{reference}/results",
                "assessment": f"/attempts/{reference}/results",
                "writing": f"/writing/{reference}/result",
                "speaking": f"/speaking/sessions/{reference}",
            }.get(task.entity_type, cls.path(task.entity_type, task.entity_id))
        return cls.path(task.entity_type, task.entity_id)

    @staticmethod
    async def review_context(db, review):
        """Resolve an owned review to published practice in its original modality."""
        from app.modules.assessments.models import Question, Stimulus

        modality = None
        if review.entity_type == "exercise":
            modality = await db.scalar(
                select(Exercise.domain).where(Exercise.id == review.entity_id)
            )
        elif review.entity_type == "question":
            modality = await db.scalar(
                select(Stimulus.modality)
                .join(Question, Question.stimulus_id == Stimulus.id)
                .where(Question.id == review.entity_id)
            )
        if modality not in ("reading", "listening"):
            evidence = await db.scalar(
                select(SkillEvidence)
                .where(
                    SkillEvidence.student_id == review.user_id,
                    SkillEvidence.skill_id == review.skill_id,
                )
                .order_by(SkillEvidence.observed_at.desc())
                .limit(1)
            )
            modality = (evidence.metadata_payload or {}).get("modality") if evidence else None
        modality = modality if modality in ("reading", "listening") else "reading"
        query = select(Exercise.id).where(
            Exercise.is_published.is_(True),
            Exercise.domain == modality,
            Exercise.response_type == "single_choice",
        )
        query = (
            query.where(Exercise.id == review.entity_id)
            if review.entity_type == "exercise"
            else query.where(Exercise.skills.any(ExerciseSkill.skill_id == review.skill_id))
        )
        available = await db.scalar(query.order_by(Exercise.id).limit(1))
        path = f"/practice/start?modality={modality}&review={review.id}" if available else None
        return modality, path

    @classmethod
    async def plan(cls, db, user, *, adapt=False, budget_override=None):
        await cls.lock_user(db, user.id)
        profile = await LearningAccess.profile(db, user.id)
        tz = zone(profile.timezone if profile else "UTC")
        day = dt.datetime.now(dt.UTC).astimezone(tz).date()
        budget = budget_override or (profile.daily_minutes_available if profile else 30)
        last_activity = await db.scalar(
            select(func.max(LearningCompletion.created_at)).where(
                LearningCompletion.user_id == user.id, LearningCompletion.source_type != "feedback"
            )
        )
        if last_activity and (dt.datetime.now(dt.UTC) - utc(last_activity)).days >= 7:
            budget = min(budget, 15)
        budget = min((15, 30, 45, 60), key=lambda value: abs(value - budget))
        plan = await db.scalar(
            select(StudyPlan).where(StudyPlan.user_id == user.id, StudyPlan.local_date == day)
        )
        if plan is None:
            plan = StudyPlan(
                user_id=user.id, local_date=day, timezone=str(tz), budget_minutes=budget
            )
            db.add(plan)
            await db.flush()
            adapt = True
        if plan.budget_minutes != budget or plan.timezone != str(tz):
            adapt = True
            plan.timezone = str(tz)
        tasks = list(
            (
                await db.scalars(
                    select(StudyTask)
                    .where(StudyTask.plan_id == plan.id)
                    .order_by(StudyTask.position)
                )
            ).all()
        )
        practice_access = await LearningAccess.decision(db, user, "exercises")
        pending_exercises = [
            task for task in tasks if task.entity_type == "exercise" and task.status == "pending"
        ]
        if pending_exercises:
            published = set(
                (
                    await db.scalars(
                        select(Exercise.id).where(
                            Exercise.id.in_([task.entity_id for task in pending_exercises]),
                            Exercise.is_published.is_(True),
                        )
                    )
                ).all()
            )
            if len(published) != len(pending_exercises) or (
                not practice_access["unlimited"]
                and len(pending_exercises) > (practice_access["remaining"] or 0)
            ):
                adapt = True
        baseline = await cls.baseline(db, user.id)
        if baseline:
            for task in tasks:
                if task.entity_type == "diagnostic" and task.status in ("pending", "started"):
                    task.status = "completed"
                    task.completed_source_id = baseline.id
        if adapt:
            retained = [task for task in tasks if task.status in ("started", "completed")]
            for task in tasks:
                if task.status == "pending":
                    task.status = "replaced"
                    task.replacement_reason = (
                        "Plan ajusté aux objectifs, au temps disponible et au contenu publié."
                    )
            plan.budget_minutes = max(budget, sum(task.minutes for task in retained))
            plan.revision += 1
            allocated = sum(task.minutes for task in retained)
            used = {
                (task.entity_type, task.entity_id)
                for task in tasks
                if task.status in ("started", "completed", "dismissed")
            }
            candidates = []
            baseline = await cls.baseline(db, user.id)
            diagnostic_id = await db.scalar(
                select(Assessment.id)
                .where(Assessment.is_diagnostic.is_(True), Assessment.is_published.is_(True))
                .order_by(Assessment.created_at.desc())
                .limit(1)
            )
            if baseline is None and diagnostic_id:
                candidates.append(
                    (
                        "diagnostic",
                        diagnostic_id,
                        "Votre premier bilan de lecture",
                        "Établissez un point de départ avant de personnaliser votre entraînement.",
                        "reading",
                        10,
                    )
                )
            else:
                reviews = (
                    await db.scalars(
                        select(SpacedReviewItem)
                        .where(
                            SpacedReviewItem.user_id == user.id,
                            SpacedReviewItem.entity_type != "concept",
                            SpacedReviewItem.next_review_at <= dt.datetime.now(dt.UTC),
                        )
                        .order_by(SpacedReviewItem.next_review_at)
                        .limit(2)
                    )
                ).all()
                for review in reviews:
                    review_modality, _ = await cls.review_context(db, review)
                    candidates.append(
                        (
                            "review",
                            review.id,
                            "Revoir une erreur",
                            "Une révision est prévue pour consolider cet acquis.",
                            review_modality,
                            3,
                        )
                    )
            access = practice_access
            capacity = (
                10
                if access["unlimited"]
                else max(
                    0,
                    min(10, access["remaining"] or 0)
                    - sum(
                        task.entity_type == "exercise" and task.status == "started"
                        for task in retained
                    ),
                )
            )
            seen = (
                select(ExerciseAttempt.exercise_id)
                .where(ExerciseAttempt.user_id == user.id)
                .distinct()
            )
            # Prioritize genuinely unseen material; previous corrections remain available separately.
            exercise_rows = (
                await db.scalars(
                    select(Exercise)
                    .where(
                        Exercise.is_published.is_(True),
                        Exercise.domain.in_(["reading", "listening"]),
                        Exercise.response_type == "single_choice",
                    )
                    .options(selectinload(Exercise.skills).selectinload(ExerciseSkill.skill))
                    .order_by(Exercise.id.in_(seen), Exercise.difficulty, Exercise.id)
                    .limit(100)
                )
            ).all()
            projected = await db.scalar(
                select(ReadinessProfile).where(ReadinessProfile.student_id == user.id)
            )
            modality_estimates = (
                (projected.summary_skills or {}).get("_modalities", {}) if projected else {}
            )

            from .unified import active as profile_active
            from .unified import priorities

            focus_drills = await priorities(db, user.id) if profile_active() else []
            focus_skills = {d.data.get("skill") for d in focus_drills}

            def rank(exercise):
                if any(str(tag.skill_id) in focus_skills for tag in exercise.skills):
                    return -1
                tags = [
                    modality_estimates.get(exercise.domain, {}).get(str(tag.skill_id))
                    for tag in exercise.skills
                ]
                return min(
                    (
                        tag["estimate"]
                        for tag in tags
                        if tag and not tag["insufficient_data"] and tag["estimate"] is not None
                    ),
                    default=101,
                )

            exercise_rows.sort(key=rank)
            focus = (
                (profile.learning_preferences or {}).get("focus_areas", ["reading", "listening"])
                if profile
                else ["reading", "listening"]
            )
            focus = [*focus, *(d.modality for d in focus_drills)]
            if "writing" in focus:
                from app.modules.writing.models import WritingTask

                writing = await db.scalar(
                    select(WritingTask)
                    .where(
                        WritingTask.is_published.is_(True),
                        WritingTask.duration_minutes <= budget - allocated,
                    )
                    .order_by(WritingTask.duration_minutes, WritingTask.id)
                    .limit(1)
                )
                if writing:
                    candidates.append(
                        (
                            "writing",
                            writing.id,
                            writing.title,
                            "Une production écrite adaptée à votre objectif.",
                            "writing",
                            writing.duration_minutes,
                        )
                    )
            if "speaking" in focus and budget - allocated >= 25:
                from app.modules.admin.speaking_scenario_models import SpeakingScenario

                speaking_feature = (
                    ORAL_PRACTICE
                    if await LearningAccess.uses_oral_minutes(db, user)
                    else "ai_speaking"
                )
                speaking_access = await LearningAccess.decision(db, user, speaking_feature)
                scenario = await db.scalar(
                    select(SpeakingScenario)
                    .where(await practice_filter(db))
                    .order_by(SpeakingScenario.id)
                    .limit(1)
                )
                if speaking_access["allowed"] and scenario:
                    candidates.append(
                        (
                            "speaking",
                            scenario.id,
                            scenario.title,
                            "Un scénario oral publié, avec un retour après la session.",
                            "speaking",
                            25,
                        )
                    )
            exercise_rows.sort(key=lambda ex: (ex.domain not in focus, rank(ex)))
            for exercise in exercise_rows[:capacity]:
                reason = (
                    "Pratique ciblée sur les compétences observées."
                    if rank(exercise) <= 70
                    else "De nouvelles questions pour compléter et consolider vos observations."
                )
                candidates.append(
                    ("exercise", exercise.id, exercise.title, reason, exercise.domain, 3)
                )
            for kind, entity_id, title, reason, modality, minutes in candidates:
                if allocated + minutes > plan.budget_minutes or (kind, entity_id) in used:
                    continue
                task = StudyTask(
                    plan_id=plan.id,
                    entity_type=kind,
                    entity_id=entity_id,
                    title=title,
                    reason=reason,
                    modality=modality,
                    minutes=minutes,
                    position=len(tasks),
                )
                db.add(task)
                tasks.append(task)
                used.add((kind, entity_id))
                allocated += minutes
            await db.flush()
        active = [task for task in tasks if task.status not in ("replaced", "dismissed")]
        completed = sum(task.status == "completed" for task in active)
        return {
            "id": plan.id,
            "date": day.isoformat(),
            "timezone": plan.timezone,
            "revision": plan.revision,
            "daily_minutes_available": plan.budget_minutes,
            "estimated_minutes_total": sum(task.minutes for task in active),
            "total_estimated_minutes": sum(task.minutes for task in active),
            "total_tasks": len(active),
            "completed_tasks": completed,
            "total_count": len(active),
            "completed_count": completed,
            "completion_percentage": round(100 * completed / len(active), 1) if active else 0,
            "tasks": [
                {
                    "id": str(task.id),
                    "title": task.title,
                    "description": task.reason,
                    "task_type": task.entity_type,
                    "target_entity_id": task.entity_id,
                    "skill_name": "",
                    "modality": task.modality,
                    "estimated_minutes": task.minutes,
                    "priority": "high" if index == 0 else "normal",
                    "status": task.status,
                    "is_completed": task.status == "completed",
                    "path": cls.task_path(task),
                    "completed_source_id": task.completed_source_id,
                    "replacement_reason": task.replacement_reason,
                }
                for index, task in enumerate(active)
            ],
            "unavailable_reason": "Aucune activité publiée accessible pour ce plan. Vos résultats et corrections restent disponibles."
            if not active
            else None,
        }

    @classmethod
    async def started(cls, db, user_id, kind, entity_id):
        profile = await LearningAccess.profile(db, user_id)
        day = (
            dt.datetime.now(dt.UTC).astimezone(zone(profile.timezone if profile else "UTC")).date()
        )
        tasks = (
            await db.scalars(
                select(StudyTask)
                .join(StudyPlan)
                .where(
                    StudyPlan.user_id == user_id,
                    StudyPlan.local_date == day,
                    StudyTask.entity_type == kind,
                    StudyTask.entity_id == entity_id,
                    StudyTask.status == "pending",
                )
            )
        ).all()
        for task in tasks:
            task.status = "started"
        await db.flush()

    @classmethod
    async def complete(cls, db, user_id, kind, source_id, entity_id, modality):
        existing = await db.scalar(
            select(LearningCompletion).where(
                LearningCompletion.user_id == user_id,
                LearningCompletion.source_type == kind,
                LearningCompletion.source_id == source_id,
            )
        )
        if existing:
            return existing
        profile = await LearningAccess.profile(db, user_id)
        now = dt.datetime.now(dt.UTC)
        day = now.astimezone(zone(profile.timezone if profile else "UTC")).date()
        event = LearningCompletion(
            user_id=user_id,
            source_type=kind,
            source_id=source_id,
            entity_id=entity_id,
            modality=modality,
            local_date=day,
        )
        db.add(event)
        await db.flush()
        tasks = (
            await db.scalars(
                select(StudyTask)
                .join(StudyPlan)
                .where(
                    StudyPlan.user_id == user_id,
                    StudyPlan.local_date == day,
                    StudyTask.entity_type
                    == {"writing_submission": "writing", "speaking_session": "speaking"}.get(
                        kind, kind
                    ),
                    StudyTask.entity_id == entity_id,
                    StudyTask.status.in_(["pending", "started"]),
                )
            )
        ).all()
        for task in tasks:
            task.status = "completed"
            task.completed_source_id = source_id
        metrics.inc(
            "learning_activity_completed_total", labels={"kind": kind, "modality": modality}
        )
        if kind == "diagnostic":
            metrics.inc("learning_activation_total")
        if kind == "exercise":
            count = await db.scalar(
                select(func.count())
                .select_from(LearningCompletion)
                .where(
                    LearningCompletion.user_id == user_id,
                    LearningCompletion.source_type == "exercise",
                )
            )
            if count == 1:
                metrics.inc("learning_first_practice_total")
            previous_day = await db.scalar(
                select(LearningCompletion.id)
                .where(
                    LearningCompletion.user_id == user_id,
                    LearningCompletion.source_type == "exercise",
                    LearningCompletion.local_date < day,
                )
                .limit(1)
            )
            if previous_day:
                metrics.inc("learning_return_practice_total")
        return event

    @staticmethod
    async def snapshot(db, exercise):
        version = await db.scalar(
            select(ExerciseVersion).where(
                ExerciseVersion.exercise_id == exercise.id,
                ExerciseVersion.version == exercise.version,
            )
        )
        if version:
            return version
        version = ExerciseVersion(
            exercise_id=exercise.id,
            version=exercise.version,
            title=exercise.title,
            instructions=exercise.instructions,
            category=exercise.category.value,
            domain=exercise.domain,
            level=exercise.level,
            difficulty=exercise.difficulty,
            prompt=exercise.prompt,
            explanation=exercise.explanation,
            points=exercise.points,
            options_payload=exercise.options_payload,
            response_type=exercise.response_type,
            passage_text=exercise.passage_text,
            media_url=exercise.media_url,
        )
        db.add(version)
        await db.flush()
        return version

    @staticmethod
    async def active_quick_round(db, user_id):
        return await db.scalar(
            select(LearningPracticeSession)
            .where(
                LearningPracticeSession.user_id == user_id,
                LearningPracticeSession.mode == "quick",
                LearningPracticeSession.status == "started",
            )
            .order_by(LearningPracticeSession.created_at.desc())
            .limit(1)
        )

    @classmethod
    async def start_session(cls, db, user, body, *, quick=False):
        await cls.lock_user(db, user.id)
        mode = "quick" if quick else "standard"
        signature = hashlib.sha256(
            json.dumps(body.model_dump(mode="json"), sort_keys=True).encode()
        ).hexdigest()
        existing = await db.scalar(
            select(LearningPracticeSession).where(
                LearningPracticeSession.user_id == user.id,
                LearningPracticeSession.request_key == body.request_key,
            )
        )
        if existing:
            if existing.request_signature != signature or existing.mode != mode:
                raise AppException(
                    "La clé de session a déjà été utilisée avec un autre contenu.",
                    "IDEMPOTENCY_PAYLOAD_MISMATCH",
                    409,
                )
            return await cls.session(db, user.id, existing.id)
        launch = await db.get(QuickPracticeLaunch, (user.id, body.request_key))
        if launch:
            if not quick:
                raise AppException(
                    "La clé de session a déjà été utilisée avec un autre contenu.",
                    "IDEMPOTENCY_PAYLOAD_MISMATCH",
                    409,
                )
            return await cls.session(db, user.id, launch.session_id)
        if quick and (active := await cls.active_quick_round(db, user.id)):
            db.add(
                QuickPracticeLaunch(
                    user_id=user.id, request_key=body.request_key, session_id=active.id
                )
            )
            return await cls.session(db, user.id, active.id)
        task = None
        if body.task_id:
            task = await db.scalar(
                select(StudyTask)
                .join(StudyPlan)
                .where(
                    StudyTask.id == body.task_id,
                    StudyPlan.user_id == user.id,
                    StudyTask.entity_type == "exercise",
                    StudyTask.status != "replaced",
                )
            )
            if not task:
                raise AppException("Activité introuvable.", "TASK_NOT_FOUND", 404)
        access = await LearningAccess.decision(db, user, "exercises")
        remaining = sum(
            access.get(key) or 0 for key in ("remaining", "pack_remaining", "referral_remaining")
        )
        count = min(body.count, 10 if access["unlimited"] else remaining)
        if count == 0:
            raise AppException(
                "Votre allocation du jour est épuisée.", "LEARNING_LIMIT_REACHED", 402
            )
        review = None
        if body.review_id:
            review = await db.scalar(
                select(SpacedReviewItem).where(
                    SpacedReviewItem.id == body.review_id,
                    SpacedReviewItem.user_id == user.id,
                    SpacedReviewItem.entity_type != "concept",
                )
            )
            if not review:
                raise AppException("Révision introuvable.", "REVIEW_NOT_FOUND", 404)
        exercise_id = (
            review.entity_id
            if review and review.entity_type == "exercise"
            else task.entity_id
            if task
            else body.exercise_id
        )
        review_modality = (await cls.review_context(db, review))[0] if review else body.modality
        stmt = (
            select(Exercise)
            .where(
                Exercise.is_published.is_(True),
                Exercise.domain == (task.modality if task else review_modality),
                Exercise.response_type == "single_choice",
            )
            .options(selectinload(Exercise.skills).selectinload(ExerciseSkill.skill))
        )
        if exercise_id:
            stmt = stmt.where(Exercise.id == exercise_id)
        target_skill = (
            review.skill_id if review and review.entity_type != "exercise" else body.skill_id
        )
        if target_skill:
            stmt = stmt.where(Exercise.skills.any(ExerciseSkill.skill_id == target_skill))
        seen = select(ExerciseAttempt.exercise_id).where(ExerciseAttempt.user_id == user.id)
        if quick:
            from app.modules.learning.practice_catalog import quick_cards

            cards = await quick_cards(db, user.id, count)
        else:
            exercises = await db.scalars(
                stmt.order_by(Exercise.id.in_(seen), Exercise.difficulty, Exercise.id).limit(count)
            )
            cards = [(exercise, False) for exercise in exercises]
        if not cards:
            metrics.inc("learning_broken_recommendation_total")
            raise AppException(
                "Aucun exercice publié ne correspond à cette activité.", "NO_PRACTICE_CONTENT", 404
            )
        common_skills = set.intersection(
            *({tag.skill_id for tag in exercise.skills} for exercise, _ in cards)
        )
        focus_skill = body.skill_id or (
            next(iter(common_skills)) if len(common_skills) == 1 else None
        )
        session = LearningPracticeSession(
            user_id=user.id,
            request_key=body.request_key,
            request_signature=signature,
            modality=cards[0][0].domain,
            mode=mode,
            skill_id=focus_skill,
            task_id=body.task_id,
            review_id=body.review_id,
        )
        db.add(session)
        await db.flush()
        for index, (exercise, is_review) in enumerate(cards):
            await cls.started(db, user.id, "exercise", exercise.id)
            version = await cls.snapshot(db, exercise)
            db.add(
                LearningPracticeItem(
                    session_id=session.id,
                    exercise_id=exercise.id,
                    version_id=version.id,
                    position=index,
                    is_review=is_review,
                    skill_tags=[
                        {
                            "id": str(tag.skill_id),
                            "weight": tag.weight,
                            "role": getattr(tag.role, "value", tag.role),
                            "context": tag.context,
                            "name": tag.skill.name if tag.skill else "",
                        }
                        for tag in exercise.skills
                    ],
                )
            )
        if task and task.status == "pending":
            task.status = "started"
        await db.flush()
        return await cls.session(db, user.id, session.id)

    @classmethod
    async def session(cls, db, user_id, session_id):
        session = await db.scalar(
            select(LearningPracticeSession).where(
                LearningPracticeSession.id == session_id, LearningPracticeSession.user_id == user_id
            )
        )
        if not session:
            raise AppException("Session introuvable.", "PRACTICE_SESSION_NOT_FOUND", 404)
        from app.modules.learning.service import LearningService

        rows = (
            await db.execute(
                select(LearningPracticeItem, ExerciseVersion)
                .join(ExerciseVersion, ExerciseVersion.id == LearningPracticeItem.version_id)
                .where(LearningPracticeItem.session_id == session.id)
                .order_by(LearningPracticeItem.position)
                .limit(10)
            )
        ).all()
        items = []
        for item, version in rows:
            result = None
            if item.attempt_id:
                attempt = await db.scalar(
                    select(ExerciseAttempt)
                    .where(ExerciseAttempt.id == item.attempt_id)
                    .options(selectinload(ExerciseAttempt.exercise_version))
                )
                result = LearningService._format_exercise_attempt_result(attempt)
            question = {
                "id": str(item.exercise_id),
                "title": version.title,
                "prompt": version.prompt,
                "instructions": version.instructions,
                "passage_text": version.passage_text,
                "media_url": version.media_url,
                "modality": version.domain,
                "level": version.level,
                "points": version.points,
                "skills": [tag["name"] for tag in item.skill_tags],
                "options": [
                    {"content": option.get("content", ""), "order_index": index}
                    for index, option in enumerate(version.options_payload)
                ],
            }
            items.append(
                {
                    "id": item.id,
                    "exercise_id": item.exercise_id,
                    "position": item.position,
                    "answered": item.attempt_id is not None,
                    "is_review": item.is_review,
                    "question": question,
                    "result": result,
                }
            )
        return {
            "id": session.id,
            "skill_id": session.skill_id
            or (
                uuid.UUID(rows[0][0].skill_tags[0]["id"])
                if rows and rows[0][0].skill_tags
                else None
            ),
            "review_id": session.review_id,
            "modality": session.modality,
            "mode": session.mode,
            "status": session.status,
            "answered_count": sum(item["answered"] for item in items),
            "total_questions": len(items),
            "items": items,
        }

    @classmethod
    async def answer(cls, db, user, session_id, body):
        await cls.lock_user(db, user.id)
        session = await db.scalar(
            select(LearningPracticeSession)
            .where(
                LearningPracticeSession.id == session_id, LearningPracticeSession.user_id == user.id
            )
            .with_for_update()
        )
        if not session:
            raise AppException("Session introuvable.", "PRACTICE_SESSION_NOT_FOUND", 404)
        item = await db.scalar(
            select(LearningPracticeItem).where(
                LearningPracticeItem.session_id == session.id,
                LearningPracticeItem.id == body.item_id,
            )
        )
        if not item:
            raise AppException("Question introuvable.", "INVALID_PRACTICE_ITEM", 404)
        from app.modules.learning.schemas import ExerciseAttemptRequest
        from app.modules.learning.service import LearningService

        response = await LearningService.submit_exercise_attempt(
            db,
            item.exercise_id,
            user.id,
            ExerciseAttemptRequest(
                selected_option_index=body.selected_option_index, user_response=body.user_response
            ),
            idempotency_key=f"session:{session.id}:{item.id}",
            pinned_version_id=item.version_id,
            pinned_tags=item.skill_tags,
        )
        if (
            session.review_id
            and item.attempt_id is None
            and not await db.scalar(
                select(ReviewOutcome.id).where(
                    ReviewOutcome.user_id == user.id,
                    ReviewOutcome.request_key == f"session-review:{session.id}",
                )
            )
        ):
            from app.modules.learning.journey_schemas import ReviewRequest

            await cls.review(
                db,
                user,
                session.review_id,
                ReviewRequest(
                    request_key=f"session-review:{session.id}",
                    outcome="retrieved" if response["is_correct"] else "failed",
                    attempt_id=response["id"],
                ),
            )
        item.attempt_id = response["id"]
        await db.flush()
        unanswered = await db.scalar(
            select(func.count())
            .select_from(LearningPracticeItem)
            .where(
                LearningPracticeItem.session_id == session.id,
                LearningPracticeItem.attempt_id.is_(None),
            )
        )
        if not unanswered:
            session.status = "completed"
        return await cls.session(db, user.id, session.id)

    @classmethod
    async def schedule_mistake(cls, db, user_id, exercise_id, skill_id, kind="exercise"):
        row = await db.scalar(
            select(SpacedReviewItem).where(
                SpacedReviewItem.user_id == user_id,
                SpacedReviewItem.entity_type == kind,
                SpacedReviewItem.entity_id == exercise_id,
            )
        )
        if not row:
            row = SpacedReviewItem(
                user_id=user_id, entity_type=kind, entity_id=exercise_id, skill_id=skill_id
            )
            db.add(row)
        row.review_interval_days = 1
        row.next_review_at = dt.datetime.now(dt.UTC) + dt.timedelta(days=1)
        await db.flush()

    @classmethod
    async def review(cls, db, user, review_id, body):
        await cls.lock_user(db, user.id)
        row = await db.scalar(
            select(SpacedReviewItem)
            .where(
                SpacedReviewItem.id == review_id,
                SpacedReviewItem.user_id == user.id,
                SpacedReviewItem.entity_type != "concept",
            )
            .with_for_update()
        )
        if not row:
            raise AppException("Révision introuvable.", "REVIEW_NOT_FOUND", 404)
        existing = await db.scalar(
            select(ReviewOutcome).where(
                ReviewOutcome.user_id == user.id, ReviewOutcome.request_key == body.request_key
            )
        )
        if existing:
            if (
                existing.review_id != review_id
                or existing.outcome != body.outcome
                or existing.attempt_id != body.attempt_id
            ):
                raise AppException(
                    "Cette requête de révision a déjà été utilisée.",
                    "IDEMPOTENCY_PAYLOAD_MISMATCH",
                    409,
                )
            return
        if body.outcome != "viewed":
            attempt = await db.scalar(
                select(ExerciseAttempt).where(
                    ExerciseAttempt.id == body.attempt_id,
                    ExerciseAttempt.user_id == user.id,
                    (ExerciseAttempt.exercise_id == row.entity_id)
                    if row.entity_type == "exercise"
                    else ExerciseAttempt.exercise_id.in_(
                        select(ExerciseSkill.exercise_id).where(
                            ExerciseSkill.skill_id == row.skill_id
                        )
                    ),
                )
            )
            if (
                not attempt
                or utc(attempt.attempted_at) <= utc(row.last_reviewed_at or row.created_at)
                or bool(attempt.is_correct) != (body.outcome == "retrieved")
            ):
                raise AppException(
                    "Une nouvelle tentative vérifiée est nécessaire.",
                    "REVIEW_ATTEMPT_REQUIRED",
                    422,
                )
            if (
                row.last_reviewed_at
                and utc(row.last_reviewed_at).date() == dt.datetime.now(dt.UTC).date()
            ):
                return
            intervals = [1, 3, 7, 14]
            row.review_count += 1
            row.review_interval_days = (
                intervals[min(row.review_count, 3)] if attempt.is_correct else 1
            )
            if not attempt.is_correct:
                row.review_count = 0
            row.next_review_at = dt.datetime.now(dt.UTC) + dt.timedelta(
                days=row.review_interval_days
            )
            row.last_reviewed_at = dt.datetime.now(dt.UTC)
        db.add(
            ReviewOutcome(
                user_id=user.id,
                review_id=row.id,
                request_key=body.request_key,
                outcome=body.outcome,
                attempt_id=body.attempt_id,
            )
        )
        modality, _ = await cls.review_context(db, row)
        await cls.complete(db, user.id, "review", uuid.uuid4(), row.id, modality)
        await db.flush()

    @staticmethod
    async def practice_week(db, user_id, now: dt.datetime, timezone: str) -> list[PracticeDay]:
        today = now.astimezone(zone(timezone)).date()
        first_day = today - dt.timedelta(days=6)
        practiced_dates = set(
            await db.scalars(
                select(LearningCompletion.local_date)
                .where(
                    LearningCompletion.user_id == user_id,
                    LearningCompletion.local_date.between(first_day, today),
                    LearningCompletion.source_type != "feedback",
                )
                .distinct()
            )
        )
        dates = [first_day + dt.timedelta(days=offset) for offset in range(7)]
        return [PracticeDay(date=date, practiced=date in practiced_dates) for date in dates]

    @classmethod
    async def journey(cls, db, user):
        profile = await LearningAccess.profile(db, user.id)
        plan = await cls.plan(db, user)
        now = dt.datetime.now(dt.UTC)
        baseline = await cls.baseline(db, user.id)
        active = await db.scalar(
            select(Attempt)
            .where(
                Attempt.user_id == user.id,
                Attempt.status == AttemptStatus.STARTED,
                Attempt.expires_at > now,
            )
            .order_by(Attempt.started_at.desc())
            .limit(1)
        )
        practice = await db.scalar(
            select(LearningPracticeSession)
            .where(
                LearningPracticeSession.user_id == user.id,
                LearningPracticeSession.status == "started",
            )
            .order_by(LearningPracticeSession.created_at.desc())
            .limit(1)
        )
        state, action = "practice_due", None
        if active:
            definition = await db.get(Assessment, active.assessment_id)
            state = "active_activity"
            action = {
                "kind": "resume",
                "title": "Reprendre votre épreuve",
                "reason": "Le temps de votre tentative continue de s’écouler.",
                "path": f"/diagnostic/{active.id}"
                if definition.is_diagnostic
                else f"/attempts/{active.id}",
                "entity_id": active.id,
            }
        elif practice:
            state = "active_activity"
            action = {
                "kind": "resume",
                "title": "Reprendre votre entraînement",
                "reason": "Vos réponses sont enregistrées.",
                "path": f"/practice/sessions/{practice.id}",
                "entity_id": practice.id,
            }
        elif not baseline:
            state = "missing_baseline"
            if any(task["task_type"] == "diagnostic" for task in plan["tasks"]):
                action = {
                    "kind": "diagnostic",
                    "title": "Faire votre bilan de lecture",
                    "reason": "Un point de départ pour personnaliser votre pratique.",
                    "path": "/diagnostic",
                    "estimated_minutes": 10,
                }
        elif profile and profile.onboarding_status == "incomplete":
            state = "incomplete_onboarding"
            action = {
                "kind": "goals",
                "title": "Personnaliser votre objectif",
                "reason": "Votre bilan est conservé. Ajustez votre routine à vos disponibilités.",
                "path": "/onboarding",
                "estimated_minutes": 2,
            }
        from app.modules.learning.journey_models import ProductionFeedbackJob

        feedback = await db.scalar(
            select(ProductionFeedbackJob)
            .where(
                ProductionFeedbackJob.user_id == user.id,
                ProductionFeedbackJob.status.in_(["queued", "processing"]),
            )
            .order_by(ProductionFeedbackJob.created_at.desc())
            .limit(1)
        )
        from app.modules.speaking.enums import SpeakingSessionState
        from app.modules.speaking.models import SpeakingSession
        from app.modules.writing.enums import WritingAttemptStatus
        from app.modules.writing.models import WritingAttempt

        oral = await db.scalar(
            select(SpeakingSession)
            .where(
                SpeakingSession.created_by_user_id == user.id,
                SpeakingSession.status.in_(
                    [
                        SpeakingSessionState.SCHEDULED,
                        SpeakingSessionState.WAITING,
                        SpeakingSessionState.ACTIVE,
                    ]
                ),
            )
            .order_by(SpeakingSession.created_at.desc())
            .limit(1)
        )
        writing = await db.scalar(
            select(WritingAttempt)
            .where(
                WritingAttempt.user_id == user.id,
                WritingAttempt.status.in_(
                    [WritingAttemptStatus.STARTED, WritingAttemptStatus.DRAFT]
                ),
                WritingAttempt.expires_at > now,
            )
            .order_by(WritingAttempt.started_at.desc())
            .limit(1)
        )
        if oral and not active and not practice:
            state = "active_activity"
            action = {
                "kind": "resume",
                "title": "Reprendre votre pratique orale",
                "reason": "Retrouvez votre session sauvegardée.",
                "path": f"/speaking/sessions/{oral.id}",
                "entity_id": oral.id,
            }
        elif writing and not active and not practice:
            state = "active_activity"
            action = {
                "kind": "resume",
                "title": "Retrouver votre rédaction",
                "reason": "Le temps de votre tentative continue de s’écouler.",
                "path": f"/writing/tasks/{writing.task_id}",
                "entity_id": writing.id,
            }
        if action is None:
            pending = next((task for task in plan["tasks"] if not task["is_completed"]), None)
            if pending:
                action = {
                    "kind": pending["task_type"],
                    "title": pending["title"],
                    "reason": pending["description"],
                    "path": pending["path"],
                    "entity_id": pending["target_entity_id"],
                    "estimated_minutes": pending["estimated_minutes"],
                }
            else:
                state = "day_completed" if plan["tasks"] else "content_unavailable"
        from app.modules.admin.enums import TaxonomyLifecycleStatus

        feedback_path = None
        if feedback:
            if feedback.feature == "ai_writing":
                from app.modules.writing.models import WritingSubmission

                submission = await db.get(WritingSubmission, feedback.entity_id)
                feedback_path = f"/writing/{submission.id}/result" if submission else None
            else:
                feedback_path = f"/speaking/sessions/{feedback.entity_id}"
            if action is None and feedback_path:
                state = "feedback_pending"
                action = {
                    "kind": "feedback",
                    "title": "Votre retour est en préparation",
                    "reason": "Votre activité est sauvegardée. Vous pouvez revenir consulter son état.",
                    "path": feedback_path,
                    "entity_id": feedback.entity_id,
                }
        from app.modules.admin.models import TaxonomyVersion

        active_taxonomy = await db.scalar(
            select(TaxonomyVersion.id)
            .where(TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE)
            .limit(1)
        )
        evidence_query = select(SkillEvidence).where(SkillEvidence.student_id == user.id)
        if active_taxonomy:
            evidence_query = evidence_query.where(
                (SkillEvidence.taxonomy_version_id == active_taxonomy)
                | SkillEvidence.taxonomy_version_id.is_(None)
            )
        evidences = (
            await db.scalars(evidence_query.order_by(SkillEvidence.observed_at.desc()).limit(5000))
        ).all()
        from app.modules.learning.assessment_mapping import default_mapping_provider

        target_level = (profile.target_cefr_level or profile.target_level) if profile else "B2"
        target_threshold = default_mapping_provider.get_target_threshold(target_level)
        from .unified import active

        goal_gaps = []
        coverage = []
        for modality in MODALITIES:
            scoped = [
                ev
                for ev in evidences
                if (ev.metadata_payload or {}).get(
                    "modality", (ev.metadata_payload or {}).get("skill_domain")
                )
                == modality
            ]
            # Group observations by skill; score percentages across unrelated skills are not interchangeable.
            groups = {}
            for ev in scoped:
                groups.setdefault(ev.skill_id, []).append(ev)
            by_skill = {
                skill_id: ReadinessEngine.calculate_skill_estimate(rows)
                for skill_id, rows in groups.items()
            }
            estimates = list(by_skill.values())
            for skill_id, estimate in by_skill.items():
                if estimate["insufficient_data"] or estimate["estimate"] is None:
                    continue
                gap = max(0, target_threshold - estimate["estimate"])
                if gap > 0:
                    goal_gaps.append(
                        {
                            "skill_id": skill_id,
                            "skill_name": (groups[skill_id][0].metadata_payload or {}).get(
                                "skill_name", "Compétence observée"
                            ),
                            "modality": modality,
                            "estimate": estimate["estimate"],
                            "target_threshold": target_threshold,
                            "gap": round(gap, 1),
                            "confidence": estimate["confidence"],
                        }
                    )
            enough = [estimate for estimate in estimates if not estimate["insufficient_data"]]
            coverage.append(
                {
                    **comparable_trend(scoped, require_verified=active()),
                    "modality": modality,
                    "state": "not_assessed"
                    if not scoped
                    else "estimated"
                    if enough
                    else "preliminary",
                    "estimate": round(
                        sum(estimate["estimate"] for estimate in enough) / len(enough), 1
                    )
                    if enough
                    else None,
                    "estimated_level": None,
                    "confidence": round(
                        sum(estimate["confidence"] for estimate in estimates) / len(estimates), 2
                    )
                    if estimates
                    else 0,
                    "independent_observations": len(
                        {
                            (ev.metadata_payload or {}).get(
                                "document_cluster",
                                str(
                                    (ev.metadata_payload or {}).get(
                                        "exercise_id",
                                        (ev.metadata_payload or {}).get(
                                            "submission_id", ev.source_id
                                        ),
                                    )
                                ),
                            )
                            for ev in scoped
                        }
                    ),
                    "last_observed_at": max((utc(ev.observed_at) for ev in scoped), default=None),
                }
            )
        readiness = await db.scalar(
            select(ReadinessProfile).where(ReadinessProfile.student_id == user.id)
        )
        completions = (
            await db.scalars(
                select(LearningCompletion)
                .where(
                    LearningCompletion.user_id == user.id,
                    LearningCompletion.created_at >= now - dt.timedelta(days=7),
                )
                .order_by(LearningCompletion.created_at.desc())
                .limit(500)
            )
        ).all()
        last = await db.scalar(
            select(func.max(LearningCompletion.created_at)).where(
                LearningCompletion.user_id == user.id
            )
        )
        inactive = (now - utc(last)).days if last else 0
        oral_feature = (
            ORAL_PRACTICE if await LearningAccess.uses_oral_minutes(db, user) else "ai_speaking"
        )
        from app.modules.learning.simulations import latest_bands, recommendation

        from .profile_schemas import present
        from .unified import priorities as current_priorities
        from .unified import profile as shared_profile

        state_profile = None
        if active():
            state_profile = await shared_profile(db, user.id)
            state_profile["priorities"] = [
                present(d) for d in await current_priorities(db, user.id)
            ]
            bands = {
                m["modality"]: m["current"] for m in state_profile["modalities"] if m["current"]
            }
        else:
            bands = await latest_bands(db, user.id)
        reading_diagnostic = await cls.reading_diagnostic_summary(db, baseline)
        if not active() and reading_diagnostic and baseline.score and baseline.submitted_at:
            bands.setdefault(
                "reading",
                {
                    "band": baseline.score.estimated_level,
                    "source": "Diagnostic préliminaire",
                    "recorded_at": baseline.submitted_at,
                    "path": f"/diagnostic/{baseline.id}/results",
                },
            )
        if state_profile:
            for item in coverage:
                mode = item["modality"]
                current = next(m for m in state_profile["modalities"] if m["modality"] == mode)
                independent = [s for s in current["skills"] if s["observations"]]
                item["state"] = (
                    "estimated"
                    if current["current"]
                    else "preliminary"
                    if independent or item["state"] != "not_assessed"
                    else "not_assessed"
                )
                item["independent_observations"] = max(
                    (s["observations"] for s in independent), default=0
                )
        for item in coverage:
            if band := bands.get(item["modality"]):
                item["estimated_level"] = band["band"]
                if item["state"] == "not_assessed":
                    item["state"] = (
                        "preliminary"
                        if band["source"] == "Diagnostic préliminaire"
                        else "estimated"
                    )
        return {
            "reading_diagnostic": reading_diagnostic,
            "cefr_bands": bands,
            "learning_profile": state_profile,
            "simulation": await recommendation(db, user.id, coverage),
            "goal": {
                "target_level": target_level,
                "target_date": profile.target_date if profile else None,
                "assessed_modalities": sum(row["state"] == "estimated" for row in coverage),
                "confirmed_gaps": sorted(goal_gaps, key=lambda gap: -gap["gap"])[:8],
            },
            "feedback_pending": bool(feedback),
            "feedback_path": feedback_path,
            "state": state,
            "next_action": action,
            "plan": plan,
            "coverage": coverage,
            "access": [
                await LearningAccess.decision(db, user, feature)
                for feature in ("exercises", "mock_tests", "ai_writing", oral_feature)
            ],
            "projection_status": "stale"
            if any(
                event.projected_at is None
                and (
                    event.retry_count >= 3 or utc(event.created_at) < now - dt.timedelta(minutes=5)
                )
                for event in completions
            )
            else "pending"
            if any(event.projected_at is None for event in completions)
            else "current",
            "last_calculated_at": readiness.last_calculated_at if readiness else None,
            "calculation_version": ReadinessEngine.CALCULATION_VERSION,
            "weekly_summary": {
                "completed_activities": sum(
                    event.source_type != "feedback" for event in completions
                ),
                "practice_days": len(
                    {event.local_date for event in completions if event.source_type != "feedback"}
                ),
                "reviewed_items": sum(event.source_type == "review" for event in completions),
                "days": await cls.practice_week(
                    db, user.id, now, profile.timezone if profile else "UTC"
                ),
            },
            "exam_date_passed": bool(
                profile
                and profile.target_date
                and profile.target_date < now.astimezone(zone(profile.timezone)).date()
                and not (profile.learning_preferences or {}).get("maintenance_mode")
            ),
            "inactivity_days": inactive,
            "disclaimer": DISCLAIMER,
        }
