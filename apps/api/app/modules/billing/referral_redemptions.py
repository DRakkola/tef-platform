"""Convert restricted referral credits to activity-specific learning allowances."""

import datetime as dt
import uuid

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement

from app.core.exceptions import AppException
from app.modules.billing.credits_service import CreditsService
from app.modules.billing.learning_access_models import LearningReferralRedemption, LearningUsage
from app.modules.billing.models import CreditGrant
from app.modules.billing.referral_catalog import (
    FULL_MOCK,
    FULL_MOCK_COMPONENTS,
    RATES,
    REFERRAL_REDEMPTION,
    redemption_available,
)
from app.modules.users.models import User


async def allowances(db: AsyncSession, user_id: uuid.UUID, feature: str, scope: str | None = None):
    now = dt.datetime.now(dt.UTC)
    grant_features = (feature, FULL_MOCK) if feature in FULL_MOCK_COMPONENTS else (feature,)
    grant = LearningReferralRedemption
    usage = LearningUsage
    units: ColumnElement[int] = grant.units.expression
    scope_filters = []
    if feature == "ai_writing":
        if scope is None:
            units = case((grant.feature == FULL_MOCK, grant.units * 2), else_=grant.units)
        elif scope in ("section_a", "section_b"):
            scope_filters.append(or_(grant.feature != FULL_MOCK, usage.referral_scope == scope))
        else:
            grant_features = (feature,)
    stmt = (
        select(grant, units - func.count(usage.id))
        .outerjoin(
            usage,
            and_(
                usage.referral_redemption_id == grant.id,
                usage.user_id == user_id,
                usage.feature == feature,
                usage.status.in_(("reserved", "consumed")),
                *scope_filters,
            ),
        )
        .where(
            grant.user_id == user_id,
            grant.feature.in_(grant_features),
            grant.expires_at > now,
        )
        .group_by(grant.id)
        .having(func.count(usage.id) < units)
        .order_by(grant.expires_at, grant.created_at, grant.id)
    )
    return list(await db.execute(stmt))


async def redeem(db: AsyncSession, user_id: uuid.UUID, feature: str, request_id: uuid.UUID):
    await db.scalar(select(User.id).where(User.id == user_id).with_for_update())
    existing = await db.scalar(
        select(LearningReferralRedemption).where(
            LearningReferralRedemption.user_id == user_id,
            LearningReferralRedemption.request_id == request_id,
        )
    )
    if existing:
        if existing.feature != feature:
            raise AppException("Cette demande a déjà été utilisée.", "REDEMPTION_CONFLICT", 409)
        return existing
    if not redemption_available(feature):
        raise AppException("Cette activité est indisponible.", "REDEMPTION_UNAVAILABLE", 409)
    cost, units = RATES[feature]
    redemption_id = uuid.uuid4()
    debits = await CreditsService.consume_credits(
        db,
        user_id,
        cost,
        REFERRAL_REDEMPTION,
        reference_id=str(redemption_id),
        reference_type=REFERRAL_REDEMPTION,
    )
    expiry = await db.scalar(
        select(func.min(CreditGrant.expires_at)).where(
            CreditGrant.id.in_([debit.grant_id for debit in debits])
        )
    )
    if expiry is None:
        raise ValueError("Missing referral expiration")
    record = LearningReferralRedemption(
        id=redemption_id,
        user_id=user_id,
        request_id=request_id,
        feature=feature,
        units=units,
        credits=cost,
        expires_at=expiry,
    )
    db.add(record)
    await db.flush()
    return record
