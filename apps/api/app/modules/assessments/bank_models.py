"""Question-bank group identities, ordered pinned members and append-only snapshots."""

import datetime
import uuid
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import TimeStampedUUIDModel, UUIDModel

DOCUMENT_JSON = JSON().with_variant(JSONB, "postgresql")


class QuestionBankRevision(UUIDModel):
    """Import identity registry; canonical records never depend on editable working rows."""

    __tablename__ = "question_bank_revisions"
    __table_args__ = (
        UniqueConstraint(
            "entity_kind", "external_id", "source_revision", name="uq_bank_revision_identity"
        ),
        CheckConstraint("source_revision >= 1", name="ck_bank_registry_revision"),
        CheckConstraint(
            "entity_kind IN ('sources','assets','rubrics','stimuli','questions','question_groups')",
            name="ck_bank_registry_kind",
        ),
    )
    entity_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    external_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    source_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    canonical_payload: Mapped[dict[str, Any]] = mapped_column(DOCUMENT_JSON, nullable=False)
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    target_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    runtime_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.UTC), nullable=False
    )


class QuestionBankSource(UUIDModel):
    """Versioned bibliographic/provenance metadata, never the source file binary."""

    __tablename__ = "question_bank_sources"
    __table_args__ = (
        UniqueConstraint("external_id", "source_revision", name="uq_bank_source_revision"),
        CheckConstraint("source_revision >= 1", name="ck_bank_source_revision"),
    )
    external_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    source_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    snapshot_payload: Mapped[dict[str, Any]] = mapped_column(DOCUMENT_JSON, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.UTC), nullable=False
    )


class QuestionBankAsset(UUIDModel):
    """Resolve portable asset revisions to existing, private object-storage assets."""

    __tablename__ = "question_bank_assets"
    __table_args__ = (
        UniqueConstraint("external_id", "source_revision", name="uq_bank_asset_revision"),
        CheckConstraint("source_revision >= 1", name="ck_bank_asset_revision"),
    )
    external_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    source_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    media_asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("media_assets.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.UTC), nullable=False
    )


class StimulusVersion(UUIDModel):
    __tablename__ = "stimulus_versions"
    __table_args__ = (
        UniqueConstraint("stimulus_id", "version", name="uq_stimulus_version"),
        UniqueConstraint("stimulus_id", "id", name="uq_stimulus_version_identity"),
        CheckConstraint("version >= 1", name="ck_stimulus_version_positive"),
    )

    stimulus_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("stimuli.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_payload: Mapped[dict[str, Any]] = mapped_column(DOCUMENT_JSON, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.UTC), nullable=False
    )


class QuestionGroup(TimeStampedUUIDModel):
    __tablename__ = "question_groups"
    __table_args__ = (
        CheckConstraint("version >= 1", name="ck_question_group_version_positive"),
        CheckConstraint(
            "modality IN ('reading','listening','writing','speaking')",
            name="ck_question_group_modality",
        ),
        CheckConstraint(
            "assembly_policy IN ('KEEP_TOGETHER','MAY_SPLIT','UNKNOWN')",
            name="ck_question_group_assembly",
        ),
    )

    external_id: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    source_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    instruction: Mapped[str | None] = mapped_column(Text, nullable=True)
    modality: Mapped[str] = mapped_column(String(30), nullable=False)
    task_type_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("task_types.id", ondelete="RESTRICT"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1", nullable=False)
    assembly_policy: Mapped[str] = mapped_column(String(30), default="UNKNOWN", nullable=False)
    classification: Mapped[dict[str, Any]] = mapped_column(
        DOCUMENT_JSON, default=dict, nullable=False
    )
    presentation: Mapped[dict[str, Any]] = mapped_column(
        DOCUMENT_JSON, default=dict, nullable=False
    )
    source_metadata: Mapped[dict[str, Any]] = mapped_column(
        DOCUMENT_JSON, default=dict, nullable=False
    )


class QuestionGroupStimulus(UUIDModel):
    __tablename__ = "question_group_stimuli"
    __table_args__ = (
        UniqueConstraint("group_id", "position", name="uq_group_stimulus_position"),
        UniqueConstraint("group_id", "stimulus_id", name="uq_group_stimulus_member"),
        ForeignKeyConstraint(
            ["stimulus_id", "stimulus_version_id"],
            ["stimulus_versions.stimulus_id", "stimulus_versions.id"],
            ondelete="RESTRICT",
            name="fk_group_stimulus_version_identity",
        ),
        CheckConstraint("position >= 0", name="ck_group_stimulus_position"),
    )

    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("question_groups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stimulus_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    stimulus_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    display_label: Mapped[str | None] = mapped_column(String(255), nullable=True)


class QuestionGroupQuestion(UUIDModel):
    __tablename__ = "question_group_questions"
    __table_args__ = (
        UniqueConstraint("group_id", "position", name="uq_group_question_position"),
        UniqueConstraint("group_id", "question_id", name="uq_group_question_member"),
        ForeignKeyConstraint(
            ["question_id", "question_version_id"],
            ["question_versions.question_id", "question_versions.id"],
            ondelete="RESTRICT",
            name="fk_group_question_version_identity",
        ),
        CheckConstraint("position >= 0", name="ck_group_question_position"),
    )

    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("question_groups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    question_version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)


class QuestionGroupVersion(UUIDModel):
    __tablename__ = "question_group_versions"
    __table_args__ = (
        UniqueConstraint("group_id", "version", name="uq_question_group_version"),
        CheckConstraint("version >= 1", name="ck_question_group_snapshot_version"),
    )

    group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("question_groups.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_payload: Mapped[dict[str, Any]] = mapped_column(DOCUMENT_JSON, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.UTC), nullable=False
    )
