"""Shared, validated profile contracts for both the journey and profile API."""

import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.billing.learning_access import utc

Mode = Literal["reading", "listening", "writing", "speaking"]


class Band(BaseModel):
    band: str
    source: str
    recorded_at: dt.datetime
    path: str


class Skill(BaseModel):
    code: str
    label: str
    mastery: float
    observations: int
    guided: int
    baseline: float | None
    previous: float | None
    current: float | None
    at: dt.datetime


class Modality(BaseModel):
    modality: Mode
    current: Band | None
    previous: Band | None
    baseline: Band | None
    confidence: str
    readiness: str
    gap: int | None
    volume: int
    target: str
    skills: list[Skill]


class Priority(BaseModel):
    id: uuid.UUID
    modality: Mode
    area: str
    name: str
    reason: str
    drill: str
    completed_at: dt.datetime | None
    outcome: dict | None


class Summary(BaseModel):
    version: str
    target: str
    assessed: int
    ready: int
    nclc_target: str | None
    modalities: list[Modality]
    priorities: list[Priority]


class DifficultyView(BaseModel):
    id: uuid.UUID
    modality: Mode
    state: str
    name: str
    errors: int
    successes: int
    assisted: int
    quote: str
    correction: str
    first: dt.datetime
    last: dt.datetime
    next_review_at: dt.datetime


class Evidence(BaseModel):
    id: uuid.UUID
    modality: Mode
    code: str
    kind: str
    section: str
    source_id: uuid.UUID
    observed_at: dt.datetime
    data: dict


def present(d):
    return Priority(
        id=d.id, modality=d.modality, completed_at=utc(d.completed_at), outcome=d.outcome, **d.data
    )


class Declared(BaseModel):
    model_config = ConfigDict(extra="forbid")
    modality: Mode
    nclc: int = Field(ge=1, le=12, strict=True)
    date: dt.date
