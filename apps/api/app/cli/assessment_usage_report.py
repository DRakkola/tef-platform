"""Read-only assessment usage inventory. This command intentionally has no write mode."""

import argparse
import asyncio
import json

from sqlalchemy import and_, case, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.modules.admin.models import AssessmentVersion
from app.modules.assessments.models import Attempt
from app.modules.billing.learning_access_models import LearningUsage
from app.modules.billing.models import AIUsageRecord

FEATURES = ("mock_tests", "mock_test")


async def inventory(db: AsyncSession) -> dict:
    # Only immutable versions belonging to the same learner's attempt qualify.
    # A mixed classification alone does not prove both sections were delivered.
    usage = LearningUsage.__table__.c
    attempt = Attempt.__table__.c
    version = AssessmentVersion.__table__.c
    source = LearningUsage.__table__.outerjoin(
        Attempt.__table__, and_(usage.target_id == attempt.id, usage.user_id == attempt.user_id)
    ).outerjoin(
        AssessmentVersion.__table__,
        and_(
            version.id == attempt.assessment_version_id,
            version.assessment_id == attempt.assessment_id,
            version.version == attempt.assessment_version,
        ),
    )
    kind = func.lower(version.assessment_type)
    classification = case(
        (kind == "reading", "CE"),
        (kind == "listening", "CO"),
        (kind == "mixed", "mixed_requires_item_review"),
        else_="unknown",
    )
    stmt = (
        select(
            usage.status,
            classification.label("composition"),
            func.count().label("rows"),
            func.sum(usage.units).label("included_units"),
            func.sum(usage.credits).label("wallet_credits"),
            func.count(usage.referral_redemption_id).label("referrals"),
        )
        .select_from(source)
        .where(usage.feature.in_(FEATURES))
        .group_by(usage.status, classification)
        .order_by(usage.status, classification)
    )
    lines = [dict(row) for row in (await db.execute(stmt)).mappings()]
    legacy = AIUsageRecord.__table__.c
    old = (
        (
            await db.execute(
                select(
                    func.count().label("rows"),
                    func.coalesce(func.sum(legacy.units), 0).label("units"),
                ).where(legacy.feature.in_(FEATURES), legacy.provider != "learning_access")
            )
        )
        .mappings()
        .one()
    )
    return {"mode": "dry-run", "learning_usage": lines, "legacy_unattributed": dict(old)}


async def main() -> None:
    async with async_session_factory() as db:
        if db.get_bind().dialect.name == "postgresql":
            await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        print(json.dumps(await inventory(db), sort_keys=True))
        await db.rollback()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", required=True)
    parser.parse_args()
    asyncio.run(main())
