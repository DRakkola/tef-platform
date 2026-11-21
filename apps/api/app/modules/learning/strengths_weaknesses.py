"""Strengths, weaknesses, and skill trajectory service."""

import uuid
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.admin.models import TaxonomyVersion
from app.modules.assessments.models import Skill
from app.modules.learning.engine import SkillEngine
from app.modules.learning.models import SkillAssessment, StudentSkill
from app.modules.learning.readiness_models import ReadinessProfile, ReadinessSnapshot


class StrengthsWeaknessesService:
    """Classifies student linguistic competencies into strengths, weaknesses,

    and detects trajectories (improving, declining, stable, calibrating).
    """

    STRENGTH_THRESHOLD = 75.0
    WEAKNESS_THRESHOLD = 65.0
    TREND_DELTA_THRESHOLD = 5.0

    @classmethod
    async def analyze_skills(
        cls,
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Analyze all skills for a student, partitioning into strengths, weaknesses, and trajectories."""
        skills_stmt = (
            select(StudentSkill)
            .where(StudentSkill.user_id == user_id)
            .options(selectinload(StudentSkill.skill))
            .order_by(StudentSkill.mastery_score.asc())
        )
        skills = (await db.execute(skills_stmt)).scalars().all()

        active_version_id = await db.scalar(
            select(TaxonomyVersion.id)
            .where(TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE)
            .order_by(TaxonomyVersion.activated_at.desc(), TaxonomyVersion.id)
            .limit(1)
        )
        readiness = await db.scalar(
            select(ReadinessProfile).where(ReadinessProfile.student_id == user_id)
        )
        previous_snapshot = await db.scalar(
            select(ReadinessSnapshot)
            .where(ReadinessSnapshot.student_id == user_id)
            .order_by(ReadinessSnapshot.generated_at.desc(), ReadinessSnapshot.id)
            .offset(1)
            .limit(1)
        )
        tracked_ids = [ss.skill_id for ss in skills]
        containers = (
            set(
                (
                    await db.scalars(
                        select(Skill.parent_id).where(
                            Skill.parent_id.in_(tracked_ids), Skill.is_active.is_(True)
                        )
                    )
                ).all()
            )
            if tracked_ids
            else set()
        )

        analyzed_skills: list[dict[str, Any]] = []

        for ss in skills:
            # 1. Determine confidence & calibration
            conf, label, is_insufficient = SkillEngine.calculate_confidence(
                attempts_count=ss.attempts_count,
                base_confidence=ss.confidence if ss.confidence > 0.0 else None,
            )

            mastery = ss.mastery_score
            calibrated = (
                (readiness.summary_skills or {}).get(str(ss.skill_id), {}) if readiness else {}
            )
            if calibrated.get("weighting_model") == "question_diagnostic_v1":
                conf = calibrated.get("confidence", 0.0)
                is_insufficient = calibrated.get("insufficient_data", True)
                label = (
                    "Calibration" if is_insufficient else calibrated.get("confidence_label", "Low")
                )
                if calibrated.get("estimate") is not None:
                    mastery = float(calibrated["estimate"])

            # 2. Historical comparison for trend
            history_stmt = (
                select(SkillAssessment)
                .where(
                    SkillAssessment.user_id == user_id,
                    SkillAssessment.skill_id == ss.skill_id,
                )
                .order_by(desc(SkillAssessment.assessed_at))
                .limit(2)
            )
            history_assessments = (await db.execute(history_stmt)).scalars().all()

            previous_score = None
            if len(history_assessments) >= 2:
                previous_score = round(history_assessments[1].score, 1)
            elif len(history_assessments) == 1 and ss.attempts_count > 1:
                previous_score = round(history_assessments[0].score, 1)
            if calibrated.get("weighting_model") == "question_diagnostic_v1":
                previous = (
                    (previous_snapshot.skills or {}).get(str(ss.skill_id), {})
                    if previous_snapshot
                    else {}
                )
                previous_score = (
                    previous.get("estimate")
                    if previous.get("weighting_model") == "question_diagnostic_v1"
                    else None
                )
            change = round(mastery - previous_score, 1) if previous_score is not None else None

            # 3. Determine trend
            if is_insufficient or change is None:
                trend = "insufficient_data"
            elif change >= cls.TREND_DELTA_THRESHOLD:
                trend = "improving"
            elif change <= -cls.TREND_DELTA_THRESHOLD:
                trend = "declining"
            else:
                trend = "stable"

            s_name = ss.skill.name if ss.skill else "Compétence"
            category = ss.skill.category if ss.skill else None
            s_cat = str(
                getattr(category, "value", category)
                or (ss.skill.domain if ss.skill else None)
                or "general"
            )

            analyzed_skills.append(
                {
                    "skill_id": ss.skill_id,
                    "skill_name": s_name,
                    "category": s_cat,
                    "mastery_score": round(mastery, 1),
                    "is_actionable": bool(
                        ss.skill
                        and ss.skill.is_assessable
                        and ss.skill_id not in containers
                        and (
                            active_version_id is None
                            or ss.skill.taxonomy_version_id == active_version_id
                        )
                    ),
                    "confidence": conf,
                    "confidence_label": label,
                    "insufficient_data": is_insufficient,
                    "previous_score": previous_score,
                    "change": change,
                    "trend": trend,
                    "attempts_count": ss.attempts_count,
                    "last_assessed_at": ss.last_assessed_at,
                }
            )

        # Partition into strengths, weaknesses, improving, declining
        strongest = [
            s
            for s in analyzed_skills
            if s["is_actionable"]
            and not s["insufficient_data"]
            and s["mastery_score"] >= cls.STRENGTH_THRESHOLD
        ]
        strongest.sort(key=lambda x: x["mastery_score"], reverse=True)
        weakest = [
            s
            for s in analyzed_skills
            if s["is_actionable"]
            and not s["insufficient_data"]
            and s["mastery_score"] < cls.WEAKNESS_THRESHOLD
        ]
        weakest.sort(key=lambda x: x["mastery_score"])
        improving = [s for s in analyzed_skills if s["is_actionable"] and s["trend"] == "improving"]
        declining = [s for s in analyzed_skills if s["is_actionable"] and s["trend"] == "declining"]
        calibrating = [s for s in analyzed_skills if s["is_actionable"] and s["insufficient_data"]]

        return {
            "all_skills": analyzed_skills,
            "strongest_skills": strongest[:5],
            "weakest_skills": weakest[:5],
            "improving_skills": improving,
            "declining_skills": declining,
            "calibrating_skills": calibrating,
            "total_tracked": len(analyzed_skills),
        }
