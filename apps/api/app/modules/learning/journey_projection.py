"""Retryable projection worker. HTTP transactions only append durable completion events."""

import datetime as dt

from sqlalchemy import select

from app.core.metrics import metrics
from app.modules.billing.learning_access import LearningAccess
from app.modules.learning.journey_models import LearningCompletion
from app.modules.learning.models import ReadinessProfile, SkillEvidence, StudentSkill
from app.modules.learning.readiness_engine import ReadinessEngine
from app.modules.learning.recommendations_v2 import RecommendationEngineV2
from app.modules.users.models import User


async def project_student(db, user_id):
    await db.scalar(select(User.id).where(User.id == user_id).with_for_update())
    pending = (
        await db.scalars(
            select(LearningCompletion)
            .where(LearningCompletion.user_id == user_id, LearningCompletion.projected_at.is_(None))
            .limit(500)
        )
    ).all()
    if not pending:
        return
    evidences = (
        await db.scalars(
            select(SkillEvidence)
            .where(SkillEvidence.student_id == user_id)
            .order_by(SkillEvidence.observed_at.desc())
            .limit(10000)
        )
    ).all()
    groups = {}
    for evidence in evidences:
        groups.setdefault(evidence.skill_id, []).append(evidence)
    for skill_id, rows in groups.items():
        estimate = ReadinessEngine.calculate_skill_estimate(rows)
        current = await db.scalar(
            select(StudentSkill).where(
                StudentSkill.user_id == user_id, StudentSkill.skill_id == skill_id
            )
        )
        if current is None:
            current = StudentSkill(user_id=user_id, skill_id=skill_id)
            db.add(current)
        current.mastery_score = estimate["estimate"] or 0
        current.confidence = estimate["confidence"]
        current.attempts_count = estimate["observation_count"]
        current.successful_attempts = estimate["successful_observations"]
        current.estimated_level = estimate["estimated_level"]
        current.last_assessed_at = estimate["last_observed_at"]
    await db.flush()
    await ReadinessEngine.recalculate_student_readiness(db, user_id)
    profile = await db.scalar(
        select(ReadinessProfile).where(ReadinessProfile.student_id == user_id)
    )
    if profile:
        modalities = {}
        for modality in ("reading", "listening", "writing", "speaking"):
            scoped = {}
            for evidence in evidences:
                metadata = evidence.metadata_payload or {}
                if metadata.get("modality", metadata.get("skill_domain")) == modality:
                    scoped.setdefault(evidence.skill_id, []).append(evidence)
            modalities[modality] = {
                str(skill_id): ReadinessEngine.calculate_skill_estimate(rows)
                for skill_id, rows in scoped.items()
            }
        # JSON projection stores only serializable values; evidence timestamps remain on their own rows.
        for values in modalities.values():
            for estimate in values.values():
                estimate.pop("last_observed_at", None)
        profile.summary_skills = {**(profile.summary_skills or {}), "_modalities": modalities}
    from app.core.config import settings

    from .unified import project

    if settings.LEARNING_PROFILE_MODE != "off":
        await project(db, user_id, pending)
    await RecommendationEngineV2.generate_recommendations(db, user_id)
    # Referral locking is performed after the user projection transaction commits in the worker.
    for event in pending:
        event.projected_at = dt.datetime.now(dt.UTC)
    await LearningAccess.allowance(db, await db.get(User, user_id))
    metrics.inc("learning_projection_completed_total")
    await db.flush()
