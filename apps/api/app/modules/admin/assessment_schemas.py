"""Bounded contracts for reading/listening assessment administration."""

import datetime
import uuid
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.assessments.enums import (
    AssessmentType,
    AttemptStatus,
    NavigationPolicy,
    ScoringPolicy,
)


class AssessmentSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    assessment_type: AssessmentType = AssessmentType.READING
    duration_seconds: int = Field(default=3600, ge=60, le=86400)
    navigation_policy: NavigationPolicy = NavigationPolicy.FREE
    scoring_policy: ScoringPolicy = ScoringPolicy.STANDARD_POINTS
    max_attempts: int | None = Field(default=None, ge=1, le=100)
    pass_percentage: float | None = Field(default=None, ge=0, le=100)


class SectionSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=255)
    instructions: str | None = Field(default=None, max_length=5000)
    passage_text: str | None = Field(default=None, max_length=100000)
    duration_seconds: int | None = Field(default=None, ge=1, le=86400)


class QuestionSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_ids(self) -> Self:
        if len(set(self.question_ids)) != len(self.question_ids):
            raise ValueError("La sélection contient des questions répétées.")
        return self


class ReorderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[uuid.UUID] = Field(max_length=300)


from app.modules.assessments.template_config import TemplateConfig


class AssessmentRow(BaseModel):
    template_config: TemplateConfig | None = None
    id: uuid.UUID
    forked_from_id: uuid.UUID | None = None
    title: str
    description: str | None
    assessment_type: AssessmentType
    duration_seconds: int
    navigation_policy: NavigationPolicy
    scoring_policy: ScoringPolicy
    max_attempts: int | None
    pass_percentage: float | None
    status: str
    is_published: bool
    version: int
    section_count: int
    question_count: int
    attempt_count: int
    active_attempts: int
    completed_attempts: int
    average_percentage: float | None
    editable: bool
    updated_at: datetime.datetime


class AssessmentPage(BaseModel):
    items: list[AssessmentRow]
    total: int
    page: int
    page_size: int
    status_counts: dict[str, int]


class SectionRow(BaseModel):
    id: uuid.UUID
    title: str
    instructions: str | None
    passage_text: str | None
    duration_seconds: int | None
    order_index: int
    question_count: int


class SectionPage(BaseModel):
    items: list[SectionRow]
    total: int
    page: int
    page_size: int


class BankQuestionRow(BaseModel):
    id: uuid.UUID
    prompt: str
    level: str
    difficulty: int
    points: int
    modality: str | None
    stimulus_title: str | None
    order_index: int | None = None
    question_version_id: uuid.UUID | None = None


class BankQuestionPage(BaseModel):
    items: list[BankQuestionRow]
    total: int
    page: int
    page_size: int


class AttemptTrackingRow(BaseModel):
    id: uuid.UUID
    learner_email: str | None
    learner_name: str | None
    status: AttemptStatus
    started_at: datetime.datetime | None
    expires_at: datetime.datetime | None
    submitted_at: datetime.datetime | None
    answered_count: int
    question_count: int
    score_percentage: float | None
    estimated_level: str | None
    version: int


class AttemptTrackingPage(BaseModel):
    items: list[AttemptTrackingRow]
    total: int
    page: int
    page_size: int
    status_counts: dict[str, int]


class VersionRow(BaseModel):
    id: uuid.UUID
    assessment_id: uuid.UUID
    version: int
    title: str
    created_at: datetime.datetime
    section_count: int
    question_count: int


class VersionPage(BaseModel):
    items: list[VersionRow]
    total: int
    page: int
    page_size: int
