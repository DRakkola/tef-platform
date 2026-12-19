"""Pydantic schemas for TEF Exercise Import Studio (Phase 1).

Defines the authoritative import file contracts (JSON and normalized CSV representation),
deterministic validation models, and administrative response schemas.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.learning.enums import SkillDomain

VALID_CEFR_LEVELS = {"A1", "A2", "B1", "B2", "C1", "C2"}
SUPPORTED_SCHEMA_VERSION = "tef.exercise.import.v1"
SUPPORTED_RESPONSE_TYPE = "single_choice"


class ValidationErrorDetail(BaseModel):
    """Structured, actionable field-level validation error."""

    field: str
    message: str
    code: str


class ExerciseImportOptionSchema(BaseModel):
    """Option candidate within an exercise import payload."""

    id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Unique option identifier within the question",
    )
    content: str = Field(
        ..., min_length=1, description="Option text (supports full French Unicode)"
    )
    is_correct: bool = Field(..., description="True if this is the correct answer")
    distractor_rationale: str | None = Field(
        None,
        description="Pedagogical explanation shown to learners who select this distractor",
    )

    @field_validator("id", "content", mode="before")
    @classmethod
    def strip_whitespace(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.strip()
        return v


class ExerciseImportTaxonomySchema(BaseModel):
    """Taxonomy tagging payload (preserved for Phase 2 classification)."""

    primary_skill: str | None = Field(None, max_length=100)
    subskill: str | None = Field(None, max_length=100)
    secondary_skills: list[dict[str, Any]] | None = Field(default=None)


class ExerciseImportItemSchema(BaseModel):
    """Canonical representation of an exercise item in the import contract."""

    external_id: str | None = Field(None, max_length=100)
    title: str = Field(..., min_length=1, max_length=255)
    instructions: str | None = None
    domain: str = Field(
        default="",
        description="SkillDomain: reading, listening, writing, speaking, vocabulary, grammar, conjugation",
    )
    category: str = Field(default="", description="SkillCategory alias for domain")
    level: str = Field(..., description="CEFR level: A1, A2, B1, B2, C1, C2")
    difficulty: int = Field(default=3, ge=1, le=5)
    response_type: str = Field(default=SUPPORTED_RESPONSE_TYPE)
    passage_text: str | None = None
    media_url: str | None = Field(None, max_length=500)
    prompt: str = Field(..., min_length=1)
    explanation: str | None = None
    points: int = Field(default=1, ge=1, le=100)
    options: list[ExerciseImportOptionSchema] = Field(..., min_length=2)
    taxonomy: ExerciseImportTaxonomySchema | None = None

    @field_validator("title", "prompt", mode="before")
    @classmethod
    def validate_non_empty_strings(cls, v: Any) -> Any:
        if isinstance(v, str):
            stripped = v.strip()
            if not stripped:
                raise ValueError("Ce champ ne peut pas être vide.")
            return v
        return v

    @model_validator(mode="before")
    @classmethod
    def harmonize_domain_category(cls, data: Any) -> Any:
        if isinstance(data, dict):
            domain_val = data.get("domain") or data.get("category")
            if not domain_val or not isinstance(domain_val, str) or not domain_val.strip():
                raise ValueError("Le domaine (ou catégorie) est obligatoire.")
            clean_dom = domain_val.strip().lower()
            valid_domains = {d.value for d in SkillDomain}
            if clean_dom not in valid_domains:
                raise ValueError(
                    f"Domaine ou catégorie invalide '{domain_val}'. Valeurs acceptées : {', '.join(sorted(valid_domains))}."
                )
            data["domain"] = clean_dom
            data["category"] = clean_dom
        return data

    @field_validator("level", mode="before")
    @classmethod
    def validate_level(cls, v: Any) -> str:
        if not v or not isinstance(v, str):
            raise ValueError("Le niveau CEFR est obligatoire.")
        lvl = v.strip().upper()
        if lvl not in VALID_CEFR_LEVELS:
            raise ValueError(
                f"Niveau CEFR invalide '{v}'. Niveaux acceptés : {', '.join(sorted(VALID_CEFR_LEVELS))}."
            )
        return lvl

    @field_validator("response_type", mode="before")
    @classmethod
    def validate_response_type(cls, v: Any) -> str:
        r_type = (
            (v or SUPPORTED_RESPONSE_TYPE).strip().lower()
            if isinstance(v, str)
            else SUPPORTED_RESPONSE_TYPE
        )
        if r_type != SUPPORTED_RESPONSE_TYPE:
            raise ValueError(
                f"Le type de réponse '{v}' n'est pas supporté dans cette phase. "
                f"Seul '{SUPPORTED_RESPONSE_TYPE}' est actuellement supporté."
            )
        return r_type

    @model_validator(mode="after")
    def validate_single_choice_options(self) -> ExerciseImportItemSchema:
        """Enforces single_choice constraints: unique IDs, non-empty, exactly one correct option."""
        if self.response_type == SUPPORTED_RESPONSE_TYPE:
            if len(self.options) < 2:
                raise ValueError("Le format à choix unique nécessite au moins 2 options.")

            seen_ids: set[str] = set()
            for opt in self.options:
                opt_id_lower = opt.id.strip().lower()
                if opt_id_lower in seen_ids:
                    raise ValueError(f"Identifiant d'option dupliqué : '{opt.id}'.")
                seen_ids.add(opt_id_lower)

            correct_count = sum(1 for opt in self.options if opt.is_correct)
            if correct_count == 0:
                raise ValueError(
                    "L'exercice ne contient aucune bonne réponse configurée (exactement 1 requise)."
                )
            if correct_count > 1:
                raise ValueError(
                    f"L'exercice contient {correct_count} bonnes réponses configurées (exactement 1 requise pour single_choice)."
                )

        return self


class ExerciseImportFilePayload(BaseModel):
    """Top-level schema for the versioned JSON exercise import file."""

    schema_version: str = Field(..., description="Must be 'tef.exercise.import.v1'")
    metadata: dict[str, Any] = Field(default_factory=dict)
    exercises: list[ExerciseImportItemSchema] = Field(..., min_length=1)

    @field_validator("schema_version")
    @classmethod
    def validate_schema_version(cls, v: str) -> str:
        if v.strip() != SUPPORTED_SCHEMA_VERSION:
            raise ValueError(
                f"Version de schéma non supportée '{v}'. Version attendue : '{SUPPORTED_SCHEMA_VERSION}'."
            )
        return v.strip()


class ExerciseImportPasteJsonRequest(BaseModel):
    """Payload for staging exercises by directly pasting JSON text."""

    json_content: str = Field(
        ..., min_length=2, description="Raw JSON content containing exercise import payload"
    )
    filename: str | None = Field(
        default="pasted_exercises.json", description="Optional label for the staged import job"
    )


# --- Phase 2: Taxonomy Resolution & Review Schemas ---


class SecondarySkillTagInput(BaseModel):
    """Secondary skill tagging input."""

    skill_id: uuid.UUID | None = None
    code: str | None = None
    weight: float = Field(default=0.5, gt=0.0, le=1.0)


class TaxonomyReviewRequest(BaseModel):
    """Administrator review action for an exercise row's taxonomy."""

    action: str = Field(..., description="'accept', 'reject', or 'override'")
    primary_skill_id: uuid.UUID | None = None
    subskill_id: uuid.UUID | None = None
    secondary_skills: list[SecondarySkillTagInput] = Field(default_factory=list)
    notes: str | None = None

    @field_validator("action")
    @classmethod
    def validate_action(cls, v: str) -> str:
        act = v.strip().lower()
        if act not in ("accept", "reject", "override"):
            raise ValueError("L'action de revue doit être 'accept', 'reject' ou 'override'.")
        return act


class TaxonomyResolutionTriggerRequest(BaseModel):
    """Request payload to trigger batch taxonomy resolution on a job."""

    force_reclassify: bool = False
    include_ai: bool = True
    max_ai_batch_size: int = Field(default=10, ge=1, le=50)


class AITaxonomyClassifierOutput(BaseModel):
    """Strict schema for AI provider structured output."""

    suggested_primary_code: str | None = None
    suggested_subskill_code: str | None = None
    suggested_secondary_skills: list[dict[str, Any]] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)
    rationale: str = Field(..., min_length=1)
    alternatives: list[str] = Field(default_factory=list)
    unclassifiable: bool = False


# --- Response Schemas ---


class ExerciseImportRowResponse(BaseModel):
    """Administrative representation of a staged exercise row."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_id: uuid.UUID
    job_filename: str | None = None
    row_number: int
    external_id: str | None = None
    validation_status: str
    validation_errors: list[ValidationErrorDetail] = Field(default_factory=list)
    taxonomy_status: str
    resolved_skill_id: uuid.UUID | None = None
    resolved_subskill_id: uuid.UUID | None = None
    ai_confidence: float | None = None
    ai_rationale: str | None = None
    taxonomy_suggestions: dict[str, Any] | None = None
    approved_taxonomy: dict[str, Any] | None = None
    taxonomy_issues: list[dict[str, Any]] = Field(default_factory=list)
    is_human_reviewed: bool = False
    content_hash: str | None = None
    duplicate_status: str = "not_checked"
    duplicate_resolution: str | None = None
    duplicate_matches: list[dict[str, Any]] = Field(default_factory=list)
    commit_status: str = "uncommitted"
    commit_error: dict[str, Any] | None = None
    created_exercise_id: uuid.UUID | None = None
    raw_payload: dict[str, Any]
    normalized_payload: dict[str, Any] | None = None
    created_at: datetime.datetime
    updated_at: datetime.datetime


class ExerciseImportRowListResponse(BaseModel):
    """Paginated list of staged exercise rows."""

    items: list[ExerciseImportRowResponse]
    total: int
    page: int
    page_size: int


class ExerciseImportJobResponse(BaseModel):
    """Administrative summary of an import staging job."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_name: str
    file_format: str
    status: str
    schema_version: str
    total_rows: int
    valid_rows: int
    invalid_rows: int
    committed_rows: int
    duplicate_summary: dict[str, Any] | None = None
    error_summary: dict[str, Any] | None = None
    import_metadata: dict[str, Any] | None = None
    created_by_user_id: uuid.UUID | None = None
    created_at: datetime.datetime
    updated_at: datetime.datetime


class ExerciseImportJobListResponse(BaseModel):
    """Paginated list of exercise import jobs."""

    items: list[ExerciseImportJobResponse]
    total: int
    page: int
    page_size: int


# --- Phase 3 Duplicate & Commit Schemas ---


class DuplicateResolutionRequest(BaseModel):
    """Action taken by administrator to resolve an identified duplicate or warning."""

    resolution: str = Field(..., description="'keep_as_new' or 'skip'")
    notes: str | None = None

    @field_validator("resolution")
    @classmethod
    def validate_action(cls, v: str) -> str:
        act = v.strip().lower()
        if act not in ("keep_as_new", "skip"):
            raise ValueError("L'action doit être 'keep_as_new' ou 'skip'.")
        return act


class JobDuplicatePreviewResponse(BaseModel):
    """Summary and row-level breakdown of duplicate detection findings."""

    job_id: uuid.UUID
    total_rows: int
    unique_rows: int
    exact_duplicates: int
    similar_warnings: int
    resolved_rows: int
    rows: list[ExerciseImportRowResponse]


class CommitEligibilityItem(BaseModel):
    """Eligibility status of an individual staged row for production commit."""

    row_id: uuid.UUID
    row_number: int
    is_eligible: bool
    blocking_reasons: list[str] = Field(default_factory=list)
    duplicate_status: str
    duplicate_resolution: str | None = None
    taxonomy_status: str
    is_human_reviewed: bool = False


class JobCommitEligibilityResponse(BaseModel):
    """Aggregate commit eligibility analysis for an import job."""

    job_id: uuid.UUID
    total_rows: int
    eligible_rows: int
    blocked_rows: int
    already_committed_rows: int
    items: list[CommitEligibilityItem]


class CommitJobRequest(BaseModel):
    """Request payload to trigger batch commit of staging rows into unpublished Exercise drafts."""

    row_ids: list[uuid.UUID] | None = Field(
        default=None, description="Optional subset of row IDs to commit"
    )
    batch_size: int = Field(default=50, ge=1, le=500, description="Processing batch size")


class CommitRowOutcome(BaseModel):
    """Individual commit outcome for a staging row."""

    row_id: uuid.UUID
    row_number: int
    status: str  # "committed", "skipped", "failed", "already_committed"
    exercise_id: uuid.UUID | None = None
    error: dict[str, Any] | None = None


class JobCommitResponse(BaseModel):
    """Summary response returned following a commit batch execution."""

    job_id: uuid.UUID
    job_status: str
    total_processed: int
    committed_count: int
    skipped_count: int
    failed_count: int
    already_committed_count: int
    outcomes: list[CommitRowOutcome] = Field(default_factory=list)


class CommitRowsBatchRequest(BaseModel):
    """Request payload to commit a selected list of staging rows across any lots."""

    row_ids: list[uuid.UUID] = Field(..., min_length=1, description="List of row IDs to commit")


class RowsCommitResponse(BaseModel):
    """Summary response returned following committing arbitrary rows across lots."""

    total_processed: int
    committed_count: int
    skipped_count: int
    failed_count: int
    already_committed_count: int
    outcomes: list[CommitRowOutcome] = Field(default_factory=list)


# --- Staging Deletion Schemas ---


class DeleteStagedRowResponse(BaseModel):
    """Response returned after deleting a single staged exercise row."""

    message: str
    row_id: uuid.UUID
    parent_job_deleted: bool
    remaining_rows_in_job: int


class DeleteStagedRowsBatchRequest(BaseModel):
    """Request payload to delete multiple staged rows in batch."""

    row_ids: list[uuid.UUID] = Field(..., min_length=1, description="List of row IDs to delete")


class DeleteStagedRowsBatchResponse(BaseModel):
    """Response returned after batch deleting staged rows."""

    message: str
    deleted_count: int
    deleted_row_ids: list[uuid.UUID]
    auto_deleted_jobs: list[uuid.UUID] = Field(default_factory=list)


class DeleteImportJobResponse(BaseModel):
    """Response returned after deleting an entire import lot and its staged rows."""

    message: str
    job_id: uuid.UUID
    deleted_rows_count: int
