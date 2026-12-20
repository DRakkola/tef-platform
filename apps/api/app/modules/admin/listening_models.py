"""Durable listening audio generation jobs; binaries live in private storage."""

import datetime
import uuid
from typing import Any, Literal

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimeStampedUUIDModel
from app.modules.admin.listening_schemas import AudioGenerationProfile, SpeakerProfile


class ListeningStudio(Base):
    __tablename__ = "listening_studios"
    stimulus_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stimuli.id", ondelete="CASCADE"), primary_key=True
    )
    revision: Mapped[int] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer)
    script: Mapped[dict[str, Any]] = mapped_column(JSON)
    # Storage keys and provider IDs are server-only. Never merge these from user input.
    resources: Mapped[dict[str, Any]] = mapped_column(JSON)


class ListeningAudioJob(TimeStampedUUIDModel):
    __tablename__ = "listening_audio_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued','running','succeeded','failed','cancelled')",
            name="ck_listening_job_status",
        ),
    )

    stimulus_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stimuli.id", ondelete="CASCADE"), index=True
    )
    stimulus_version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    request_payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    media_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    started_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def operation(self) -> Literal["generation", "transcription"]:
        return (
            "transcription"
            if self.request_payload.get("operation") == "transcription"
            else "generation"
        )

    @property
    def profile(self) -> AudioGenerationProfile | None:
        profile = self.request_payload.get("profile")
        return AudioGenerationProfile.model_validate(profile) if profile else None

    @property
    def speaker_profiles(self) -> list[SpeakerProfile]:
        return [
            SpeakerProfile.model_validate(speaker)
            for speaker in self.request_payload.get("speakers", [])
        ]
