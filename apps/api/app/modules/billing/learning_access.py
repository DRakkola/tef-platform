"""Shared, PostgreSQL-authoritative learning allowances and explicit AI credit spending."""

import datetime as dt
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.metrics import metrics
from app.modules.billing.credits_service import CreditsService
from app.modules.billing.enums import CreditGrantType, SubscriptionStatus
from app.modules.billing.learning_access_models import LearningUsage
from app.modules.billing.learning_catalog import LEARNING_PLAN_SKUS
from app.modules.billing.learning_pack import (
    PACK_LIMITS,
    allocate_pack_units,
    pack_allocations,
    pack_balances,
)
from app.modules.billing.models import (
    CreditConsumption,
    CreditGrant,
    Product,
    ProductEntitlement,
    Subscription,
    UserEntitlementGrant,
)
from app.modules.billing.referral_catalog import RATES
from app.modules.billing.referral_redemptions import allowances as referral_allowances
from app.modules.users.models import StudentProfile, User, UserRole

ORAL_PRACTICE = "ai_oral_practice"
AI_COSTS = {"ai_writing": 1, "ai_speaking": 2}
ALIASES = {"mock_test": "mock_tests", "practice": "exercises"}


def utc(value):
    return value.replace(tzinfo=dt.UTC) if value and value.tzinfo is None else value


def zone(value):
    try:
        return ZoneInfo(value or "UTC")
    except ZoneInfoNotFoundError, ValueError:
        return ZoneInfo("UTC")


class LearningAccess:
    @staticmethod
    async def profile(db, user_id):
        return await db.scalar(select(StudentProfile).where(StudentProfile.user_id == user_id))

    @staticmethod
    async def membership(db, user_id, feature=None):
        from sqlalchemy import case

        from app.modules.costs.policy import release

        live = (await release(db))["live"]
        prep_skus = ("prep", "tef-prep", "prep_monthly", "prep-monthly")
        query = (
            select(Subscription)
            .join(Product, Product.id == Subscription.product_id)
            .where(
                Subscription.user_id == user_id,
                Subscription.payment_environment == "live"
                if live
                else Subscription.payment_environment != "live",
                Subscription.status == SubscriptionStatus.ACTIVE,
                Subscription.current_period_start <= dt.datetime.now(dt.UTC),
                Subscription.current_period_end > dt.datetime.now(dt.UTC),
                Product.sku.not_in(["tef-free", "free", "starter"]),
            )
        )
        if feature:
            query = query.where(
                or_(
                    Product.sku.in_(prep_skus),
                    Product.entitlements.any(
                        ProductEntitlement.feature_key.in_([feature, f"unlimited_{feature}"])
                    ),
                )
            )
        return await db.scalar(
            query.options(selectinload(Subscription.product).selectinload(Product.entitlements))
            .order_by(
                case((Product.sku.in_(prep_skus), 0), else_=1),
                Subscription.current_period_end.desc(),
            )
            .limit(1)
        )

    @classmethod
    async def allowance(cls, db, user):
        subscription = await cls.membership(db, user.id)
        if subscription is None or subscription.product.sku.lower() not in (
            "prep",
            "tef-prep",
            "prep_monthly",
            "prep-monthly",
        ):
            return
        await db.scalar(select(User.id).where(User.id == user.id).with_for_update())
        reference = f"{subscription.id}:{utc(subscription.current_period_start).isoformat()}"
        if await db.scalar(
            select(LearningUsage.id).where(
                LearningUsage.user_id == user.id,
                LearningUsage.feature == "included_ai",
                LearningUsage.reference == reference,
            )
        ):
            return
        await CreditsService.grant_credits(
            db,
            user.id,
            20,
            CreditGrantType.SUBSCRIPTION_ALLOWANCE,
            reason="Allocation IA Prep",
            expires_at=subscription.current_period_end,
            allowed_features=list(AI_COSTS),
        )
        db.add(
            LearningUsage(
                user_id=user.id,
                feature="included_ai",
                reference=reference,
                period=utc(subscription.current_period_start).date().isoformat(),
                units=20,
            )
        )
        await db.flush()

    @classmethod
    async def decision(
        cls,
        db: AsyncSession,
        user: User,
        feature: str,
        *,
        allow_referral: bool = True,
        referral_scope: str | None = None,
    ):
        feature = ALIASES.get(feature, feature)
        from app.modules.costs.models import Control
        from app.modules.costs.policy import release

        if feature not in ("exercises", "mock_tests", ORAL_PRACTICE, *AI_COSTS):
            raise AppException("Fonctionnalité inconnue.", "INVALID_FEATURE", 422)
        now = dt.datetime.now(dt.UTC)
        profile = await cls.profile(db, user.id)
        timezone = (
            (profile.learning_preferences or {}).get("quota_timezone", profile.timezone)
            if profile
            else "UTC"
        )
        tz = zone(timezone)
        local = now.astimezone(tz)
        cycle = "one_time"
        if feature == ORAL_PRACTICE:
            period, limit, reset = "oral-trial", 180, None
        elif settings.LEARNING_PAID_PACKAGES_ENABLED and feature in ("exercises", "mock_tests"):
            period, limit, reset = "included-lifetime", 15 if feature == "exercises" else 1, None
        elif feature == "exercises":
            cycle = "day"
            period, limit = local.date().isoformat(), 10
            reset = dt.datetime.combine(local.date() + dt.timedelta(days=1), dt.time(), tzinfo=tz)
        elif feature == "mock_tests":
            cycle = "calendar_month"
            period, limit = local.strftime("%Y-%m"), 1
            reset = dt.datetime(
                local.year + (local.month == 12), local.month % 12 + 1, 1, tzinfo=tz
            )
        else:
            period, limit, reset = "trial", 1, None
        subscription = await cls.membership(db, user.id, feature)
        grant = await db.scalar(
            select(UserEntitlementGrant)
            .where(
                UserEntitlementGrant.user_id == user.id,
                UserEntitlementGrant.is_active.is_(True),
                UserEntitlementGrant.feature_key.in_([feature, f"unlimited_{feature}"]),
                or_(
                    UserEntitlementGrant.expires_at.is_(None), UserEntitlementGrant.expires_at > now
                ),
            )
            .order_by(UserEntitlementGrant.expires_at.asc().nulls_first(), UserEntitlementGrant.id)
            .limit(1)
        )
        prep = subscription and subscription.product.sku.lower() in (
            "prep",
            "tef-prep",
            "prep_monthly",
            "prep-monthly",
        )
        legacy = bool(
            subscription
            and any(
                ent.feature_key in (feature, f"unlimited_{feature}") and ent.is_unlimited
                for ent in subscription.product.entitlements
            )
        )
        unlimited = (
            user.role == UserRole.ADMIN
            or bool(grant)
            or legacy
            or bool(prep and feature not in AI_COSTS)
        )
        used = (
            await db.scalar(
                select(func.coalesce(func.sum(LearningUsage.units), 0)).where(
                    LearningUsage.user_id == user.id,
                    LearningUsage.feature == feature,
                    LearningUsage.period == period,
                    LearningUsage.status.in_(["reserved", "consumed"]),
                )
            )
            or 0
        )
        remaining = max(0, limit - used)
        if subscription and not prep and not unlimited:
            finite = max(
                (
                    ent.limit_units
                    for ent in subscription.product.entitlements
                    if ent.feature_key in (feature, f"unlimited_{feature}") and not ent.is_unlimited
                ),
                default=0,
            )
            if finite:
                from app.modules.billing.models import AIUsageRecord

                period = f"s:{subscription.id.hex}:{utc(subscription.current_period_start).strftime('%Y%m%d')}"
                used = (
                    await db.scalar(
                        select(func.coalesce(func.sum(LearningUsage.units), 0)).where(
                            LearningUsage.user_id == user.id,
                            LearningUsage.feature == feature,
                            LearningUsage.period == period,
                            LearningUsage.status.in_(["reserved", "consumed"]),
                        )
                    )
                    or 0
                )
                old = (
                    await db.scalar(
                        select(func.coalesce(func.sum(AIUsageRecord.units), 0)).where(
                            AIUsageRecord.user_id == user.id,
                            AIUsageRecord.feature.in_(
                                [feature, "mock_test"] if feature == "mock_tests" else [feature]
                            ),
                            AIUsageRecord.provider != "learning_access",
                            AIUsageRecord.created_at >= subscription.current_period_start,
                            AIUsageRecord.created_at < subscription.current_period_end,
                        )
                    )
                    or 0
                )
                limit = finite
                remaining = max(0, limit - used - old)
                reset = utc(subscription.current_period_end)
                cycle = "billing_period"
            elif feature in AI_COSTS:
                limit = 0
                remaining = 0
        elif prep and feature in AI_COSTS:
            limit = 0
            remaining = 0
        if prep and feature in AI_COSTS:
            await cls.allowance(db, user)
        pack_remaining = 0
        if (
            feature in PACK_LIMITS
            and settings.LEARNING_PAID_PACKAGES_ENABLED
            and subscription
            and subscription.product.sku in LEARNING_PLAN_SKUS
        ):
            pack_remaining = sum(
                available for _, available in await pack_balances(db, user.id, feature)
            )
        redeemed = (
            await referral_allowances(db, user.id, feature, referral_scope)
            if allow_referral and feature in RATES
            else []
        )
        referral_remaining = sum(units for _, units in redeemed)
        wallet_cost = AI_COSTS.get(feature, 0)
        balance = (
            await CreditsService.get_balance(db, user.id, feature_key=feature) if wallet_cost else 0
        )
        cost = (
            wallet_cost
            if not (unlimited or remaining or pack_remaining or referral_remaining)
            else 0
        )
        enabled = feature not in (*AI_COSTS, ORAL_PRACTICE) or bool(
            settings.GEMINI_API_KEY
            and getattr(
                settings,
                "AI_WRITING_ENABLED" if feature == "ai_writing" else "AI_SPEAKING_ENABLED",
                False,
            )
        )
        if feature in (*AI_COSTS, ORAL_PRACTICE):
            paused = (await release(db))["paused"]
            group = "ai_writing" if feature == "ai_writing" else "ai_speaking"
            enabled = (
                enabled
                and "ai" not in paused
                and group not in paused
                and not await db.get(Control, f"pause:{user.id}")
            )
        return {
            "entitlement_version": (
                grant.id if grant else None,
                subscription.id if subscription else None,
                subscription.current_period_start if subscription else None,
                subscription.current_period_end if subscription else None,
                limit,
                cycle,
            ),
            "feature": feature,
            "allowed": enabled
            and (
                unlimited
                or remaining > 0
                or pack_remaining > 0
                or referral_remaining > 0
                or (cost > 0 and balance >= cost)
            ),
            "unlimited": unlimited,
            "unlimited_until": (
                None
                if user.role == UserRole.ADMIN
                else grant.expires_at
                if grant
                else subscription.current_period_end
                if unlimited and subscription
                else None
            ),
            "remaining": None if unlimited else remaining,
            "pack_remaining": pack_remaining,
            "referral_remaining": referral_remaining,
            "referral_redemption_id": redeemed[0][0].id if redeemed else None,
            "included_limit": None if unlimited else limit,
            "included_cycle": cycle if limit and not unlimited else None,
            "included_scope": "section_a"
            if feature == "ai_writing"
            and settings.LEARNING_PAID_PACKAGES_ENABLED
            and subscription is None
            and not unlimited
            else None,
            "reset_at": reset,
            "timezone": str(tz),
            "credit_cost": cost,
            "wallet_credit_cost": wallet_cost,
            "credit_balance": balance,
            "requires_confirmation": cost > 0,
            "period": period,
            "enabled": enabled,
            "upgrade_path": "/billing",
            "alternative_path": "/progress",
        }

    @classmethod
    async def allowances(cls, db: AsyncSession, user: User):
        features = ("exercises", "mock_tests", "ai_writing", "ai_speaking", ORAL_PRACTICE)
        return [await cls.decision(db, user, feature) for feature in features]

    @classmethod
    async def uses_oral_minutes(cls, db: AsyncSession, user: User) -> bool:
        return True

    @classmethod
    async def reserve_oral_connection(
        cls, db: AsyncSession, user: User, session_id, reference: str, max_seconds: int
    ) -> int:
        """Reserve at most the remaining seconds for one live Gemini connection."""
        import math

        from app.modules.billing.simulation_seconds import find_hold, reserve_connection

        await db.scalar(select(User.id).where(User.id == user.id).with_for_update())
        now = dt.datetime.now(dt.UTC)
        prior = await db.scalar(
            select(LearningUsage).where(
                LearningUsage.user_id == user.id,
                LearningUsage.feature == ORAL_PRACTICE,
                LearningUsage.reference == reference,
            )
        )
        if prior:
            raise AppException("Connexion déjà réservée.", "ORAL_ALREADY_ACTIVE", 409)
        pending = (
            await db.scalars(
                select(LearningUsage).where(
                    LearningUsage.user_id == user.id,
                    LearningUsage.feature == ORAL_PRACTICE,
                    LearningUsage.status == "reserved",
                    LearningUsage.assessment_terms["reserved_seconds"].as_integer().is_(None),
                )
            )
        ).all()
        reservations = await pack_allocations(db, list(pending))
        if any(
            utc(record.created_at)
            + dt.timedelta(
                seconds=(record.assessment_terms or {}).get("cap", record.units)
                + sum(row.units for row in reservations.get(record.id, []))
            )
            > now
            for record in pending
        ):
            raise AppException("Une pratique orale est déjà en cours.", "ORAL_ALREADY_ACTIVE", 409)

        hold = await find_hold(db, user.id, session_id)
        decision = await cls.decision(db, user, ORAL_PRACTICE)
        if hold:
            if not decision["enabled"]:
                raise AppException("Pratique orale indisponible.", "LEARNING_LIMIT_REACHED", 402)
            seconds = await reserve_connection(db, hold, reference, max_seconds)
            await db.commit()
            return seconds
        seconds = max_seconds
        if not decision["unlimited"]:
            seconds = min(seconds, decision["remaining"] + decision["pack_remaining"])
        if decision["reset_at"]:
            seconds = min(seconds, math.floor((decision["reset_at"] - now).total_seconds()))
        if not decision["allowed"] or seconds <= 0:
            raise AppException("Temps de pratique orale épuisé.", "LEARNING_LIMIT_REACHED", 402)
        included = seconds if decision["unlimited"] else min(seconds, decision["remaining"])
        record = LearningUsage(
            user_id=user.id,
            feature=ORAL_PRACTICE,
            reference=reference,
            target_id=session_id,
            period=decision["period"],
            status="reserved",
            units=included,
            created_at=now,
        )
        db.add(record)
        if seconds > included:
            await db.flush()
            await allocate_pack_units(db, record, seconds - included)
        await db.commit()
        return seconds

    @classmethod
    async def settle_oral_connection(
        cls, db: AsyncSession, user_id, reference: str, elapsed_seconds: int
    ) -> None:
        await db.scalar(select(User.id).where(User.id == user_id).with_for_update())
        record = await db.scalar(
            select(LearningUsage)
            .where(
                LearningUsage.user_id == user_id,
                LearningUsage.feature == ORAL_PRACTICE,
                LearningUsage.reference == reference,
                LearningUsage.status == "reserved",
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if record and (record.assessment_terms or {}).get("cap"):
            from app.modules.billing.simulation_seconds import settle_connection

            await settle_connection(db, record, elapsed_seconds)
        elif record and not record.assessment_terms:
            record.units = min(record.units, max(0, elapsed_seconds))
            pack_elapsed = max(0, elapsed_seconds - record.units)
            allocations = (await pack_allocations(db, [record])).get(record.id, [])
            for allocation in allocations:
                allocation.units = min(allocation.units, pack_elapsed)
                pack_elapsed -= allocation.units
            record.status = "consumed"
        await db.commit()

    @classmethod
    async def consume(
        cls,
        db,
        user,
        feature,
        reference,
        *,
        confirmed=False,
        reserve=False,
        allow_referral=True,
        referral_only=False,
        referral_scope=None,
    ):
        await db.scalar(select(User.id).where(User.id == user.id).with_for_update())
        feature = ALIASES.get(feature, feature)
        existing = await db.scalar(
            select(LearningUsage).where(
                LearningUsage.user_id == user.id,
                LearningUsage.feature == feature,
                LearningUsage.reference == str(reference),
            )
        )
        if existing and existing.status != "released":
            return existing
        await cls.allowance(db, user)
        if feature == "ai_writing" and referral_scope is None:
            referral_scope = "general"
        decision = await cls.decision(
            db, user, feature, allow_referral=allow_referral, referral_scope=referral_scope
        )
        if not decision["allowed"] or (referral_only and not decision["referral_remaining"]):
            metrics.inc("learning_quota_denied_total", labels={"feature": feature})
            raise AppException(
                "Votre allocation est épuisée. Consultez la prochaine remise à zéro ou les options disponibles.",
                "LEARNING_LIMIT_REACHED",
                402,
            )
        if decision["requires_confirmation"] and not confirmed:
            raise AppException(
                "Confirmez le coût en crédits avant de continuer.",
                "CREDIT_CONFIRMATION_REQUIRED",
                409,
            )
        profile = await cls.profile(db, user.id)
        if profile and "quota_timezone" not in (profile.learning_preferences or {}):
            profile.learning_preferences = {
                **(profile.learning_preferences or {}),
                "quota_timezone": profile.timezone,
            }
        generation = existing.generation + 1 if existing else 1
        if decision["credit_cost"]:
            await CreditsService.consume_credits(
                db,
                user.id,
                decision["credit_cost"],
                feature,
                reference_id=f"{reference}:{generation}",
                reference_type="learning_usage",
            )
        record = existing or LearningUsage(
            user_id=user.id, feature=feature, reference=str(reference)
        )
        record.generation = generation
        record.period = decision["period"]
        use_pack = (
            not referral_only
            and not decision["unlimited"]
            and not decision["remaining"]
            and decision["pack_remaining"] > 0
        )
        use_referral = referral_only or (
            not decision["unlimited"]
            and not decision["remaining"]
            and not use_pack
            and decision["referral_remaining"] > 0
        )
        record.referral_redemption_id = decision["referral_redemption_id"] if use_referral else None
        record.referral_scope = referral_scope if use_referral else None
        record.units = (
            0 if decision["unlimited"] or decision["credit_cost"] or use_pack or use_referral else 1
        )
        record.credits = decision["credit_cost"]
        record.status = "reserved" if reserve else "consumed"
        db.add(record)
        await db.flush()
        if use_pack:
            await allocate_pack_units(db, record, 1)
        return record

    @classmethod
    async def release(cls, db, user_id, feature, reference):
        await db.scalar(select(User.id).where(User.id == user_id).with_for_update())
        record = await db.scalar(
            select(LearningUsage)
            .where(
                LearningUsage.user_id == user_id,
                LearningUsage.feature == feature,
                LearningUsage.reference == str(reference),
            )
            .with_for_update()
        )
        if not record or record.status == "released":
            return
        if record.credits:
            consumptions = (
                await db.scalars(
                    select(CreditConsumption).where(
                        CreditConsumption.user_id == user_id,
                        CreditConsumption.reference_type == "learning_usage",
                        CreditConsumption.reference_id == f"{reference}:{record.generation}",
                        CreditConsumption.feature_key == feature,
                    )
                )
            ).all()
            # Restore the original restricted tranches; never turn promotional credits into unrestricted purchases.
            account = await CreditsService.get_or_create_account(db, user_id, for_update=True)
            for consumption in consumptions:
                grant = await db.get(CreditGrant, consumption.grant_id)
                if grant:
                    if grant.expires_at and utc(grant.expires_at) <= dt.datetime.now(dt.UTC):
                        await CreditsService.grant_credits(
                            db,
                            user_id,
                            consumption.credits_consumed,
                            grant.grant_type,
                            reason="Restauration après traitement interrompu",
                            expires_at=dt.datetime.now(dt.UTC) + dt.timedelta(days=1),
                            allowed_features=grant.allowed_features,
                        )
                    else:
                        grant.remaining_credits += consumption.credits_consumed
                        account.balance += consumption.credits_consumed
        if record.credits:
            from app.modules.billing.enums import LedgerEntryType
            from app.modules.billing.models import BillingLedgerEntry

            db.add(
                BillingLedgerEntry(
                    user_id=user_id,
                    entry_type=LedgerEntryType.ADJUSTMENT,
                    amount_cents=record.credits,
                    currency="EUR",
                    reference_type="learning_credit_release",
                    reference_id=f"{record.id}:{record.generation}",
                    provider="internal",
                    description="Restauration des crédits après interruption de traitement",
                )
            )
        record.status = "released"
        await db.flush()
