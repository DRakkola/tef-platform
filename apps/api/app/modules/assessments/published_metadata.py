"""Canonical G0 validation of published question/task metadata.

Authority: ``docs/tef-platform-specs/12_DATA_MODEL_AND_EVENTS.md`` (§2, §3, §7)
and ``docs/tef-platform-specs/05_SCORING_AND_FORMULAS.md`` (§2, §4, §6).

A published snapshot must carry self-contained, versioned metadata so that
historical results do not change when live content is edited. This module is a
pure validation surface; it does not mutate content or change existing
publication routes.
"""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.exceptions import AppException
from app.modules.assessments.enums import CEFRLevel, QuestionResponseType
from app.modules.assessments.tef_sections import TefSection

# Floating-point accumulation tolerance only; spec 12 §7 requires weights to sum to 1.
WEIGHT_TOLERANCE = 1e-6


class PublishedSkillWeight(BaseModel):
    """One skill mapping frozen in a published question snapshot."""

    model_config = ConfigDict(extra="ignore")

    skill_id: str | None = None
    weight: float = Field(gt=0.0, le=1.0)

    @field_validator("weight")
    @classmethod
    def reject_non_finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("skill weight must be finite")
        return value


class PublishedQuestionMetadata(BaseModel):
    """Metadata contract required for a frozen, evidence-eligible question version."""

    model_config = ConfigDict(extra="ignore")

    version: int = Field(ge=1)
    target_cefr: CEFRLevel
    difficulty: int = Field(ge=1, le=5)
    response_type: QuestionResponseType
    tef_section: TefSection | None = None
    skill_tags: list[PublishedSkillWeight] = Field(min_length=1)

    @model_validator(mode="after")
    def weights_sum_to_one(self) -> PublishedQuestionMetadata:
        total = sum(tag.weight for tag in self.skill_tags)
        if abs(total - 1.0) > WEIGHT_TOLERANCE:
            raise ValueError(f"skill weights must sum to 1 (got {total:.4f})")
        return self


def audit_published_question_metadata(payload: dict[str, Any] | None) -> list[str]:
    """Return human-readable validation issues without raising.

    Used by readiness/admin audits so legacy snapshots can be reported rather
    than silently treated as evidence-valid.
    """
    if not isinstance(payload, dict):
        return ["snapshot payload must be an object"]
    try:
        PublishedQuestionMetadata.model_validate(payload)
    except Exception as exc:  # noqa: BLE001 - Pydantic validation errors only
        return [str(exc)]
    return []


def validate_published_question_metadata(
    payload: dict[str, Any] | None,
) -> PublishedQuestionMetadata:
    """Fail closed when a published snapshot does not satisfy the G0 contract."""
    issues = audit_published_question_metadata(payload)
    if issues:
        raise AppException(
            message="Published question metadata is invalid",
            code="PUBLISHED_METADATA_INVALID",
            status_code=422,
            details={"issues": issues},
        )
    return PublishedQuestionMetadata.model_validate(payload)
