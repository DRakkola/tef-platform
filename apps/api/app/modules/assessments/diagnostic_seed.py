"""Create the public definition from reviewed, published content only."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assessments.diagnostic_policy import RESUME_HOURS, lock_diagnostic_publication
from app.modules.assessments.diagnostic_readiness import diagnostic_bank_readiness
from app.modules.assessments.enums import AssessmentType, NavigationPolicy, ScoringPolicy
from app.modules.assessments.models import Assessment
from app.modules.assessments.schemas import AdaptiveDiagnosticConfig

READING_DIAGNOSTIC_ID = uuid.uuid5(uuid.NAMESPACE_URL, "tef-platform:public-reading-diagnostic:v1")


async def ensure_reading_diagnostic(db: AsyncSession) -> Assessment | None:
    """Idempotent; never publishes questions or changes an existing definition."""
    await lock_diagnostic_publication(db)
    existing = await db.scalar(
        select(Assessment)
        .where(
            Assessment.is_diagnostic.is_(True),
            Assessment.assessment_type == AssessmentType.READING,
            Assessment.is_published.is_(True),
        )
        .order_by(Assessment.created_at.desc())
        .limit(1)
    )
    if existing is not None:
        return existing
    if (
        await db.scalar(
            select(Assessment.id)
            .where(
                Assessment.is_diagnostic.is_(True),
                Assessment.assessment_type == AssessmentType.READING,
            )
            .limit(1)
        )
        is not None
    ):
        # A saved draft or retired definition is an explicit administration decision.
        return None
    config = AdaptiveDiagnosticConfig()
    if not (await diagnostic_bank_readiness(db, config)).ready:
        return None
    assessment = Assessment(
        id=READING_DIAGNOSTIC_ID,
        title="Votre premier diagnostic de lecture",
        description="10 à 15 questions adaptatives, sans chronomètre. Profil préliminaire en compréhension écrite.",
        assessment_type=AssessmentType.READING,
        duration_seconds=RESUME_HOURS * 3600,
        navigation_policy=NavigationPolicy.LINEAR,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        max_attempts=None,
        pass_percentage=None,
        is_diagnostic=True,
        is_published=True,
        adaptive_config=config.model_dump(),
        version=1,
    )
    db.add(assessment)
    await db.flush()
    return assessment
