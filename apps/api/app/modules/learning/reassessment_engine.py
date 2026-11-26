"""Reassessment engine determining when simulated exams and validation checkpoints are beneficial."""

import datetime
import uuid
from typing import Any

from sqlalchemy import desc, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assessments.enums import AttemptStatus
from app.modules.assessments.models import (
    Assessment,
    AssessmentSection,
    AssessmentSectionQuestion,
    Attempt,
    Question,
    QuestionSkillTag,
    Skill,
)
from app.modules.learning.models import (
    Exercise,
    ExerciseAttempt,
    ExerciseSkill,
)
from app.modules.users.models import StudentProfile


def _ensure_utc(dt: datetime.datetime | None) -> datetime.datetime | None:
    if not dt:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=datetime.UTC)


class ReassessmentEngine:
    """Evaluates readiness indicators and generates timely, non-spammy reassessment recommendations."""

    COOLDOWN_DAYS = 7  # Do not recommend full reassessment more frequently than once every 7 days
    MIN_NEW_EXERCISES = (
        5  # At least 5 distinct successful exercises completed since last formal attempt
    )

    @classmethod
    async def evaluate_reassessment_need(
        cls,
        db: AsyncSession,
        student_id: uuid.UUID,
        skill_id: uuid.UUID | None = None,
        modality: str | None = None,
    ) -> dict[str, Any]:
        """Check whether the student has accumulated enough evidence or milestone progress to justify reassessment.

        Supports both global exam simulation reassessment and targeted skill validation checkpoints.
        """
        now = datetime.datetime.now(datetime.UTC)

        # 1. Resolve target skill context if provided
        target_skill: Skill | None = None
        relevant_skill_ids: list[uuid.UUID] = []
        skill_name: str | None = None

        if skill_id:
            target_skill = await db.scalar(select(Skill).where(Skill.id == skill_id))
            if not target_skill:
                return {
                    "should_reassess": False,
                    "status": "no_assessment_available",
                    "reason": "Compétence introuvable.",
                    "skill_id": skill_id,
                    "skill_name": None,
                    "practice_count": 0,
                    "required_practice_count": cls.MIN_NEW_EXERCISES,
                    "suggested_assessment_id": None,
                    "suggested_assessment_title": None,
                    "active_attempt_id": None,
                    "cooldown_days_remaining": None,
                    "last_attempt_date": None,
                    "generated_at": now,
                }
            skill_name = target_skill.name
            # Include child subskills in relevant scope
            subskill_ids = list(
                (await db.scalars(select(Skill.id).where(Skill.parent_id == skill_id))).all()
            )
            relevant_skill_ids = [skill_id, *subskill_ids]
        else:
            skill_name = "Évaluation globale"

        attempt_scope = (
            Attempt.assessment.has(Assessment.assessment_type == modality) if modality else true()
        )
        assessment_scope = Assessment.assessment_type == modality if modality else true()

        # 2. Check for active (in-progress) assessment attempts
        in_progress_attempt = await db.scalar(
            select(Attempt)
            .where(
                Attempt.user_id == student_id,
                attempt_scope,
                Attempt.status.in_([AttemptStatus.STARTED, AttemptStatus.CREATED]),
                Attempt.submitted_at.is_(None),
                (Attempt.expires_at.is_(None) | (Attempt.expires_at > now)),
            )
            .order_by(desc(Attempt.started_at))
            .limit(1)
        )

        if in_progress_attempt:
            # Check if active attempt is relevant
            active_assessment = await db.scalar(
                select(Assessment).where(Assessment.id == in_progress_attempt.assessment_id)
            )
            return {
                "should_reassess": True,
                "status": "in_progress",
                "reason": "Une épreuve de validation est actuellement en cours. Vous pouvez la reprendre.",
                "skill_id": skill_id,
                "skill_name": skill_name,
                "practice_count": 0,
                "required_practice_count": cls.MIN_NEW_EXERCISES,
                "suggested_assessment_id": in_progress_attempt.assessment_id,
                "suggested_assessment_title": active_assessment.title
                if active_assessment
                else "Épreuve en cours",
                "active_attempt_id": in_progress_attempt.id,
                "cooldown_days_remaining": None,
                "last_attempt_date": in_progress_attempt.started_at,
                "generated_at": now,
            }

        # 3. Determine anchor completed assessment
        latest_attempt = await db.scalar(
            select(Attempt)
            .where(
                Attempt.user_id == student_id,
                attempt_scope,
                Attempt.submitted_at.is_not(None),
            )
            .order_by(desc(Attempt.submitted_at))
            .limit(1)
        )

        latest_skill_attempt: Attempt | None = None
        if skill_id and relevant_skill_ids:
            latest_skill_attempt = await db.scalar(
                select(Attempt)
                .join(Assessment, Assessment.id == Attempt.assessment_id)
                .join(AssessmentSection, AssessmentSection.assessment_id == Assessment.id)
                .join(
                    AssessmentSectionQuestion,
                    AssessmentSectionQuestion.assessment_section_id == AssessmentSection.id,
                )
                .join(Question, Question.id == AssessmentSectionQuestion.question_id)
                .join(QuestionSkillTag, QuestionSkillTag.question_id == Question.id)
                .where(
                    Attempt.user_id == student_id,
                    attempt_scope,
                    Attempt.submitted_at.is_not(None),
                    QuestionSkillTag.skill_id.in_(relevant_skill_ids),
                )
                .order_by(desc(Attempt.submitted_at))
                .limit(1)
            )

        anchor_date: datetime.datetime
        if skill_id and latest_skill_attempt and latest_skill_attempt.submitted_at:
            anchor_date = _ensure_utc(latest_skill_attempt.submitted_at) or now
        elif latest_attempt and latest_attempt.submitted_at:
            anchor_date = _ensure_utc(latest_attempt.submitted_at) or now
        else:
            anchor_date = now - datetime.timedelta(days=90)

        # 4. Count distinct successful exercises completed since anchor date
        # Repeated attempts on the same exercise count only ONCE to prevent gaming.
        # Only correct/passed attempts contribute to readiness.
        if skill_id and relevant_skill_ids:
            practice_stmt = (
                select(func.count(func.distinct(ExerciseAttempt.exercise_id)))
                .join(Exercise, Exercise.id == ExerciseAttempt.exercise_id)
                .join(ExerciseSkill, ExerciseSkill.exercise_id == Exercise.id)
                .where(
                    ExerciseAttempt.user_id == student_id,
                    ExerciseAttempt.attempted_at > anchor_date,
                    ExerciseAttempt.is_correct.is_(True),
                    ExerciseSkill.skill_id.in_(relevant_skill_ids),
                )
            )
        else:
            practice_stmt = select(func.count(func.distinct(ExerciseAttempt.exercise_id))).where(
                ExerciseAttempt.user_id == student_id,
                ExerciseAttempt.attempted_at > anchor_date,
                ExerciseAttempt.is_correct.is_(True),
            )

        if modality:
            if not (skill_id and relevant_skill_ids):
                practice_stmt = practice_stmt.join(
                    Exercise, Exercise.id == ExerciseAttempt.exercise_id
                )
            practice_stmt = practice_stmt.where(Exercise.domain == modality)
        distinct_practice_count = (await db.scalar(practice_stmt)) or 0

        # 5. Check cooldown & recently completed states
        if skill_id and latest_skill_attempt and latest_skill_attempt.submitted_at:
            sub_dt = _ensure_utc(latest_skill_attempt.submitted_at)
            days_since = (now - sub_dt).total_seconds() / 86400.0 if sub_dt else 999.0
            # If validated within last 24h and student hasn't completed 5 new drills since
            if days_since < 1.0 and distinct_practice_count < cls.MIN_NEW_EXERCISES:
                hours_ago = max(1, int(days_since * 24))
                return {
                    "should_reassess": False,
                    "status": "recently_completed",
                    "reason": (
                        f"Contrôle de validation complété récemment (il y a {hours_ago}h). "
                        "Poursuivez votre entraînement ciblé pour consolider vos acquis."
                    ),
                    "skill_id": skill_id,
                    "skill_name": skill_name,
                    "practice_count": distinct_practice_count,
                    "required_practice_count": cls.MIN_NEW_EXERCISES,
                    "suggested_assessment_id": None,
                    "suggested_assessment_title": None,
                    "active_attempt_id": None,
                    "cooldown_days_remaining": None,
                    "last_attempt_date": latest_skill_attempt.submitted_at,
                    "generated_at": now,
                }
        elif not skill_id and latest_attempt and latest_attempt.submitted_at:
            # Global reassessment 7-day cooldown
            sub_dt = _ensure_utc(latest_attempt.submitted_at)
            days_since = (now - sub_dt).total_seconds() / 86400.0 if sub_dt else 999.0
            if days_since < cls.COOLDOWN_DAYS and distinct_practice_count < cls.MIN_NEW_EXERCISES:
                cooldown_left = max(1, int(cls.COOLDOWN_DAYS - days_since))
                return {
                    "should_reassess": False,
                    "status": "cooldown_active",
                    "reason": f"Dernière épreuve passée il y a {int(days_since)} jour(s). Période de consolidation recommandée.",
                    "skill_id": None,
                    "skill_name": skill_name,
                    "practice_count": distinct_practice_count,
                    "required_practice_count": cls.MIN_NEW_EXERCISES,
                    "suggested_assessment_id": None,
                    "suggested_assessment_title": None,
                    "active_attempt_id": None,
                    "cooldown_days_remaining": cooldown_left,
                    "last_attempt_date": latest_attempt.submitted_at,
                    "generated_at": now,
                }

        # 6. Check target date proximity (exam deadline)
        profile = await db.scalar(
            select(StudentProfile).where(StudentProfile.user_id == student_id)
        )
        target_date = profile.target_date if profile else None
        days_to_exam = (target_date - now.date()).days if target_date else None

        # 7. Evaluate eligibility threshold
        should_reassess = False
        reason: str | None = None
        status = "insufficient_practice"

        if not skill_id and latest_attempt is None:
            should_reassess = True
            status = "eligible"
            reason = "Test de positionnement initial recommandé pour calibrer votre profil d'apprentissage."
        elif distinct_practice_count >= cls.MIN_NEW_EXERCISES:
            should_reassess = True
            status = "eligible"
            if skill_id:
                reason = (
                    f"Prêt pour le contrôle de validation ! Vous avez réussi {distinct_practice_count} exercices "
                    f"ciblés sur « {skill_name} »."
                )
            else:
                reason = (
                    f"Vous avez complété {distinct_practice_count} exercices de perfectionnement. "
                    "Une réévaluation formative mesurera vos progrès récents."
                )
        elif not skill_id and days_to_exam is not None and 0 <= days_to_exam <= 14:
            should_reassess = True
            status = "eligible"
            reason = f"Échéance d'examen proche ({days_to_exam} jours). Simulation chronométrée recommandée."
        else:
            status = "insufficient_practice"
            if skill_id:
                reason = (
                    f"Continuez votre pratique ciblée ({distinct_practice_count}/{cls.MIN_NEW_EXERCISES} exercices "
                    f"réussis avant de débloquer le contrôle de validation de « {skill_name} »)."
                )
            else:
                reason = (
                    f"Continuez votre pratique ciblée ({distinct_practice_count}/{cls.MIN_NEW_EXERCISES} exercices "
                    "recommandés avant la prochaine réévaluation)."
                )

        if not should_reassess:
            return {
                "should_reassess": False,
                "status": status,
                "reason": reason,
                "skill_id": skill_id,
                "skill_name": skill_name,
                "practice_count": distinct_practice_count,
                "required_practice_count": cls.MIN_NEW_EXERCISES,
                "suggested_assessment_id": None,
                "suggested_assessment_title": None,
                "active_attempt_id": None,
                "cooldown_days_remaining": None,
                "last_attempt_date": anchor_date,
                "generated_at": now,
            }

        attempts_used = (
            select(func.count(Attempt.id))
            .where(Attempt.assessment_id == Assessment.id, Attempt.user_id == student_id)
            .correlate(Assessment)
            .scalar_subquery()
        )
        attempt_limit_scope = or_(
            Assessment.max_attempts.is_(None), attempts_used < Assessment.max_attempts
        )

        # 8. Query suitable published validation assessment
        suggested: Assessment | None = None
        if skill_id and relevant_skill_ids:
            # Prefer assessment containing questions tagged with target skill
            suggested = await db.scalar(
                select(Assessment)
                .join(AssessmentSection, AssessmentSection.assessment_id == Assessment.id)
                .join(
                    AssessmentSectionQuestion,
                    AssessmentSectionQuestion.assessment_section_id == AssessmentSection.id,
                )
                .join(Question, Question.id == AssessmentSectionQuestion.question_id)
                .join(QuestionSkillTag, QuestionSkillTag.question_id == Question.id)
                .where(
                    Assessment.is_published.is_(True),
                    Assessment.is_diagnostic.is_(False),
                    Assessment.status == "published",
                    attempt_limit_scope,
                    assessment_scope,
                    QuestionSkillTag.skill_id.in_(relevant_skill_ids),
                )
                .order_by(Assessment.created_at.asc())
                .limit(1)
            )

        if not suggested:
            # Fall back to canonical published assessment
            suggested = await db.scalar(
                select(Assessment)
                .where(
                    Assessment.is_published.is_(True),
                    Assessment.is_diagnostic.is_(False),
                    Assessment.status == "published",
                    attempt_limit_scope,
                    assessment_scope,
                )
                .order_by(Assessment.created_at.asc())
                .limit(1)
            )

        if not suggested:
            return {
                "should_reassess": False,
                "status": "no_assessment_available",
                "reason": "Aucune épreuve de validation publiée n'est actuellement disponible.",
                "skill_id": skill_id,
                "skill_name": skill_name,
                "practice_count": distinct_practice_count,
                "required_practice_count": cls.MIN_NEW_EXERCISES,
                "suggested_assessment_id": None,
                "suggested_assessment_title": None,
                "active_attempt_id": None,
                "cooldown_days_remaining": None,
                "last_attempt_date": anchor_date,
                "generated_at": now,
            }

        return {
            "should_reassess": True,
            "status": "eligible",
            "reason": reason,
            "skill_id": skill_id,
            "skill_name": skill_name,
            "practice_count": distinct_practice_count,
            "required_practice_count": cls.MIN_NEW_EXERCISES,
            "suggested_assessment_id": suggested.id,
            "suggested_assessment_title": suggested.title,
            "active_attempt_id": None,
            "cooldown_days_remaining": None,
            "last_attempt_date": anchor_date,
            "generated_at": now,
        }
