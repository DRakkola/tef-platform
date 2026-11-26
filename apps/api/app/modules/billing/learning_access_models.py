"""Idempotent learning usage and verified referral rewards."""

import datetime
import uuid

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import TimeStampedUUIDModel


class LearningUsage(TimeStampedUUIDModel):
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
    rewarded_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
