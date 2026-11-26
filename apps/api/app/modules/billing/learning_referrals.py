"""First-touch attribution and rewards based only on verified server learning events."""

import datetime as dt
import secrets

import jwt
from sqlalchemy import func, select

from app.core.config import settings
from app.core.metrics import metrics
from app.modules.billing.credits_service import CreditsService
from app.modules.billing.enums import CreditGrantType
from app.modules.billing.learning_access import utc, zone
from app.modules.billing.learning_access_models import LearningReferral, LearningReferralCode
from app.modules.learning.journey_models import LearningCompletion
from app.modules.users.models import User, UserRole

COOKIE = "learning_referral"


class ReferralService:
    @staticmethod
    def enabled():
        return bool(
            settings.LEARNING_REFERRALS_ENABLED
            and settings.AI_WRITING_ENABLED
            and settings.AI_SPEAKING_ENABLED
            and settings.GEMINI_API_KEY
        )

    @staticmethod
    def token(code):
        now = dt.datetime.now(dt.UTC)
        return jwt.encode(
            {
                "code": code,
                "issued_at": now.isoformat(),
                "exp": now + dt.timedelta(days=30),
                "aud": "learning-referral",
            },
            settings.SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
        )

    @staticmethod
    def decode(token):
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
    async def claim(cls, db, user, token):
        if not cls.enabled() or not token or user.role != UserRole.STUDENT:
            return
        data = cls.decode(token)
        if not data or utc(user.created_at) < dt.datetime.fromisoformat(data["issued_at"]):
            return  # Existing accounts cannot acquire referral attribution.
        from app.modules.learning.journey_service import JourneyService

        await JourneyService.lock_user(db, user.id)
        if await db.scalar(
            select(LearningReferral.id).where(LearningReferral.invitee_id == user.id)
        ):
            return
        code = await db.scalar(
            select(LearningReferralCode).where(LearningReferralCode.code == data["code"])
        )
        if not code or code.user_id == user.id:
            if code:
                metrics.inc("learning_referral_rejected_total", labels={"reason": "self_referral"})
            return
        profile = await db.get(User, user.id)
        timezone = profile.student_profile.timezone if profile.student_profile else "UTC"
        db.add(
            LearningReferral(
                inviter_id=code.user_id, invitee_id=user.id, qualifying_timezone=timezone
            )
        )
        await db.flush()

    @staticmethod
    async def milestones(db, referral):
        from app.modules.learning.journey_service import JourneyService

        invitee = await db.get(User, referral.invitee_id)
        times = (
            await db.scalars(
                select(LearningCompletion.created_at)
                .where(
                    LearningCompletion.user_id == referral.invitee_id,
                    LearningCompletion.source_type == "exercise",
                    LearningCompletion.created_at >= referral.created_at,
                )
                .limit(2000)
            )
        ).all()
        days = {utc(stamp).astimezone(zone(referral.qualifying_timezone)).date() for stamp in times}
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
        from app.modules.learning.journey_service import JourneyService

        await JourneyService.lock_user(db, referral.inviter_id)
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
        if count >= 4:
            referral.status = "cap_reached"
            return  # No later grant for this milestone: cap is explicit in the referral UI.
        grant = await CreditsService.grant_credits(
            db,
            referral.inviter_id,
            5,
            CreditGrantType.PROMOTIONAL_GRANT,
            reason="Parrainage : activation d’apprentissage vérifiée",
            expires_at=dt.datetime.now(dt.UTC) + dt.timedelta(days=90),
            allowed_features=["ai_writing", "ai_speaking"],
        )
        metrics.inc("learning_referral_rewarded_total")
        referral.status = "credited"
        referral.reward_period = period
        referral.reward_grant_id = grant.id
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
                    "reward_credits": 5 if row.reward_grant_id else 0,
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
        return {
            "enabled": cls.enabled(),
            "code": code.code if code and cls.enabled() else None,
            "share_path": f"/?ref={code.code}" if code and cls.enabled() else None,
            "credits_earned_this_month": earned * 5,
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }
