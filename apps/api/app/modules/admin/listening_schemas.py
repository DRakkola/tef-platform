"""Validated admin listening authoring and generation contracts."""

import datetime
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TranscriptWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    transcript: str = Field(min_length=1, max_length=12_000)


class AudioGenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    voice: Literal["Kore", "Puck", "Charon", "Aoede"] = "Kore"
    style: str = Field(
        default="Débit naturel, articulation claire, ton informatif.", max_length=500
    )


class TranscriptResponse(BaseModel):
    stimulus_id: uuid.UUID
    version: int
    transcript: str
    supported: bool
    generation_available: bool
    model: str
    latest_job_id: uuid.UUID | None = None
    attached_job_id: uuid.UUID | None = None
    linked_question_count: int = Field(default=0, ge=0)


class AudioJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    stimulus_id: uuid.UUID
    stimulus_version: int
    status: Literal["queued", "running", "succeeded", "failed"]
    media_asset_id: uuid.UUID | None
    error_message: str | None
    created_at: datetime.datetime
