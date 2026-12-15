"""Versioned learning projections. Original reports and grades stay immutable."""

import datetime as dt
import uuid

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import TimeStampedUUIDModel


class Owned:
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )


class Observation(Owned, TimeStampedUUIDModel):
    """One source event per skill, concept or calibrated modality."""

    __tablename__ = "learning_observations"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "source_id", "modality", "kind", "code", "section", name="uq_learning_signal"
        ),
        Index("ix_learning_history", "user_id", "kind", "modality", "observed_at"),
    )
    source_id: Mapped[uuid.UUID]
    modality: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(16))
    code: Mapped[str] = mapped_column(String(120))
    section: Mapped[str] = mapped_column(String(30), default="")
    observed_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    data: Mapped[dict] = mapped_column(JSON)


class ProfileSnapshot(Owned, TimeStampedUUIDModel):
    """Bounded practice aggregates and the next time-sensitive review refresh."""

    __tablename__ = "learning_profile_snapshots"
    __table_args__ = (UniqueConstraint("user_id", name="uq_learning_snapshot_user"),)
    skills: Mapped[dict] = mapped_column(JSON)
    refresh_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class Difficulty(Owned, TimeStampedUUIDModel):
    __tablename__ = "learning_difficulties"
    __table_args__ = (
        UniqueConstraint("user_id", "modality", "code", name="uq_learning_difficulty"),
    )
    modality: Mapped[str] = mapped_column(String(16))
    code: Mapped[str] = mapped_column(String(120))
    state: Mapped[str] = mapped_column(String(24))
    next_review_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    data: Mapped[dict] = mapped_column(JSON)


class Drill(Owned, TimeStampedUUIDModel):
    __tablename__ = "learning_drills"
    __table_args__ = (UniqueConstraint("user_id", "trigger_id", "code", name="uq_learning_drill"),)
    trigger_id: Mapped[uuid.UUID]
    code: Mapped[str] = mapped_column(String(120))
    modality: Mapped[str] = mapped_column(String(16))
    active: Mapped[bool] = mapped_column(default=True)
    data: Mapped[dict] = mapped_column(JSON)
    completed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[dict | None] = mapped_column(JSON)


class PendingErasure(TimeStampedUUIDModel):
    __tablename__ = "learning_file_erasures"
    object_key: Mapped[str] = mapped_column(String(1024), unique=True)
