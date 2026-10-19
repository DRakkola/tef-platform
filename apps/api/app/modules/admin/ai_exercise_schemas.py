"""Pydantic schemas for AI-assisted Exercise Drill generation (Phase 4)."""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.admin.schemas import AdminExerciseSkillTagCreate
from app.modules.learning.enums import SkillCategory

ALLOWED_CEFR_LEVELS = {"A1", "A2", "B1", "B2", "C1", "C2"}
SUPPORTED_EXERCISE_RESPONSE_TYPES = {"single_choice"}


class AIExerciseGenerationRequest(BaseModel):
    """Admin request to generate an atomic formative drill targeting a canonical skill."""

    skill_id: uuid.UUID = Field(
        ...,
        description="Canonical primary skill identifier from the taxonomy.",
    )
    subskill_id: uuid.UUID | None = Field(
        default=None,
        description="Optional canonical subskill identifier belonging to the skill.",
    )
    cefr_level: str = Field(
        default="B1",
        description="Target CEFR level (A1, A2, B1, B2, C1, C2).",
    )
    response_type: str = Field(
        default="single_choice",
        description="Supported exercise response type (single_choice).",
    )
    difficulty: int | None = Field(
        default=None,
        ge=1,
        le=5,
        description="Optional target difficulty rating between 1 and 5.",
    )
    task_type_id: uuid.UUID | None = Field(
        default=None,
        description="Optional valid task-type identifier.",
    )
    passage_text: str | None = Field(
        default=None,
        max_length=2000,
        description="Optional stimulus text for reading comprehension drills.",
    )
    instructions: str | None = Field(
        default=None,
        max_length=500,
        description="Optional guidance or thematic constraint for the exercise generator.",
    )
    model: str = Field(
        default="models/gemini-3.8-flash",
        description="Target LLM model for generation.",
    )
    temperature: float = Field(
        default=0.4,
        ge=0.0,
        le=1.0,
        description="Sampling temperature for creativity vs predictability.",
    )
    force_simulation: bool = Field(
        default=False,
        description="If True, forces deterministic template simulation without calling live provider.",
    )
    save_as_draft: bool = Field(
        default=False,
        description="If True, automatically creates an unpublished draft Exercise record in PostgreSQL.",
    )

    @field_validator("cefr_level")
    @classmethod
    def validate_cefr_level(cls, v: str) -> str:
        upper = v.strip().upper()
        if upper not in ALLOWED_CEFR_LEVELS:
            raise ValueError(
                f"Invalid CEFR level '{v}'. Allowed levels: {', '.join(sorted(ALLOWED_CEFR_LEVELS))}"
            )
        return upper

    @field_validator("response_type")
    @classmethod
    def validate_response_type(cls, v: str) -> str:
        lower = v.strip().lower()
        if lower not in SUPPORTED_EXERCISE_RESPONSE_TYPES:
            raise ValueError(
                f"Unsupported response_type '{v}'. Currently supported: {', '.join(sorted(SUPPORTED_EXERCISE_RESPONSE_TYPES))}"
            )
        return lower


class GeneratedExerciseOption(BaseModel):
    """An answer option in an AI-generated candidate drill."""

    text: str = Field(..., min_length=1, description="Option content text")
    is_correct: bool = Field(default=False, description="Whether this option is the correct answer")
    rationale: str | None = Field(
        default=None,
        description="Specific pedagogical rationale explaining why this option is correct or incorrect",
    )


class GeneratedExerciseCandidate(BaseModel):
    """Structured candidate exercise drill ready for admin inspection and editing."""

    title: str = Field(..., min_length=2, max_length=255)
    prompt: str = Field(..., min_length=5, max_length=1000)
    category: SkillCategory = Field(default=SkillCategory.READING)
    level: str = Field(default="B1")
    difficulty: int = Field(default=3, ge=1, le=5)
    response_type: str = Field(default="single_choice")
    passage_text: str | None = Field(default=None, max_length=3000)
    media_url: str | None = Field(default=None, max_length=512)
    instructions: str | None = Field(default=None, max_length=500)
    explanation: str | None = Field(default=None, max_length=2000)
    points: int = Field(default=5, ge=1, le=100)
    options_payload: list[GeneratedExerciseOption] = Field(default_factory=list)
    skill_tags: list[AdminExerciseSkillTagCreate] = Field(default_factory=list)


class AIExerciseGenerationMetadata(BaseModel):
    """Provenance and audit metadata for the generation event."""

    model: str
    prompt_template_version: str = "v1.0-exercise"
    latency_ms: int = 0
    is_simulation: bool = False
    generated_at: datetime.datetime = Field(
        default_factory=lambda: datetime.datetime.now(datetime.UTC)
    )
    validation_warnings: list[str] = Field(default_factory=list)


class AIExerciseGenerationResponse(BaseModel):
    """Response containing the candidate drill, generation metadata, and optional draft id."""

    model_config = ConfigDict(from_attributes=True)

    candidate: GeneratedExerciseCandidate
    metadata: AIExerciseGenerationMetadata
    persisted_exercise_id: uuid.UUID | None = None
    status: str = "draft"
    is_published: bool = False


CEFR_ORDER: dict[str, int] = {
    "A1": 1,
    "A2": 2,
    "B1": 3,
    "B2": 4,
    "C1": 5,
    "C2": 6,
}


class AIBatchQuestionGenerationRequest(BaseModel):
    """Admin request to generate a structured batch of questions for a skill using Gemini."""

    skill_id: uuid.UUID = Field(
        ...,
        description="Canonical primary skill identifier from the taxonomy.",
    )
    number_of_questions: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Number of questions to generate (1 to 20).",
    )
    cefr_min_level: str = Field(
        default="B1",
        description="Starting CEFR level for progressive difficulty.",
    )
    cefr_max_level: str = Field(
        default="B2",
        description="Ending CEFR level for progressive difficulty.",
    )
    generate_for_subskills: bool = Field(
        default=False,
        description="If True, query and inject canonical subskills so Gemini balances questions across them.",
    )
    subskill_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Optional list of specific canonical subskill identifiers to target.",
    )
    instructions: str | None = Field(
        default=None,
        max_length=1000,
        description="Optional thematic or pedagogical constraints from the instructor.",
    )
    model: str = Field(
        default="models/gemini-3.8-flash",
        description="Target Gemini model.",
    )
    temperature: float = Field(
        default=0.4,
        ge=0.0,
        le=1.0,
        description="Sampling temperature.",
    )
    force_simulation: bool = Field(
        default=False,
        description="If True, simulates generation without calling live Gemini API.",
    )
    auto_stage: bool = Field(
        default=False,
        description="If True, automatically creates an import staging job in Mass Exercise Import Studio.",
    )

    @field_validator("cefr_min_level", "cefr_max_level")
    @classmethod
    def validate_cefr_levels(cls, v: str) -> str:
        upper = v.strip().upper()
        if upper not in ALLOWED_CEFR_LEVELS:
            raise ValueError(
                f"Invalid CEFR level '{v}'. Allowed levels: {', '.join(sorted(ALLOWED_CEFR_LEVELS))}"
            )
        return upper

    @model_validator(mode="after")
    def validate_cefr_range(self) -> AIBatchQuestionGenerationRequest:
        min_rank = CEFR_ORDER.get(self.cefr_min_level, 0)
        max_rank = CEFR_ORDER.get(self.cefr_max_level, 0)
        if min_rank > max_rank:
            raise ValueError(
                f"cefr_min_level '{self.cefr_min_level}' cannot be higher than cefr_max_level '{self.cefr_max_level}'."
            )
        return self


class AIBatchQuestionGenerationResponse(BaseModel):
    """Response containing generated questions batch in tef.exercise.import.v1 format."""

    model_config = ConfigDict(from_attributes=True)

    prompt_preview: str
    import_payload: dict[str, Any]
    staged_job_id: uuid.UUID | None = None
    total_generated: int
    metadata: AIExerciseGenerationMetadata

