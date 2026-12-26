"""Idempotent learning usage and verified referral rewards."""

import datetime
import uuid

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import TimeStampedUUIDModel


class LearningUsage(TimeStampedUUIDModel):
    assessment_terms: Mapped[dict | None] = mapped_column(JSON)
    __tablename__ = "learning_usage"
    __table_args__ = (
        UniqueConstraint("user_id", "feature", "reference", name="uq_learning_usage_reference"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    feature: Mapped[str] = mapped_column(String(40), index=True)
    reference: Mapped[str] = mapped_column(String(100))
    source_entity_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    target_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True, index=True)
    period: Mapped[str] = mapped_column(String(50), index=True)
    units: Mapped[int] = mapped_column(Integer, default=1)
    generation: Mapped[int] = mapped_column(Integer, default=1)
    credits: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="consumed")
    referral_redemption_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("learning_referral_redemptions.id", ondelete="SET NULL"), index=True
    )
    referral_scope: Mapped[str | None] = mapped_column(String(20))


class LearningReferralRedemption(TimeStampedUUIDModel):
    __tablename__ = "learning_referral_redemptions"
    __table_args__ = (
        UniqueConstraint("user_id", "request_id", name="uq_learning_referral_redemption_request"),
        CheckConstraint(
            "credits > 0 AND units > 0", name="ck_learning_referral_redemption_positive"
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    request_id: Mapped[uuid.UUID]
    feature: Mapped[str] = mapped_column(String(40))
    units: Mapped[int] = mapped_column(Integer)
    credits: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime.datetime] = mapped_column(DateTime(timezone=True))


class LearningPackAllocation(TimeStampedUUIDModel):
    """Usage reserved or spent from a confirmed one-time pack order item."""

    __tablename__ = "learning_pack_allocations"
    __table_args__ = (
        UniqueConstraint(
            "usage_id", "order_item_id", "generation", name="uq_learning_pack_allocation"
        ),
        CheckConstraint("units >= 0", name="ck_learning_pack_units_nonnegative"),
    )
    usage_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("learning_usage.id", ondelete="CASCADE"))
    order_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("order_items.id", ondelete="CASCADE"), index=True
    )
    generation: Mapped[int] = mapped_column(Integer)
    units: Mapped[int] = mapped_column(Integer)


class LearningReferralCode(TimeStampedUUIDModel):
    __tablename__ = "learning_referral_codes"
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    code: Mapped[str] = mapped_column(String(40), unique=True)


class LearningReferral(TimeStampedUUIDModel):
    __tablename__ = "learning_referrals"
    inviter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    invitee_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[str] = mapped_column(String(25), default="qualifying")
    qualifying_timezone: Mapped[str] = mapped_column(String(50), default="UTC")
    reward_period: Mapped[str | None] = mapped_column(String(10), nullable=True)
    reward_grant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("credit_grants.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    invitee_reward_grant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("credit_grants.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    rewarded_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
