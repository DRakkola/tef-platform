"""Signup-time attribution and rewards based on verified learning events."""

import datetime as dt
import secrets

import jwt
from sqlalchemy import func, select

from app.core.config import settings
from app.core.metrics import metrics
from app.modules.billing.credits_service import CreditsService
from app.modules.billing.enums import CreditGrantType
from app.modules.billing.learning_access import LearningAccess, utc, zone
from app.modules.billing.learning_access_models import LearningReferral, LearningReferralCode
from app.modules.billing.referral_catalog import (
    MONTHLY_INVITER_CAP,
    RATES,
    REFERRAL_REDEMPTION,
    REWARD,
    REWARD_DAYS,
    redemption_available,
)
from app.modules.billing.referral_redemptions import allowances
from app.modules.learning.journey_models import LearningCompletion
from app.modules.users.models import User, UserRole

COOKIE = "learning_referral"
PENDING_COOKIE = "learning_referral_pending"
COOKIE_TTL = 30 * 86400


class ReferralService:
    @staticmethod
    def enabled():
        return settings.LEARNING_REFERRALS_ENABLED

    @staticmethod
    def token(code, previous=None):
        now = dt.datetime.now(dt.UTC)
        earliest = now - dt.timedelta(seconds=COOKIE_TTL)
        history = [
            (previous_code, when.isoformat())
            for previous_code, when in ReferralService.clicks(previous)
            if when >= earliest
        ]
        history.append((code, now.isoformat()))
        return jwt.encode(
            {
                "clicks": history[-16:],
                "exp": now + dt.timedelta(seconds=COOKIE_TTL),
                "aud": "learning-referral",
            },
            settings.SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
        )

    @staticmethod
    def decode(token):
        if not token:
            return None
        try:
            return jwt.decode(
                token,
                settings.SECRET_KEY,
                algorithms=[settings.JWT_ALGORITHM],
                audience="learning-referral",
            )
        except jwt.PyJWTError:
            return None

    @classmethod
    def clicks(cls, token):
        data = cls.decode(token)
        if not data:
            return []
        history = data.get("clicks", [(data.get("code"), data.get("issued_at"))])
        return [
            (code, dt.datetime.fromisoformat(stamp)) for code, stamp in history if code and stamp
        ]

    @classmethod
    async def claim(cls, db, user, token):
        if not cls.enabled() or not token or user.role != UserRole.STUDENT:
            return
        created = utc(user.created_at)
        latest = next(
            (
                code
                for code, stamp in reversed(cls.clicks(token))
                if created - dt.timedelta(seconds=COOKIE_TTL) <= stamp <= created
            ),
            None,
        )
        if not latest:
            return
        from app.modules.learning.journey_service import JourneyService

        await JourneyService.lock_user(db, user.id)
        if await db.scalar(
            select(LearningReferral.id).where(LearningReferral.invitee_id == user.id)
        ):
            return
        code = await db.scalar(
            select(LearningReferralCode).where(LearningReferralCode.code == latest)
        )
        if not code or code.user_id == user.id:
            if code:
                metrics.inc("learning_referral_rejected_total", labels={"reason": "self_referral"})
            return
        profile = await LearningAccess.profile(db, user.id)
        timezone = profile.timezone if profile else "UTC"
        db.add(
            LearningReferral(
                inviter_id=code.user_id,
                invitee_id=user.id,
                qualifying_timezone=timezone,
                created_at=created,
            )
        )
        await db.flush()

    @staticmethod
    async def milestones(db, referral):
        from app.modules.learning.journey_service import JourneyService

        invitee = await db.get(User, referral.invitee_id)
        stamps = await db.stream_scalars(
            select(LearningCompletion.created_at)
            .where(
                LearningCompletion.user_id == referral.invitee_id,
                LearningCompletion.source_type == "exercise",
                LearningCompletion.created_at >= referral.created_at,
            )
            .order_by(LearningCompletion.created_at.desc())
            .execution_options(yield_per=100)
        )
        timezone = zone(referral.qualifying_timezone)
        days = set()
        try:
            async for stamp in stamps:
                days.add(utc(stamp).astimezone(timezone).date())
                if len(days) == 3:
                    break
        finally:
            await stamps.close()
        return (
            bool(invitee and invitee.is_verified and invitee.is_active),
            bool(await JourneyService.baseline(db, referral.invitee_id)),
            len(days),
        )

    @classmethod
    async def qualify(cls, db, invitee_id):
        if not cls.enabled():
            return
        referral = await db.scalar(
            select(LearningReferral).where(LearningReferral.invitee_id == invitee_id)
        )
        if not referral or referral.status in ("credited", "rejected", "cap_reached"):
            return
        await db.execute(
            select(User.id)
            .where(User.id.in_((referral.inviter_id, referral.invitee_id)))
            .order_by(User.id)
            .with_for_update()
        )
        await db.refresh(referral)
        if referral.status in ("credited", "rejected", "cap_reached"):
            return
        verified, baseline, days = await cls.milestones(db, referral)
        referral.updated_at = dt.datetime.now(dt.UTC)
        if not (verified and baseline and days >= 3):
            return
        period = dt.datetime.now(dt.UTC).strftime("%Y-%m")
        count = (
            await db.scalar(
                select(func.count())
                .select_from(LearningReferral)
                .where(
                    LearningReferral.inviter_id == referral.inviter_id,
                    LearningReferral.reward_period == period,
                    LearningReferral.status == "credited",
                )
            )
            or 0
        )
        expiry = dt.datetime.now(dt.UTC) + dt.timedelta(days=REWARD_DAYS)
        invitee_grant = await CreditsService.grant_credits(
            db,
            referral.invitee_id,
            REWARD,
            CreditGrantType.PROMOTIONAL_GRANT,
            reason="Bonus de bienvenue · Parrainage",
            expires_at=expiry,
            allowed_features=[REFERRAL_REDEMPTION],
        )
        referral.invitee_reward_grant_id = invitee_grant.id
        if count * REWARD < MONTHLY_INVITER_CAP:
            inviter_grant = await CreditsService.grant_credits(
                db,
                referral.inviter_id,
                REWARD,
                CreditGrantType.PROMOTIONAL_GRANT,
                reason="Parrainage · invitation validée",
                expires_at=expiry,
                allowed_features=[REFERRAL_REDEMPTION],
            )
            referral.reward_grant_id = inviter_grant.id
            referral.status = "credited"
        else:
            referral.status = "cap_reached"
        metrics.inc("learning_referral_rewarded_total")
        referral.reward_period = period
        referral.rewarded_at = dt.datetime.now(dt.UTC)
        await db.flush()

    @classmethod
    async def status(cls, db, user, page=1, page_size=20):
        from app.modules.learning.journey_service import JourneyService

        await JourneyService.lock_user(db, user.id)
        code = await db.scalar(
            select(LearningReferralCode).where(LearningReferralCode.user_id == user.id)
        )
        if not code and cls.enabled():
            code = LearningReferralCode(user_id=user.id, code=secrets.token_urlsafe(18))
            db.add(code)
            await db.flush()
        total = (
            await db.scalar(
                select(func.count())
                .select_from(LearningReferral)
                .where(LearningReferral.inviter_id == user.id)
            )
            or 0
        )
        referrals = (
            await db.scalars(
                select(LearningReferral)
                .where(LearningReferral.inviter_id == user.id)
                .order_by(LearningReferral.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
        items = []
        for row in referrals:
            verified, baseline, days = await cls.milestones(db, row)
            items.append(
                {
                    "id": row.id,
                    "status": row.status,
                    "email_verified": verified,
                    "diagnostic_completed": baseline,
                    "practice_days": min(3, days),
                    "reward_credits": REWARD if row.reward_grant_id else 0,
                    "invitee_reward_credits": REWARD if row.invitee_reward_grant_id else 0,
                    "rewarded_at": row.rewarded_at,
                }
            )
        earned = (
            await db.scalar(
                select(func.count())
                .select_from(LearningReferral)
                .where(
                    LearningReferral.inviter_id == user.id,
                    LearningReferral.reward_period == dt.datetime.now(dt.UTC).strftime("%Y-%m"),
                    LearningReferral.status == "credited",
                )
            )
            or 0
        )
        rates = []
        for feature, (cost, units) in RATES.items():
            rates.append(
                {
                    "feature": feature,
                    "cost": cost,
                    "units": units,
                    "available": redemption_available(feature),
                }
            )
        balances = []
        for feature in ("exercises", "mock_tests", "ai_writing", "ai_speaking"):
            available = await allowances(db, user.id, feature)
            units = sum(units for _, units in available)
            if units:
                balances.append(
                    {"feature": feature, "units": units, "next_expiry": available[0][0].expires_at}
                )
        incoming = await db.scalar(
            select(LearningReferral).where(LearningReferral.invitee_id == user.id)
        )
        return {
            "enabled": cls.enabled(),
            "code": code.code if code and cls.enabled() else None,
            "share_path": f"/api/v1/referrals/r/{code.code}" if code and cls.enabled() else None,
            "credits_earned_this_month": earned * REWARD,
            "monthly_cap": MONTHLY_INVITER_CAP,
            "reward_per_referral": REWARD,
            "reward_days": REWARD_DAYS,
            "balance": await CreditsService.get_balance(db, user.id, REFERRAL_REDEMPTION),
            "rates": rates,
            "allowances": balances,
            "welcome_rewarded": bool(incoming and incoming.invitee_reward_grant_id),
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }
