"""Structural validation for objective metadata. Schema 2 also binds the resolved release."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.core.exceptions import AppException
from app.modules.assessments.enums import CEFRLevel, QuestionResponseType
from app.modules.assessments.tef_sections import TefSection

WEIGHT_TOLERANCE = 1e-6
SNAPSHOT_SCHEMA = 2
MODALITIES = {"CE": "reading", "CO": "listening"}


class PublishedSkillWeight(BaseModel):
    skill_id: str = Field(min_length=1, pattern=r"\S")
    weight: float = Field(strict=True, gt=0, le=1, allow_inf_nan=False)
    context: dict[str, Any] | None = None


class PublishedQuestionMetadata(BaseModel):
    version: int = Field(strict=True, ge=1)
    target_cefr: CEFRLevel
    difficulty: int = Field(strict=True, ge=1, le=5)
    response_type: QuestionResponseType
    tef_section: TefSection
    skill_tags: Sequence[PublishedSkillWeight] = Field(min_length=1)

    @model_validator(mode="after")
    def check_mappings(self) -> PublishedQuestionMetadata:
        if len({t.skill_id for t in self.skill_tags}) != len(self.skill_tags):
            raise ValueError("skill_tags must contain distinct skill_id values")
        models = [(t.context or {}).get("weighting_model") for t in self.skill_tags]
        if any(model not in (None, "question_diagnostic_v1") for model in models):
            raise ValueError("skill_tags contain an unknown weighting model")
        if len(set(models)) != 1:
            raise ValueError("skill_tags cannot mix weighting models")
        total = math.fsum(tag.weight for tag in self.skill_tags)
        if abs(total - 1.0) > WEIGHT_TOLERANCE:
            raise ValueError(f"skill_tags weights must sum to 1 (got {total:.8g})")
        return self


class FrozenMapping(PublishedSkillWeight):
    skill_code: str = Field(min_length=1, pattern=r"\S")
    taxonomy_version_id: UUID
    role: Literal["primary", "secondary"]


class FrozenQuestionMetadata(PublishedQuestionMetadata):
    snapshot_schema_version: Literal[2]
    question_id: UUID
    section: Literal["CE", "CO"]
    modality: Literal["reading", "listening"]
    task_type_id: UUID | None
    task_code: str | None
    stimulus_id: UUID | None
    stimulus_version_id: UUID | None
    taxonomy_version_id: UUID
    skill_tags: list[FrozenMapping] = Field(min_length=1)

    @model_validator(mode="after")
    def check_identity(self) -> FrozenQuestionMetadata:
        if self.section != self.tef_section[:2] or self.modality != MODALITIES[self.section]:
            raise ValueError("tef_section must match section and modality")
        if bool(self.task_type_id) != bool(self.task_code):
            raise ValueError("task_type_id and task_code must be pinned together")
        if any(t.taxonomy_version_id != self.taxonomy_version_id for t in self.skill_tags):
            raise ValueError("skill_tags must share one taxonomy_version_id")
        if len({t.skill_code for t in self.skill_tags}) != len(self.skill_tags):
            raise ValueError("skill_tags must contain distinct skill codes")
        if bool(self.stimulus_id) != bool(self.stimulus_version_id):
            raise ValueError("stimulus_id and stimulus_version_id must be pinned together")
        if len({UUID(tag.skill_id) for tag in self.skill_tags}) != len(self.skill_tags):
            raise ValueError("skill_tags must contain distinct UUIDs")
        return self


def metadata_error(issues: list[str]) -> AppException:
    return AppException(
        "Published question metadata is invalid",
        "PUBLISHED_METADATA_INVALID",
        422,
        details={"issues": issues},
    )


def validate_published_question_metadata(
    payload: dict[str, Any] | None,
) -> PublishedQuestionMetadata:
    if not isinstance(payload, dict):
        raise metadata_error(["snapshot payload must be an object"])
    model = (
        FrozenQuestionMetadata
        if "snapshot_schema_version" in payload
        else PublishedQuestionMetadata
    )
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        issues = [
            f"{'.'.join(map(str, err['loc'])) or 'metadata'}: {err['msg']}"
            for err in exc.errors(include_input=False, include_url=False, include_context=False)
        ]
        raise metadata_error(issues) from exc


def audit_published_question_metadata(payload: dict[str, Any] | None) -> list[str]:
    try:
        validate_published_question_metadata(payload)
    except AppException as exc:
        return exc.details["issues"] if isinstance(exc.details, dict) else [exc.message]
    return []
