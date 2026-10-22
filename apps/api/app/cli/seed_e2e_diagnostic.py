"""Seed a deterministic public diagnostic fixture for browser E2E runs.

Creates exactly one published diagnostic assessment plus a small reading pool
of published, skill-tagged single-choice questions. The fixture is idempotent:
re-running it removes the previously seeded assessment (and its questions) and
recreates them, so a browser run always starts from the same state.

This is a **test fixture** for a dedicated, disposable E2E database. Never run
it against production: it deletes and recreates rows.

Usage (from apps/api):
    ENVIRONMENT=testing \\
    DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/tef_e2e \\
    uv run python -m app.cli.seed_e2e_diagnostic
"""

from __future__ import annotations

import asyncio
import datetime
import sys
import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

# Ensure all models are registered in the SQLAlchemy registry.
import app.modules.admin.beta_models  # noqa: F401
import app.modules.admin.models  # noqa: F401
import app.modules.assessments.models  # noqa: F401
import app.modules.learning.models  # noqa: F401
import app.modules.practice_pool.models  # noqa: F401
import app.modules.speaking.models  # noqa: F401
import app.modules.teachers.models  # noqa: F401
import app.modules.users.models  # noqa: F401
import app.modules.writing.models  # noqa: F401
from app.core.database import async_session_factory
from app.modules.admin.models import TaxonomyVersion
from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.assessments.enums import (
    AssessmentType,
    NavigationPolicy,
    QuestionType,
    ScoringPolicy,
)
from app.modules.assessments.models import (
    Assessment,
    Question,
    QuestionOption,
    QuestionSkillTag,
    Skill,
)

FIXTURE_TITLE = "Diagnostic E2E — Lecture (fixture)"
FIXTURE_PREFIX = "E2E-"
FIXTURE_TAXONOMY_VERSION = "e2e-fixture-v1"

# Small but deep enough for the adaptive engine to reach ``min_items``.
QUESTION_COUNT = 12

ADAPTIVE_CONFIG: dict[str, object] = {
    "initial_theta": -0.5,
    "theta_min": -2.0,
    "theta_max": 2.0,
    "min_items": 5,
    "max_items": 6,
    "anchor_items": 2,
    "se_stop": 1.5,
}


async def _ensure_taxonomy_version(db: AsyncSession) -> TaxonomyVersion:
    """Return the fixture taxonomy version, creating it when missing.

    ``skills.taxonomy_version_id`` is NOT NULL, so the fixture needs its own
    taxonomy release rather than depending on the canonical seeded taxonomy.
    """
    version = (
        await db.execute(
            select(TaxonomyVersion).where(
                TaxonomyVersion.version == FIXTURE_TAXONOMY_VERSION
            )
        )
    ).scalar_one_or_none()
    if version is None:
        version = TaxonomyVersion(
            version=FIXTURE_TAXONOMY_VERSION,
            name="E2E fixture taxonomy",
            description="Taxonomy release used only by the local E2E fixture.",
            status=TaxonomyLifecycleStatus.ACTIVE,
            activated_at=datetime.datetime.now(datetime.UTC),
        )
        db.add(version)
        await db.flush()
    return version


async def _purge_fixture(db: AsyncSession) -> None:
    """Delete the previously seeded fixture and everything it owns."""
    assessment_ids = list(
        (
            await db.execute(
                select(Assessment.id).where(Assessment.title == FIXTURE_TITLE)
            )
        )
        .scalars()
        .all()
    )
    if not assessment_ids:
        return

    question_ids = list(
        (
            await db.execute(
                select(QuestionSkillTag.question_id).where(
                    QuestionSkillTag.question_id.in_(
                        select(Question.id).where(Question.prompt.like(f"{FIXTURE_PREFIX}%"))
                    )
                )
            )
        )
        .scalars()
        .all()
    )

    await db.execute(
        delete(QuestionSkillTag).where(QuestionSkillTag.question_id.in_(question_ids))
    )
    await db.execute(delete(QuestionOption).where(QuestionOption.question_id.in_(question_ids)))
    await db.execute(delete(Question).where(Question.id.in_(question_ids)))
    await db.execute(
        delete(Skill).where(Skill.code.like(f"{FIXTURE_PREFIX}%"))
    )
    await db.execute(delete(Assessment).where(Assessment.id.in_(assessment_ids)))
    await db.commit()


async def _seed_fixture(db: AsyncSession) -> Assessment:
    """Create the published diagnostic assessment and its reading pool."""
    taxonomy_version = await _ensure_taxonomy_version(db)

    assessment = Assessment(
        title=FIXTURE_TITLE,
        description="Diagnostic de niveau adaptatif (fixture E2E locale).",
        assessment_type=AssessmentType.READING,
        duration_seconds=900,
        navigation_policy=NavigationPolicy.LINEAR,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        max_attempts=3,
        pass_percentage=60,
        is_published=True,
        status="published",
        is_diagnostic=True,
        adaptive_config=dict(ADAPTIVE_CONFIG),
        version=1,
    )
    db.add(assessment)
    await db.flush()

    for index in range(QUESTION_COUNT):
        skill = Skill(
            code=f"{FIXTURE_PREFIX}RSN-{index:02d}",
            name=f"E2E reading reasoning {index:02d}",
            domain="reasoning",
            is_assessable=True,
            is_active=True,
            taxonomy_version_id=taxonomy_version.id,
        )
        db.add(skill)

        question = Question(
            prompt=f"{FIXTURE_PREFIX}Question {index:02d} — pick the best option",
            question_type=QuestionType.SINGLE_CHOICE,
            response_type="single_choice",
            target_cefr="B1",
            difficulty=2 + (index % 3),
            points=1,
            status="published",
            version=1,
        )
        db.add(question)
        await db.flush()

        db.add(QuestionSkillTag(question_id=question.id, skill_id=skill.id, role="primary"))
        db.add_all(
            [
                QuestionOption(
                    question_id=question.id,
                    content="Option A",
                    order_index=0,
                    is_correct=True,
                ),
                QuestionOption(
                    question_id=question.id,
                    content="Option B",
                    order_index=1,
                    is_correct=False,
                ),
            ]
        )

    await db.commit()
    await db.refresh(assessment)
    return assessment


async def run() -> int:
    """Reset and seed the fixture. Returns process exit code."""
    async with async_session_factory() as db:
        await _purge_fixture(db)
        assessment = await _seed_fixture(db)
        print(f"[e2e-seed] diagnostic assessment {assessment.id} ready")
        print(f"[e2e-seed] reading pool questions: {QUESTION_COUNT}")
    return 0


def main() -> None:
    """CLI entrypoint."""
    sys.exit(asyncio.run(run()))


if __name__ == "__main__":
    main()
