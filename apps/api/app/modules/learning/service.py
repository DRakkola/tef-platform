"""Learning service managing student skills, mistakes, recommendations, and exercise attempts."""

import datetime
import hashlib
import json
import uuid
from typing import Any

import structlog
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.diagnostic_tagging import is_diagnostic
from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.admin.models import ExerciseVersion, TaxonomyVersion
from app.modules.assessments.models import (
    Assessment,
    Attempt,
    Question,
    Skill,
)
from app.modules.assessments.scoring import ScoreCalculationResult
from app.modules.assessments.skill_evidence import (
    delivered_points,
    delivered_tags,
    document_cluster,
    exercise_document_cluster,
    tag_value,
)
from app.modules.exercises.evaluator import ExerciseEvaluator
from app.modules.learning.activity import ActivityTracker
from app.modules.learning.engine import RecommendationEngine, SkillEngine
from app.modules.learning.enums import (
    RecommendationStatus,
    RecommendationType,
    SkillCategory,
    SkillDomain,
)
from app.modules.learning.levels import LevelEstimationService
from app.modules.learning.models import (
    Exercise,
    ExerciseAttempt,
    ExerciseSkill,
    Mistake,
    Recommendation,
    SkillAssessment,
    StudentSkill,
)
from app.modules.learning.readiness_engine import ReadinessEngine
from app.modules.learning.recommendations_v2 import RecommendationEngineV2
from app.modules.learning.schemas import ExerciseAttemptRequest

logger = structlog.get_logger("tef-api.learning")


class LearningService:
    """Core intelligence service connecting assessment results to skill tracking and recommendations."""

    @staticmethod
    async def process_assessment_submission(
        db: AsyncSession,
        attempt: Attempt,
        assessment: Assessment,
        score_result: ScoreCalculationResult,
    ) -> None:
        """Hook executed when an assessment is submitted:
        1. Logs Mistakes for incorrect answers.
        2. Logs immutable SkillAssessment historical snapshots.
        3. Updates StudentSkill rolling mastery estimates and confidence.
        4. Triggers deterministic RecommendationEngine.
        """
        now = datetime.datetime.now(datetime.UTC)

        # Guest-owned attempts (no authenticated user) have no registered
        # student to attribute learning rows to; they are replayed into the
        # learning pipeline by the guest account-claim flow in a later phase.
        user_id = attempt.user_id
        if user_id is None:
            logger.info("assessment_submission_guest_attempt_skipped", attempt_id=str(attempt.id))
            return

        # 0. Strict Idempotency: Check if this assessment attempt was already processed
        already_processed = await db.scalar(
            select(SkillAssessment.id)
            .where(
                SkillAssessment.source_id == attempt.id,
                SkillAssessment.source_type == "assessment_attempt",
            )
            .limit(1)
        )
        if already_processed:
            logger.info("assessment_submission_already_processed", attempt_id=str(attempt.id))
            return

        # 1. Map questions and identify incorrect answers
        question_map: dict[uuid.UUID, Question] = {}
        for section in assessment.sections:
            for q in section.questions:
                question_map[q.id] = q

        for ans in score_result.evaluated_answers:
            if (
                ans.is_correct is False
                and getattr(ans, "scoring_status", None) != "pending_evaluation"
            ):
                question = question_map.get(ans.question_id)
                if not question:
                    continue

                # Determine student response and correct response text
                user_ans_text = ans.text_response
                correct_ans_text = ""
                for opt in question.options:
                    if opt.is_correct:
                        correct_ans_text = opt.content
                    if ans.selected_option_id and opt.id == ans.selected_option_id:
                        user_ans_text = opt.content

                if not user_ans_text:
                    user_ans_text = "Non répondu"

                # Record mistake for each skill tag associated with this question
                for tag in delivered_tags(question, ans):
                    if (
                        is_diagnostic(tag)
                        and (tag_value(tag, "context") or {}).get("evidence_type") == "SUPPORTING"
                    ):
                        continue  # An associated item failure does not prove this prerequisite failed.
                    # Check if previous mistake exists for this question and student
                    existing_mistake = await db.scalar(
                        select(Mistake).where(
                            Mistake.user_id == user_id,
                            Mistake.question_id == question.id,
                            Mistake.skill_id == uuid.UUID(str(tag_value(tag, "skill_id"))),
                        )
                    )
                    if existing_mistake:
                        existing_mistake.error_count += 1
                        existing_mistake.last_occurred_at = now
                        existing_mistake.user_answer = user_ans_text
                    else:
                        mistake = Mistake(
                            user_id=user_id,
                            skill_id=uuid.UUID(str(tag_value(tag, "skill_id"))),
                            source_type="assessment",
                            source_id=attempt.id,
                            question_id=question.id,
                            user_answer=user_ans_text,
                            correct_answer=correct_ans_text,
                            explanation=question.explanation,
                            error_count=1,
                            last_occurred_at=now,
                        )
                        db.add(mistake)

        # 1b. Per-tag granular SkillEvidence from all evaluated answers
        for ans in score_result.evaluated_answers:
            if (
                ans.is_correct is None
                or getattr(ans, "scoring_status", None) == "pending_evaluation"
            ):
                continue
            question = question_map.get(ans.question_id)
            if not question or not delivered_tags(question, ans):
                continue
            item_source_id = getattr(ans, "id", None) or uuid.uuid5(attempt.id, str(question.id))
            pts_awarded = float(ans.points_awarded) if ans.points_awarded is not None else 0.0
            q_points = delivered_points(question, ans)
            for tag in delivered_tags(question, ans):
                tag_weight = float(tag_value(tag, "weight", 1.0))
                contribution = pts_awarded * tag_weight
                normalized = (
                    round((contribution / (q_points * tag_weight) * 100.0), 2)
                    if q_points > 0
                    else 0.0
                )
                await ReadinessEngine.ingest_evidence(
                    db=db,
                    student_id=user_id,
                    skill_id=uuid.UUID(str(tag_value(tag, "skill_id"))),
                    source_type="assessment_item",
                    source_id=item_source_id,
                    raw_score=round(contribution, 4),
                    normalized_score=max(0.0, min(100.0, normalized)),
                    confidence=0.55
                    if is_diagnostic(tag)
                    and (tag_value(tag, "context") or {}).get("evidence_type") == "SUPPORTING"
                    else 0.85,
                    weight=tag_weight,
                    observed_at=now,
                    metadata_payload={
                        "question_id": str(question.id),
                        "attempt_id": str(attempt.id),
                        "role": tag_value(tag, "role", "primary").value
                        if hasattr(tag_value(tag, "role", "primary"), "value")
                        else str(tag_value(tag, "role", "primary")),
                        **(
                            {
                                "weighting_model": "question_diagnostic_v1",
                                "document_cluster": document_cluster(question, ans),
                                "attribution": "ASSOCIATED_ITEM_OUTCOME",
                                "modality": getattr(
                                    getattr(assessment, "assessment_type", None),
                                    "value",
                                    getattr(assessment, "assessment_type", None),
                                ),
                                "evidence_type": (tag_value(tag, "context") or {}).get(
                                    "evidence_type"
                                ),
                            }
                            if is_diagnostic(tag)
                            else {}
                        ),
                        "points_possible": q_points * tag_weight,
                    },
                )

        diagnostic_skill_ids = {
            uuid.UUID(str(tag_value(tag, "skill_id")))
            for ans in score_result.evaluated_answers
            if question_map.get(ans.question_id)
            for tag in delivered_tags(question_map[ans.question_id], ans)
            if is_diagnostic(tag)
        }

        # 2. Record immutable SkillAssessments and update StudentSkills
        # Collect skills to update: skill_obj and its parent hierarchy
        skills_to_record: list[tuple[Skill, float, float, float]] = []
        for skill_code, skill_metric in score_result.skill_scores.items():
            # Resolve skill record by code or ID
            skill_obj = await db.scalar(select(Skill).where(Skill.code == skill_code))
            if not skill_obj:
                try:
                    uuid_val = uuid.UUID(skill_code)
                    skill_obj = await db.scalar(select(Skill).where(Skill.id == uuid_val))
                except ValueError, TypeError:
                    continue
            if not skill_obj:
                continue

            score_pct = float(skill_metric["percentage"])
            pts_earned = float(skill_metric["earned"])
            pts_max = float(skill_metric["max"])
            skills_to_record.append((skill_obj, score_pct, pts_earned, pts_max))

        # Explicit parent roll-up calculation (Requirement 5)
        parent_children_map: dict[uuid.UUID, list[tuple[Skill, float, float, float]]] = {}
        for skill_obj, score_pct, pts_earned, pts_max in skills_to_record:
            if skill_obj.parent_id:
                parent_children_map.setdefault(skill_obj.parent_id, []).append(
                    (skill_obj, score_pct, pts_earned, pts_max)
                )

        parent_skills_to_record: list[tuple[Skill, float, float, float]] = []
        for parent_id, children in parent_children_map.items():
            parent_obj = await db.scalar(select(Skill).where(Skill.id == parent_id))
            if not parent_obj:
                continue
            rollup = SkillEngine.calculate_parent_rollup(
                [
                    {
                        "pts_earned": c[2],
                        "pts_max": c[3],
                        "mastery_score": c[1],
                        "confidence": 0.85,
                    }
                    for c in children
                ]
            )
            parent_skills_to_record.append(
                (parent_obj, rollup["score_pct"], rollup["pts_earned"], rollup["pts_max"])
            )

        all_skills_to_record = skills_to_record + parent_skills_to_record

        for target_skill, score_pct, pts_earned, pts_max in all_skills_to_record:
            snap_level = LevelEstimationService.estimate_cefr(score_pct)
            # 2a. IMMUTABLE historical snapshot
            skill_assessment = SkillAssessment(
                user_id=user_id,
                skill_id=target_skill.id,
                source_type="assessment_attempt",
                source_id=attempt.id,
                score=score_pct,
                points_earned=pts_earned,
                points_possible=pts_max,
                estimated_level=snap_level,
                confidence=0.8,
                assessed_at=now,
            )
            db.add(skill_assessment)

            if target_skill.id not in diagnostic_skill_ids:
                # Ingest append-only SkillEvidence
                await ReadinessEngine.ingest_evidence(
                    db=db,
                    student_id=user_id,
                    skill_id=target_skill.id,
                    source_type="assessment",
                    source_id=attempt.id,
                    raw_score=pts_earned,
                    normalized_score=score_pct,
                    confidence=0.85,
                    weight=1.0,
                    observed_at=now,
                    metadata_payload={
                        "assessment_id": str(attempt.assessment_id),
                        "points_possible": pts_max,
                    },
                )

            # 2b. Rolling StudentSkill estimate update
            student_skill = await db.scalar(
                select(StudentSkill).where(
                    StudentSkill.user_id == user_id,
                    StudentSkill.skill_id == target_skill.id,
                )
            )
            if student_skill:
                new_mastery, new_conf = SkillEngine.update_mastery(
                    current_mastery=student_skill.mastery_score,
                    attempts_count=student_skill.attempts_count,
                    new_score=score_pct,
                    source_type="assessment_attempt",
                )
                student_skill.mastery_score = new_mastery
                student_skill.confidence = new_conf
                student_skill.attempts_count += 1
                if score_pct >= 60.0:
                    student_skill.successful_attempts += 1
                student_skill.estimated_level = LevelEstimationService.estimate_cefr(new_mastery)
                student_skill.last_assessed_at = now
            else:
                new_mastery, new_conf = SkillEngine.update_mastery(
                    current_mastery=0.0,
                    attempts_count=0,
                    new_score=score_pct,
                    source_type="assessment_attempt",
                )
                student_skill = StudentSkill(
                    user_id=user_id,
                    skill_id=target_skill.id,
                    mastery_score=new_mastery,
                    confidence=new_conf,
                    attempts_count=1,
                    successful_attempts=1 if score_pct >= 60.0 else 0,
                    estimated_level=LevelEstimationService.estimate_cefr(new_mastery),
                    last_assessed_at=now,
                )
                db.add(student_skill)

        await db.flush()

        # 3. Deterministic Recommendation Engine V2
        await RecommendationEngineV2.generate_recommendations(
            db=db,
            user_id=user_id,
        )

        # 4. Activity Event Logging
        await ActivityTracker.record_activity(
            db=db,
            user_id=user_id,
            event_type="assessment_completed",
            title=f"Épreuve terminée : {assessment.title}",
            entity_type="assessment",
            entity_id=assessment.id,
            metadata={
                "attempt_id": str(attempt.id),
                "score_percentage": score_result.percentage,
                "passed": score_result.is_passed,
                "estimated_level": LevelEstimationService.estimate_cefr(score_result.percentage),
            },
        )

        # 4. Trigger Readiness Engine recalculation & immutable snapshot
        await ReadinessEngine.recalculate_student_readiness(db, user_id)

    @staticmethod
    async def _generate_recommendations_for_student(
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> None:
        """Evaluate student skills, find gaps below threshold, and generate targeted recommendations."""
        now = datetime.datetime.now(datetime.UTC)

        # Query all student skills below the threshold
        weak_skills = await db.execute(
            select(StudentSkill)
            .where(
                StudentSkill.user_id == user_id,
                StudentSkill.mastery_score < RecommendationEngine.MASTERY_THRESHOLD,
            )
            .options(selectinload(StudentSkill.skill))
        )
        student_skills = weak_skills.scalars().all()

        for ss in student_skills:
            # Count recent mistakes for this student on this skill
            mistake_count_stmt = select(func.sum(Mistake.error_count)).where(
                Mistake.user_id == user_id,
                Mistake.skill_id == ss.skill_id,
            )
            mistakes_total = await db.scalar(mistake_count_stmt) or 0

            # Find matching exercises (direct skill or parent skill)
            target_skill_ids = [ss.skill_id]
            if ss.skill and ss.skill.parent_id:
                target_skill_ids.append(ss.skill.parent_id)

            exercises_stmt = (
                select(Exercise)
                .join(ExerciseSkill, ExerciseSkill.exercise_id == Exercise.id)
                .where(
                    ExerciseSkill.skill_id.in_(target_skill_ids),
                    Exercise.is_published.is_(True),
                )
                .limit(5)
            )
            exercises_result = await db.execute(exercises_stmt)
            matching_exercises = exercises_result.scalars().all()

            priority = RecommendationEngine.calculate_priority(
                mastery_score=ss.mastery_score,
                mistake_count=int(mistakes_total),
            )
            reason = RecommendationEngine.build_recommendation_reason(
                skill_name=ss.skill.name,
                mastery_score=ss.mastery_score,
                mistake_count=int(mistakes_total),
            )

            for ex in matching_exercises:
                # 1. Skip if dismissed within the last 14 days (respect learner feedback)
                recently_dismissed = await db.scalar(
                    select(Recommendation).where(
                        Recommendation.user_id == user_id,
                        Recommendation.entity_id == ex.id,
                        Recommendation.status == RecommendationStatus.DISMISSED,
                        Recommendation.generated_at >= now - datetime.timedelta(days=14),
                    )
                )
                if recently_dismissed:
                    continue

                # 2. Skip if already completed
                already_completed = await db.scalar(
                    select(Recommendation).where(
                        Recommendation.user_id == user_id,
                        Recommendation.entity_id == ex.id,
                        Recommendation.status == RecommendationStatus.COMPLETED,
                    )
                )
                if already_completed:
                    continue

                # 3. Check for existing active recommendation
                existing_rec = await db.scalar(
                    select(Recommendation).where(
                        Recommendation.user_id == user_id,
                        Recommendation.entity_id == ex.id,
                        Recommendation.status == RecommendationStatus.ACTIVE,
                    )
                )
                if existing_rec:
                    # Upgrade priority and update reason if mistakes increased
                    existing_rec.priority = max(existing_rec.priority, priority)
                    existing_rec.reason = reason
                    existing_rec.generated_at = now
                else:
                    new_rec = Recommendation(
                        user_id=user_id,
                        skill_id=ss.skill_id,
                        recommendation_type=RecommendationType.EXERCISE,
                        entity_type="exercise",
                        entity_id=ex.id,
                        reason=reason,
                        priority=priority,
                        status=RecommendationStatus.ACTIVE,
                        generated_at=now,
                    )
                    db.add(new_rec)

        await db.flush()

    @staticmethod
    async def get_student_skills(
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> list[dict[str, Any]]:
        """List current skill estimates and mastery scores for a student."""
        stmt = (
            select(StudentSkill)
            .where(StudentSkill.user_id == user_id)
            .options(selectinload(StudentSkill.skill))
            .order_by(StudentSkill.mastery_score.asc())
        )
        result = await db.execute(stmt)
        skills = result.scalars().all()

        results = []
        # Batch load level descriptors
        skill_ids = [s.skill_id for s in skills]
        descriptors_map: dict[tuple[uuid.UUID, str], str] = {}
        if skill_ids:
            from app.modules.admin.models import SkillLevelDescriptor

            desc_stmt = select(SkillLevelDescriptor).where(
                SkillLevelDescriptor.skill_id.in_(skill_ids)
            )
            for d in (await db.execute(desc_stmt)).scalars().all():
                level_str = d.level.value if hasattr(d.level, "value") else str(d.level)
                descriptors_map[(d.skill_id, level_str.upper())] = d.descriptor

        # Count evidence records per skill for student
        from app.modules.learning.readiness_models import SkillEvidence

        ev_count_stmt = (
            select(SkillEvidence.skill_id, func.count(SkillEvidence.id))
            .where(SkillEvidence.student_id == user_id)
            .group_by(SkillEvidence.skill_id)
        )
        ev_counts = dict((await db.execute(ev_count_stmt)).all())

        now = datetime.datetime.now(datetime.UTC)
        for s in skills:
            est_level = s.estimated_level or LevelEstimationService.estimate_cefr(s.mastery_score)
            accuracy = (
                round(s.successful_attempts / s.attempts_count, 2) if s.attempts_count > 0 else 0.0
            )
            last_dt = (
                s.last_assessed_at
                if s.last_assessed_at.tzinfo
                else s.last_assessed_at.replace(tzinfo=datetime.UTC)
            )
            recency_days = round(max(0.0, (now - last_dt).total_seconds() / 86400.0), 1)
            conf_label = (
                "High"
                if s.confidence >= 0.75
                else "Medium"
                if s.confidence >= 0.50
                else "Low"
                if s.attempts_count >= 2
                else "Calibration"
            )
            desc_text = descriptors_map.get((s.skill_id, est_level.upper())) if est_level else None

            results.append(
                {
                    "id": s.id,
                    "user_id": s.user_id,
                    "skill_id": s.skill_id,
                    "skill_code": s.skill.code if s.skill else "",
                    "skill_name": s.skill.name if s.skill else "Compétence",
                    "dimension": (
                        s.skill.dimension.value
                        if s.skill and hasattr(s.skill, "dimension") and s.skill.dimension
                        else None
                    ),
                    "domain": s.skill.domain if s.skill and hasattr(s.skill, "domain") else None,
                    "category": s.skill.category if s.skill else None,
                    "mastery_score": s.mastery_score,
                    "confidence": s.confidence,
                    "confidence_label": conf_label,
                    "attempts_count": s.attempts_count,
                    "successful_attempts": s.successful_attempts,
                    "accuracy": accuracy,
                    "recency_days": recency_days,
                    "evidence_count": ev_counts.get(s.skill_id, s.attempts_count),
                    "estimated_level": est_level,
                    "last_assessed_at": s.last_assessed_at,
                    "descriptor": desc_text,
                }
            )

        return results

    @staticmethod
    async def get_skill_history(
        db: AsyncSession,
        user_id: uuid.UUID,
        skill_id: uuid.UUID | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve immutable historical skill assessment snapshots."""
        stmt = (
            select(SkillAssessment)
            .where(SkillAssessment.user_id == user_id)
            .options(selectinload(SkillAssessment.skill))
            .order_by(SkillAssessment.assessed_at.desc())
        )
        if skill_id:
            stmt = stmt.where(SkillAssessment.skill_id == skill_id)

        result = await db.execute(stmt)
        records = result.scalars().all()

        return [
            {
                "id": r.id,
                "user_id": r.user_id,
                "skill_id": r.skill_id,
                "skill_code": r.skill.code,
                "skill_name": r.skill.name,
                "source_type": r.source_type,
                "source_id": r.source_id,
                "score": r.score,
                "points_earned": r.points_earned,
                "points_possible": r.points_possible,
                "estimated_level": r.estimated_level
                or LevelEstimationService.estimate_cefr(r.score),
                "confidence": r.confidence,
                "assessed_at": r.assessed_at,
            }
            for r in records
        ]

    @staticmethod
    async def get_student_mistakes(
        db: AsyncSession,
        user_id: uuid.UUID,
        skill_id: uuid.UUID | None = None,
    ) -> list[dict[str, Any]]:
        """List student mistake history with explanations and recurrence counts."""
        stmt = (
            select(Mistake)
            .where(Mistake.user_id == user_id)
            .options(selectinload(Mistake.skill))
            .order_by(Mistake.last_occurred_at.desc())
        )
        if skill_id:
            stmt = stmt.where(Mistake.skill_id == skill_id)

        result = await db.execute(stmt)
        mistakes = result.scalars().all()

        return [
            {
                "id": m.id,
                "user_id": m.user_id,
                "skill_id": m.skill_id,
                "skill_code": m.skill.code,
                "skill_name": m.skill.name,
                "subskill": m.subskill,
                "source_type": m.source_type,
                "source_id": m.source_id,
                "question_id": m.question_id,
                "exercise_id": m.exercise_id,
                "user_answer": m.user_answer,
                "correct_answer": m.correct_answer,
                "explanation": m.explanation,
                "error_count": m.error_count,
                "last_occurred_at": m.last_occurred_at,
            }
            for m in mistakes
        ]

    @staticmethod
    async def get_student_recommendations(
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> list[dict[str, Any]]:
        """List active personalized learning recommendations sorted by priority."""
        stmt = (
            select(Recommendation)
            .join(Skill, Skill.id == Recommendation.skill_id)
            .where(
                Recommendation.user_id == user_id,
                Recommendation.status == RecommendationStatus.ACTIVE,
            )
            .options(selectinload(Recommendation.skill))
            .order_by(Recommendation.priority.desc(), Recommendation.generated_at.desc())
        )
        active_version_id = await db.scalar(
            select(TaxonomyVersion.id)
            .where(TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE)
            .order_by(TaxonomyVersion.activated_at.desc(), TaxonomyVersion.id)
            .limit(1)
        )
        if active_version_id is not None:
            stmt = stmt.where(Skill.taxonomy_version_id == active_version_id)
        result = await db.execute(stmt)
        recs = result.scalars().all()

        return [
            {
                "id": r.id,
                "user_id": r.user_id,
                "skill_id": r.skill_id,
                "skill_code": r.skill.code,
                "skill_name": r.skill.name,
                "recommendation_type": r.recommendation_type,
                "entity_type": r.entity_type,
                "entity_id": r.entity_id,
                "reason": r.reason,
                "priority": r.priority,
                "status": r.status,
                "generated_at": r.generated_at,
            }
            for r in recs
        ]

    @staticmethod
    async def update_recommendation_status(
        db: AsyncSession,
        recommendation_id: uuid.UUID,
        user_id: uuid.UUID,
        new_status: RecommendationStatus,
    ) -> dict[str, Any]:
        """Update status of a recommendation (e.g. dismissed or completed)."""
        rec = await db.scalar(
            select(Recommendation)
            .where(
                Recommendation.id == recommendation_id,
                Recommendation.user_id == user_id,
            )
            .options(selectinload(Recommendation.skill))
        )
        if not rec:
            raise AppException(
                message="Recommendation not found",
                code="RECOMMENDATION_NOT_FOUND",
                status_code=404,
            )
        rec.status = new_status
        await db.flush()
        return {
            "id": rec.id,
            "user_id": rec.user_id,
            "skill_id": rec.skill_id,
            "skill_code": rec.skill.code if rec.skill else "",
            "skill_name": rec.skill.name if rec.skill else "",
            "recommendation_type": rec.recommendation_type,
            "entity_type": rec.entity_type,
            "entity_id": rec.entity_id,
            "reason": rec.reason,
            "priority": rec.priority,
            "status": rec.status,
            "generated_at": rec.generated_at,
        }

    @staticmethod
    async def submit_recommendation_feedback(
        db: AsyncSession,
        recommendation_id: uuid.UUID,
        user_id: uuid.UUID,
        relevance_rating: int,
        reason: str | None = None,
        dismiss_recommendation: bool = False,
    ) -> dict[str, Any]:
        """Record feedback on a recommendation, adjusting its status if dismissed or low-relevance."""
        rec = await db.scalar(
            select(Recommendation)
            .where(
                Recommendation.id == recommendation_id,
                Recommendation.user_id == user_id,
            )
            .options(selectinload(Recommendation.skill))
        )
        if not rec:
            raise AppException(
                message="Recommendation not found",
                code="RECOMMENDATION_NOT_FOUND",
                status_code=404,
            )

        from app.modules.analytics.enums import FeedbackCategory
        from app.modules.analytics.models import UserFeedback

        feedback = UserFeedback(
            user_id=user_id,
            category=FeedbackCategory.CONTENT,
            rating=relevance_rating,
            message=reason or f"Recommendation relevance rating: {relevance_rating}/5",
            context_url=f"/recommendations/{recommendation_id}",
            metadata_payload={
                "recommendation_id": str(recommendation_id),
                "entity_type": rec.entity_type,
                "entity_id": str(rec.entity_id),
                "skill_id": str(rec.skill_id),
                "rating": relevance_rating,
            },
        )
        db.add(feedback)

        if dismiss_recommendation or relevance_rating <= 2:
            rec.status = RecommendationStatus.DISMISSED

        await db.flush()
        return {
            "recommendation_id": rec.id,
            "relevance_rating": relevance_rating,
            "reason": reason,
            "status": rec.status,
            "message": "Feedback recorded and recommendation dismissed"
            if rec.status == RecommendationStatus.DISMISSED
            else "Feedback recorded successfully",
        }

    @staticmethod
    async def list_exercises(
        db: AsyncSession,
        domain: SkillDomain | None = None,
        category: SkillCategory | None = None,
        skill_id: uuid.UUID | None = None,
        level: str | None = None,
    ) -> list[dict[str, Any]]:
        """List exercises for practice with optional skill, domain, and level filtering."""
        target_domain = domain or category
        stmt = (
            select(Exercise)
            .where(Exercise.is_published.is_(True))
            .options(selectinload(Exercise.skills).selectinload(ExerciseSkill.skill))
            .order_by(Exercise.created_at.desc())
        )
        if target_domain:
            target_val = (
                target_domain.value if hasattr(target_domain, "value") else str(target_domain)
            )
            stmt = stmt.where(or_(Exercise.domain == target_val, Exercise.category == target_val))
        if level:
            stmt = stmt.where(Exercise.level == level)
        if skill_id:
            stmt = stmt.join(ExerciseSkill, ExerciseSkill.exercise_id == Exercise.id).where(
                ExerciseSkill.skill_id == skill_id
            )

        result = await db.execute(stmt)
        exercises = result.scalars().all()

        output: list[dict[str, Any]] = []
        for ex in exercises:
            opts = [
                {"content": opt.get("content", ""), "order_index": idx}
                for idx, opt in enumerate(ex.options_payload)
            ]
            output.append(
                {
                    "id": ex.id,
                    "title": ex.title,
                    "instructions": ex.instructions,
                    "domain": ex.domain
                    or (ex.category.value if hasattr(ex.category, "value") else str(ex.category)),
                    "category": ex.category or ex.domain,
                    "level": ex.level,
                    "difficulty": ex.difficulty,
                    "question_type": ex.question_type,
                    "response_type": getattr(ex, "response_type", "single_choice")
                    or "single_choice",
                    "passage_text": getattr(ex, "passage_text", None),
                    "media_url": getattr(ex, "media_url", None),
                    "prompt": ex.prompt,
                    "points": ex.points,
                    "options": opts,
                    "skills": [es.skill.name for es in ex.skills if es.skill],
                }
            )
        return output

    @staticmethod
    async def get_exercise_for_practice(
        db: AsyncSession,
        exercise_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Fetch exercise for taking (concealing correct answers)."""
        stmt = (
            select(Exercise)
            .where(Exercise.id == exercise_id, Exercise.is_published.is_(True))
            .options(selectinload(Exercise.skills).selectinload(ExerciseSkill.skill))
        )
        result = await db.execute(stmt)
        ex = result.scalar_one_or_none()
        if not ex:
            raise AppException(
                message="Exercise not found",
                code="EXERCISE_NOT_FOUND",
                status_code=404,
            )

        opts = [
            {"content": opt.get("content", ""), "order_index": idx}
            for idx, opt in enumerate(ex.options_payload)
        ]
        return {
            "id": ex.id,
            "title": ex.title,
            "instructions": ex.instructions,
            "domain": ex.domain
            or (ex.category.value if hasattr(ex.category, "value") else str(ex.category)),
            "category": ex.category or ex.domain,
            "level": ex.level,
            "difficulty": ex.difficulty,
            "question_type": ex.question_type,
            "response_type": getattr(ex, "response_type", "single_choice") or "single_choice",
            "passage_text": getattr(ex, "passage_text", None),
            "media_url": getattr(ex, "media_url", None),
            "prompt": ex.prompt,
            "points": ex.points,
            "options": opts,
            "skills": [es.skill.name for es in ex.skills if es.skill],
        }

    @staticmethod
    def _format_exercise_attempt_result(
        attempt: ExerciseAttempt,
        ex: Exercise | None = None,
    ) -> dict[str, Any]:
        """Format an ExerciseAttempt result using immutable version snapshots where available."""
        correct_content = ""
        explanation = None
        distractor_rationale = None

        options: list[dict[str, Any]] = []
        if attempt.exercise_version:
            explanation = attempt.exercise_version.explanation
            options = attempt.exercise_version.options_payload or []
        elif ex:
            explanation = ex.explanation
            options = ex.options_payload or []

        for opt in options:
            if opt.get("is_correct"):
                correct_content = opt.get("content", "")
                break

        if not attempt.is_correct and attempt.user_response:
            for opt in options:
                if opt.get("content") == attempt.user_response:
                    distractor_rationale = opt.get("distractor_rationale") or opt.get("explanation")
                    break

        return {
            "id": attempt.id,
            "user_id": attempt.user_id,
            "exercise_id": attempt.exercise_id,
            "exercise_version_id": attempt.exercise_version_id,
            "idempotency_key": attempt.idempotency_key,
            "is_correct": attempt.is_correct,
            "points_awarded": attempt.points_awarded,
            "user_response": attempt.user_response,
            "correct_answer": correct_content,
            "explanation": explanation,
            "distractor_rationale": distractor_rationale,
            "attempted_at": attempt.attempted_at,
        }

    @staticmethod
    async def submit_exercise_attempt(
        db: AsyncSession,
        exercise_id: uuid.UUID,
        user_id: uuid.UUID,
        req: ExerciseAttemptRequest,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Submit practice answer, evaluate correctness, update skills, and resolve recommendations.

        Guarantees submission idempotency, transactional consistency, and immutable version association.
        """
        # Resolve effective idempotency key (header or request body)
        effective_key = idempotency_key or req.idempotency_key
        payload_hash: str | None = None
        if effective_key:
            canonical_payload = {
                "selected_option_index": req.selected_option_index,
                "user_response": req.user_response,
            }
            payload_bytes = json.dumps(
                canonical_payload, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
            payload_hash = hashlib.sha256(payload_bytes).hexdigest()

            # Pre-check for existing attempt by this student for this exercise with this key
            existing_stmt = (
                select(ExerciseAttempt)
                .where(
                    ExerciseAttempt.user_id == user_id,
                    ExerciseAttempt.exercise_id == exercise_id,
                    ExerciseAttempt.idempotency_key == effective_key,
                )
                .options(selectinload(ExerciseAttempt.exercise_version))
            )
            existing_attempt = (await db.execute(existing_stmt)).scalar_one_or_none()
            if existing_attempt:
                if existing_attempt.payload_hash and existing_attempt.payload_hash != payload_hash:
                    raise AppException(
                        message="Idempotency key reused with a conflicting submission payload",
                        code="IDEMPOTENCY_PAYLOAD_MISMATCH",
                        status_code=409,
                    )
                ex_fallback = None
                if not existing_attempt.exercise_version:
                    ex_fallback = await db.scalar(
                        select(Exercise).where(Exercise.id == exercise_id)
                    )
                return LearningService._format_exercise_attempt_result(
                    existing_attempt, ex_fallback
                )

        stmt = (
            select(Exercise)
            .where(Exercise.id == exercise_id, Exercise.is_published.is_(True))
            .with_for_update(read=True, of=Exercise)
            .options(
                selectinload(Exercise.skills).selectinload(ExerciseSkill.skill),
                selectinload(Exercise.skills).selectinload(ExerciseSkill.subskill),
            )
        )
        result = await db.execute(stmt)
        ex = result.scalar_one_or_none()
        if not ex:
            raise AppException(
                message="Exercise not found",
                code="EXERCISE_NOT_FOUND",
                status_code=404,
            )

        # Resolve or snapshot immutable ExerciseVersion for this published version
        ver_stmt = select(ExerciseVersion).where(
            ExerciseVersion.exercise_id == ex.id,
            ExerciseVersion.version == ex.version,
        )
        active_version = (await db.execute(ver_stmt)).scalar_one_or_none()

        options = (
            active_version.options_payload
            if active_version and active_version.options_payload
            else ex.options_payload
        )
        response_type = getattr(active_version, "response_type", None) or getattr(
            ex, "response_type", "single_choice"
        )
        explanation = active_version.explanation if active_version else ex.explanation

        # 1. Pure, deterministic evaluation via ExerciseEvaluator before any DB writes or side effects
        eval_result = ExerciseEvaluator.evaluate(
            response_type=response_type,
            options_payload=options,
            points=ex.points,
            explanation=explanation,
            req=req,
        )

        # 2. Persist version snapshot if not already present
        if not active_version:
            active_version = ExerciseVersion(
                exercise_id=ex.id,
                version=ex.version or 1,
                title=ex.title,
                instructions=ex.instructions,
                category=ex.category.value if hasattr(ex.category, "value") else str(ex.category),
                level=ex.level.value if hasattr(ex.level, "value") else str(ex.level),
                difficulty=ex.difficulty,
                prompt=ex.prompt,
                explanation=ex.explanation,
                points=ex.points,
                options_payload=ex.options_payload or [],
                response_type=getattr(ex, "response_type", "single_choice") or "single_choice",
                passage_text=getattr(ex, "passage_text", None),
                media_url=getattr(ex, "media_url", None),
                created_by_user_id=None,
                created_at=datetime.datetime.now(datetime.UTC),
            )
            db.add(active_version)
            await db.flush()

        now = datetime.datetime.now(datetime.UTC)
        is_correct = eval_result.is_correct
        correct_content = eval_result.correct_answer
        user_response_str = eval_result.user_response
        pts_awarded = eval_result.points_awarded

        attempt = ExerciseAttempt(
            user_id=user_id,
            exercise_id=exercise_id,
            exercise_version_id=active_version.id if active_version else None,
            idempotency_key=effective_key,
            payload_hash=payload_hash,
            is_correct=is_correct,
            points_awarded=pts_awarded,
            user_response=user_response_str,
            attempted_at=now,
        )
        db.add(attempt)
        try:
            await db.flush()
        except IntegrityError:
            await db.rollback()
            if effective_key:
                race_attempt = (
                    await db.execute(
                        select(ExerciseAttempt)
                        .where(
                            ExerciseAttempt.user_id == user_id,
                            ExerciseAttempt.exercise_id == exercise_id,
                            ExerciseAttempt.idempotency_key == effective_key,
                        )
                        .options(selectinload(ExerciseAttempt.exercise_version))
                    )
                ).scalar_one_or_none()
                if race_attempt:
                    if race_attempt.payload_hash and race_attempt.payload_hash != payload_hash:
                        raise AppException(
                            message="Idempotency key reused with a conflicting submission payload",
                            code="IDEMPOTENCY_PAYLOAD_MISMATCH",
                            status_code=409,
                        )
                    return LearningService._format_exercise_attempt_result(race_attempt, ex)
            raise

        # Update associated StudentSkills and record immutable SkillAssessments
        score_pct = 100.0 if is_correct else 0.0
        for es in ex.skills:
            es_weight = float(getattr(es, "weight", 1.0))
            snap_level = LevelEstimationService.estimate_cefr(score_pct)
            # Historical snapshot
            snap = SkillAssessment(
                user_id=user_id,
                skill_id=es.skill_id,
                source_type="exercise_attempt",
                source_id=attempt.id,
                score=score_pct,
                points_earned=pts_awarded * es_weight if is_diagnostic(es) else pts_awarded,
                points_possible=float(ex.points) * es_weight if is_diagnostic(es) else float(ex.points),
                estimated_level=snap_level,
                confidence=0.5,
                assessed_at=now,
            )
            db.add(snap)

            # Ingest append-only SkillEvidence — use tag weight for contribution
            await ReadinessEngine.ingest_evidence(
                db=db,
                student_id=user_id,
                skill_id=es.skill_id,
                source_type="exercise",
                source_id=attempt.id,
                raw_score=round(pts_awarded * es_weight, 4),
                normalized_score=score_pct,
                confidence=0.70,
                weight=es_weight,
                observed_at=now,
                metadata_payload={
                    "exercise_id": str(ex.id),
                    "exercise_version_id": str(active_version.id),
                    "exercise_version": ex.version,
                    "is_correct": is_correct,
                    "role": getattr(es, "role", "primary").value
                    if hasattr(getattr(es, "role", "primary"), "value")
                    else str(getattr(es, "role", "primary")),
                    **(
                        {
                            "weighting_model": "question_diagnostic_v1",
                            "document_cluster": exercise_document_cluster(ex),
                            "tag_context": es.context,
                            "attribution": "ASSOCIATED_ITEM_OUTCOME",
                            "evidence_type": (es.context or {}).get("evidence_type"),
                            "points_possible": float(ex.points) * es_weight,
                            "weighted_points_earned": pts_awarded * es_weight,
                        }
                        if is_diagnostic(es)
                        else {}
                    ),
                },
            )

            # Rolling student skill
            student_skill = await db.scalar(
                select(StudentSkill).where(
                    StudentSkill.user_id == user_id,
                    StudentSkill.skill_id == es.skill_id,
                )
            )
            if student_skill:
                new_mastery, new_conf = SkillEngine.update_mastery(
                    current_mastery=student_skill.mastery_score,
                    attempts_count=student_skill.attempts_count,
                    new_score=score_pct,
                    source_type="exercise_attempt",
                )
                student_skill.mastery_score = new_mastery
                student_skill.confidence = new_conf
                student_skill.attempts_count += 1
                if is_correct:
                    student_skill.successful_attempts += 1
                student_skill.estimated_level = LevelEstimationService.estimate_cefr(new_mastery)
                student_skill.last_assessed_at = now
            else:
                new_mastery, new_conf = SkillEngine.update_mastery(
                    current_mastery=0.0,
                    attempts_count=0,
                    new_score=score_pct,
                    source_type="exercise_attempt",
                )
                student_skill = StudentSkill(
                    user_id=user_id,
                    skill_id=es.skill_id,
                    mastery_score=new_mastery,
                    confidence=new_conf,
                    attempts_count=1,
                    successful_attempts=1 if is_correct else 0,
                    estimated_level=LevelEstimationService.estimate_cefr(new_mastery),
                    last_assessed_at=now,
                )
                db.add(student_skill)

            # If incorrect, record mistake safely using mapped relationships
            if not is_correct:
                mistake_skill_id = es.subskill_id if es.subskill_id else es.skill_id
                existing_mistake = await db.scalar(
                    select(Mistake).where(
                        Mistake.user_id == user_id,
                        Mistake.exercise_id == exercise_id,
                        Mistake.skill_id == mistake_skill_id,
                    )
                )
                if existing_mistake:
                    existing_mistake.error_count += 1
                    existing_mistake.last_occurred_at = now
                    existing_mistake.user_answer = user_response_str
                else:
                    mistake = Mistake(
                        user_id=user_id,
                        skill_id=mistake_skill_id,
                        source_type="exercise",
                        source_id=attempt.id,
                        exercise_id=exercise_id,
                        user_answer=user_response_str,
                        correct_answer=correct_content,
                        explanation=eval_result.explanation,
                        error_count=1,
                        last_occurred_at=now,
                    )
                    db.add(mistake)

        # If correct, mark linked active recommendation as completed
        if is_correct:
            active_rec = await db.scalar(
                select(Recommendation).where(
                    Recommendation.user_id == user_id,
                    Recommendation.entity_id == exercise_id,
                    Recommendation.status.in_(
                        [
                            RecommendationStatus.ACTIVE,
                            RecommendationStatus.STARTED,
                            RecommendationStatus.PENDING,
                        ]
                    ),
                )
            )
            if active_rec:
                active_rec.status = RecommendationStatus.COMPLETED

        # Activity Event Logging
        await ActivityTracker.record_activity(
            db=db,
            user_id=user_id,
            event_type="exercise_completed",
            title=f"Exercice : {ex.title}",
            entity_type="exercise",
            entity_id=exercise_id,
            metadata={
                "attempt_id": str(attempt.id),
                "is_correct": is_correct,
                "points_awarded": pts_awarded,
            },
        )

        await db.flush()

        # Recalculate student readiness
        await ReadinessEngine.recalculate_student_readiness(db, user_id)

        attempt.exercise_version = active_version
        return LearningService._format_exercise_attempt_result(attempt, ex)

    @staticmethod
    async def get_exercise_attempts(
        db: AsyncSession,
        exercise_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[dict[str, Any]]:
        """Retrieve historical attempts by the student for a specific exercise."""
        stmt = (
            select(ExerciseAttempt)
            .where(
                ExerciseAttempt.exercise_id == exercise_id,
                ExerciseAttempt.user_id == user_id,
            )
            .options(selectinload(ExerciseAttempt.exercise_version))
            .order_by(ExerciseAttempt.attempted_at.desc())
        )
        res = await db.execute(stmt)
        attempts = res.scalars().all()

        ex_stmt = select(Exercise).where(Exercise.id == exercise_id)
        ex = (await db.execute(ex_stmt)).scalar_one_or_none()

        return [LearningService._format_exercise_attempt_result(att, ex) for att in attempts]

    @staticmethod
    async def get_exercise_attempt(
        db: AsyncSession,
        attempt_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Retrieve a specific exercise attempt with strict user isolation."""
        stmt = (
            select(ExerciseAttempt)
            .where(
                ExerciseAttempt.id == attempt_id,
                ExerciseAttempt.user_id == user_id,
            )
            .options(selectinload(ExerciseAttempt.exercise_version))
        )
        res = await db.execute(stmt)
        attempt = res.scalar_one_or_none()
        if not attempt:
            raise AppException(
                message="Exercise attempt not found",
                code="ATTEMPT_NOT_FOUND",
                status_code=404,
            )

        ex_stmt = select(Exercise).where(Exercise.id == attempt.exercise_id)
        ex = (await db.execute(ex_stmt)).scalar_one_or_none()

        return LearningService._format_exercise_attempt_result(attempt, ex)

    @staticmethod
    async def record_external_skill_assessment(
        db: AsyncSession,
        user_id: uuid.UUID,
        skill_id: uuid.UUID,
        source_type: str,
        source_id: uuid.UUID,
        score: float,
        points_earned: float = 0.0,
        points_possible: float = 100.0,
    ) -> None:
        """Record external score snapshot and update rolling StudentSkill (e.g. AI writing, teacher review)."""
        now = datetime.datetime.now(datetime.UTC)
        score_pct = max(0.0, min(100.0, score))
        est_level = LevelEstimationService.estimate_cefr(score_pct)

        snap = SkillAssessment(
            user_id=user_id,
            skill_id=skill_id,
            source_type=source_type,
            source_id=source_id,
            score=score_pct,
            points_earned=points_earned,
            points_possible=points_possible,
            estimated_level=est_level,
            confidence=0.85,
            assessed_at=now,
        )
        db.add(snap)

        student_skill = await db.scalar(
            select(StudentSkill).where(
                StudentSkill.user_id == user_id,
                StudentSkill.skill_id == skill_id,
            )
        )
        if student_skill:
            new_m, new_c = SkillEngine.update_mastery(
                current_mastery=student_skill.mastery_score,
                attempts_count=student_skill.attempts_count,
                new_score=score_pct,
                source_type=source_type,
            )
            student_skill.mastery_score = new_m
            student_skill.confidence = new_c
            student_skill.attempts_count += 1
            if score_pct >= 60.0:
                student_skill.successful_attempts += 1
            student_skill.estimated_level = LevelEstimationService.estimate_cefr(new_m)
            student_skill.last_assessed_at = now
        else:
            new_m, new_c = SkillEngine.update_mastery(
                current_mastery=0.0,
                attempts_count=0,
                new_score=score_pct,
                source_type=source_type,
            )
            student_skill = StudentSkill(
                user_id=user_id,
                skill_id=skill_id,
                mastery_score=new_m,
                confidence=new_c,
                attempts_count=1,
                successful_attempts=1 if score_pct >= 60.0 else 0,
                estimated_level=LevelEstimationService.estimate_cefr(new_m),
                last_assessed_at=now,
            )
            db.add(student_skill)

        await db.flush()
