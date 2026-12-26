"""ORM models for evidence_events and evidence_contributions (Alembic 0074).

Schema mirrors migration 0074 ``0074_evidence_events_and_contributions``
exactly: no extra columns beyond the migration.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, String, Float, UniqueConstraint, CheckConstraint, DateTime, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

__all__ = ["EvidenceEvent", "EvidenceContribution"]


class EvidenceEvent(Base):
    """Canonical G1 objective evidence event (one per attempt item + policy version)."""

    __tablename__ = "evidence_events"

    __table_args__ = (
        UniqueConstraint("event_key", name="uq_evidence_event_key"),
        CheckConstraint(
            "source IN ('diagnostic','focused_drill','variable_test','partial_simulation','full_simulation','ai_productive','human_productive')",
            name="ck_evidence_source",
        ),
        CheckConstraint(
            "outcome IN ('correct','incorrect','unanswered','not_reached','technical_failure','invalidated','hint_used')",
            name="ck_evidence_outcome",
        ),
        CheckConstraint(
            "status IN ('mastery_evidence','behavior_only','voided','suppressed')",
            name="ck_evidence_status",
        ),
        Index("ix_evidence_events_learner", "learner_id"),
        Index("ix_evidence_events_key", "event_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    learner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    source: Mapped[str] = mapped_column(String(30), nullable=False)
    outcome: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    event_key: Mapped[str] = mapped_column(String(255), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(50), nullable=False)
    source_factor: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    item_quality_factor: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    exposure_factor: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    observation_weight: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
    )
    stimulus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    question_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    activity_attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    policy_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class EvidenceContribution(Base):
    """One skill-level contribution derived from a parent evidence event."""

    __tablename__ = "evidence_contributions"

    __table_args__ = (
        UniqueConstraint(
            "event_id", "skill_code", "cefr_level", name="uq_evidence_contrib_key"
        ),
        CheckConstraint(
            "activation_state IN ('active','superseded','voided')",
            name="ck_evidence_contrib_state",
        ),
        Index("ix_evidence_contrib_event", "event_id"),
        Index("ix_evidence_contrib_skill", "skill_code", "cefr_level"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    skill_code: Mapped[str] = mapped_column(String(50), nullable=False)
    cefr_level: Mapped[str] = mapped_column(String(10), nullable=False)
    skill_weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    observation_weight: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    contribution_weight: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    outcome: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    weighted_success: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    weighted_failure: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    activation_state: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    event_key: Mapped[str] = mapped_column(String(255), nullable=False)
    stimulus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
