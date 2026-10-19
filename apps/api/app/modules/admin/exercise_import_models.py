"""SQLAlchemy models for Exercise Import staging jobs and staged rows."""

from __future__ import annotations

import datetime
import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import TimeStampedUUIDModel

if TYPE_CHECKING:
    from app.modules.assessments.models import Skill
    from app.modules.learning.models import Exercise
    from app.modules.users.models import User


class ExerciseImportJob(TimeStampedUUIDModel):
    """Staging job record tracking a bulk exercise file upload and validation outcome."""

    __tablename__ = "exercise_import_jobs"

    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    file_format: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(30),
        default="staged",
        nullable=False,
        index=True,
    )
    schema_version: Mapped[str] = mapped_column(
        String(50),
        default="tef.exercise.import.v1",
        nullable=False,
    )
    total_rows: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    valid_rows: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    invalid_rows: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    committed_rows: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    error_summary: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    import_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    duplicate_summary: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )

    created_by: Mapped[User] = relationship("User", foreign_keys=[created_by_user_id])
    rows: Mapped[list[ExerciseImportRow]] = relationship(
        "ExerciseImportRow",
        back_populates="job",
        cascade="all, delete-orphan",
        order_by="ExerciseImportRow.row_number",
    )

    __table_args__ = (
        Index("ix_exercise_import_jobs_status_created", "status", "created_at"),
    )


class ExerciseImportRow(TimeStampedUUIDModel):
    """Isolated staged exercise row holding raw, normalized, and validation states."""

    __tablename__ = "exercise_import_rows"

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("exercise_import_jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    row_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    external_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )
    raw_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
    )
    normalized_payload: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    validation_status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        nullable=False,
        index=True,
    )
    validation_errors: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        default=list,
        nullable=False,
    )

    # Future-compatible taxonomy fields (Phase 2)
    taxonomy_status: Mapped[str] = mapped_column(
        String(30),
        default="unverified",
        nullable=False,
    )
    resolved_skill_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("skills.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_subskill_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("skills.id", ondelete="SET NULL"),
        nullable=True,
    )
    ai_confidence: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )
    ai_rationale: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Future-compatible canonical exercise reference (Phase 3)
    created_exercise_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("exercises.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Phase 2 taxonomy tracking and human review protection
    taxonomy_suggestions: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    approved_taxonomy: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    taxonomy_issues: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        default=list,
        nullable=False,
    )
    is_human_reviewed: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        index=True,
    )

    # Phase 3 duplicate detection and commit tracking
    content_hash: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )
    duplicate_status: Mapped[str] = mapped_column(
        String(30),
        default="not_checked",
        nullable=False,
        index=True,
    )
    duplicate_resolution: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )
    duplicate_matches: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        default=list,
        nullable=False,
    )
    commit_status: Mapped[str] = mapped_column(
        String(30),
        default="uncommitted",
        nullable=False,
        index=True,
    )
    commit_error: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )

    job: Mapped[ExerciseImportJob] = relationship("ExerciseImportJob", back_populates="rows")
    resolved_skill: Mapped[Skill | None] = relationship("Skill", foreign_keys=[resolved_skill_id])
    resolved_subskill: Mapped[Skill | None] = relationship("Skill", foreign_keys=[resolved_subskill_id])
    created_exercise: Mapped[Exercise | None] = relationship("Exercise", foreign_keys=[created_exercise_id])

    @property
    def job_filename(self) -> str | None:
        """Expose parent job filename for unified row listings."""
        return self.job.file_name if self.job is not None else None

    __table_args__ = (
        Index("ix_exercise_import_rows_job_status", "job_id", "validation_status"),
        Index("ix_exercise_import_rows_job_row", "job_id", "row_number"),
    )
