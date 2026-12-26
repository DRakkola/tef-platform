"""Pydantic schemas for Admin Content Management, Media Assets, Versioning, and Audit Logging."""

import datetime
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.admin.enums import ContentStatus, MediaType, ReviewStatus
from app.modules.assessments.bank_schemas import QuestionBankFields, StimulusBankFields
from app.modules.assessments.cefr_calibration import AssessmentCalibration
from app.modules.assessments.enums import (
    AssessmentType,
    NavigationPolicy,
    QuestionType,
    ScoringPolicy,
)
from app.modules.assessments.schemas import AdaptiveDiagnosticConfig
from app.modules.assessments.tef_sections import TefSection
from app.modules.learning.enums import SkillCategory
from app.modules.users.models import UserRole
from app.modules.writing.enums import WritingTaskType


# --- Audit Schemas ---
class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    payload: dict[str, Any]
    ip_address: str | None
    user_agent: str | None
    created_at: datetime.datetime


class AuditLogListResponse(BaseModel):
    items: list[AuditEventResponse]
    total: int
    page: int
    page_size: int


# --- Media Asset Schemas ---
class MediaAssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    filename: str
    content_type: str
    file_size: int
    storage_object_key: str
    bucket: str = "tef-private"
    checksum: str | None = None
    duration_seconds: float | None = None
    media_type: MediaType
    is_public: bool
    uploaded_by_user_id: uuid.UUID | None
    created_at: datetime.datetime
    updated_at: datetime.datetime


class MediaAssetListResponse(BaseModel):
    items: list[MediaAssetResponse]
    total: int
    page: int
    page_size: int


class MediaPresignedUrlResponse(BaseModel):
    asset_id: uuid.UUID
    download_url: str
    expires_in_seconds: int


# --- SubSkill & Skill Schemas ---
class AdminSkillChildResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    code: str
    name: str
    parent_id: uuid.UUID | None = None
    category: str | None = None
    description: str | None = None
    is_active: bool = True
    created_at: datetime.datetime
    updated_at: datetime.datetime


class SkillUsageCounts(BaseModel):
    questions: int = 0
    exercises: int = 0
    assessments: int = 0
    student_mastery: int = 0
    skill_assessments: int = 0
    skill_evidence: int = 0
    writing_evaluations: int = 0
    speaking_evaluations: int = 0
    total_dependencies: int = 0


class AdminSkillCreate(BaseModel):
    code: str
    name: str
    category: str | None = None
    description: str | None = None
    parent_id: uuid.UUID | None = None
    is_active: bool = True


class AdminSkillUpdate(BaseModel):
    code: str | None = None
    name: str | None = None
    category: str | None = None
    description: str | None = None
    is_active: bool | None = None


class AdminSkillResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    category: str | None = None
    description: str | None = None
    parent_id: uuid.UUID | None = None
    is_active: bool = True
    created_at: datetime.datetime
    updated_at: datetime.datetime
    subskills: list[AdminSkillChildResponse] = Field(default_factory=list)
    usage_counts: SkillUsageCounts = Field(default_factory=SkillUsageCounts)


class AdminSkillMetricsSummary(BaseModel):
    total_skills: int
    total_subskills: int
    domains_count: int
    domain_breakdown: dict[str, int] = Field(default_factory=dict)
    taxonomy_warnings_count: int = 0
    issues: list[dict[str, Any]] = Field(default_factory=list)


# --- Question & Option Admin Schemas ---
class AdminOptionImageEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    media_asset_id: uuid.UUID | None = None
    alternative_text: str = Field(max_length=1000)

    @field_validator("alternative_text")
    @classmethod
    def validate_alternative_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("An image option requires alternative text")
        return value.strip()


class AdminOptionCreate(BaseModel):
    id: uuid.UUID | None = None
    content: str
    order_index: int = 0
    is_correct: bool = False
    explanation: str | None = None
    misconception_type: str | None = None
    distractor_rationale: str | None = None
    image: AdminOptionImageEdit | None = None


class AdminOptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_id: uuid.UUID
    content: str
    order_index: int
    is_correct: bool
    explanation: str | None = None
    misconception_type: str | None = None
    distractor_rationale: str | None = None


class AdminStimulusCreate(StimulusBankFields):
    title: str
    modality: str
    content_text: str | None = None
    text_format: str = "plain_text"
    media_url: str | None = None
    media_type: str | None = None
    source_citation: str | None = None
    difficulty_rating: int | None = None
    cefr_level: str | None = None
    status: str = "draft"
    word_count: int | None = None


class AdminStimulusUpdate(StimulusBankFields):
    title: str | None = None
    modality: str | None = None
    content_text: str | None = None
    text_format: str | None = None
    media_url: str | None = None
    media_type: str | None = None
    source_citation: str | None = None
    difficulty_rating: int | None = None
    cefr_level: str | None = None
    status: str | None = None
    word_count: int | None = None


class AdminStimulusResponse(StimulusBankFields):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    modality: str
    content_text: str | None = None
    content: str | None = None
    text_format: str = "plain_text"
    word_count: int | None = None
    media_url: str | None = None
    media_type: str | None = None
    audio_media_asset_id: uuid.UUID | None = None
    linked_question_count: int | None = Field(default=None, ge=0)
    source_citation: str | None = None
    difficulty_rating: int | None = None
    cefr_level: str | None = None
    status: str = "draft"
    version: int = 1
    content_hash: str | None = None
    created_by_user_id: uuid.UUID | None = None
    updated_by_user_id: uuid.UUID | None = None
    created_at: datetime.datetime
    updated_at: datetime.datetime

    @model_validator(mode="before")
    @classmethod
    def populate_content_aliases(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            c_text = getattr(data, "content_text", None)
            d = dict(data.__dict__) if hasattr(data, "__dict__") else {}
            if "content_text" not in d or d["content_text"] is None:
                d["content_text"] = c_text
            d["content"] = c_text or d.get("content")
            return d
        elif isinstance(data, dict):
            c = data.get("content_text") or data.get("content")
            data["content_text"] = c
            data["content"] = c
            return data
        return data


class AdminStimulusListResponse(BaseModel):
    items: list[AdminStimulusResponse]
    total: int
    page: int
    page_size: int


class AdminQuestionValidationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_id: uuid.UUID
    validation_status: str
    blocking_error_count: int = 0
    warning_count: int = 0
    issues_payload: list[dict[str, Any]] = Field(default_factory=list)
    checked_at: datetime.datetime
    validated_by_system_version: str = "v2.0.0"


class QuestionValidationIssueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    severity: str
    field: str | None = None
    message: str
    rule: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class QuestionValidationResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    valid: bool
    status: str
    errors: list[QuestionValidationIssueResponse] = Field(default_factory=list)
    warnings: list[QuestionValidationIssueResponse] = Field(default_factory=list)
    informational: list[QuestionValidationIssueResponse] = Field(default_factory=list)
    validator_version: str = "v2.0.0"
    validated_at: datetime.datetime
    question_id: uuid.UUID | None = None


class AdminQuestionProvenanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_id: uuid.UUID
    author_type: str = "human"
    source_type: str = "original"
    source_reference: str | None = None
    generator_model: str | None = None
    generator_prompt_version: str | None = None
    generator_parameters: dict[str, Any] | None = None
    taxonomy_version_id: uuid.UUID | None = None
    created_by_user_id: uuid.UUID | None = None
    reviewed_by_user_id: uuid.UUID | None = None
    reviewed_at: datetime.datetime | None = None
    review_notes: str | None = None
    created_at: datetime.datetime


class AdminQuestionSkillTagCreate(BaseModel):
    skill_id: uuid.UUID
    role: str = "primary"  # SkillTagRole.PRIMARY
    weight: float = Field(default=1.0, strict=True, allow_inf_nan=False)
    context: dict | None = None


class AdminExerciseSkillTagCreate(BaseModel):
    skill_id: uuid.UUID
    subskill_id: uuid.UUID | None = None
    role: str = "primary"  # SkillTagRole.PRIMARY
    weight: float = 1.0
    context: dict | None = None


class AdminQuestionCreate(QuestionBankFields):
    tef_section: TefSection | None = None
    section_id: uuid.UUID | None = None
    stimulus_id: uuid.UUID | None = None
    question_type: QuestionType = QuestionType.SINGLE_CHOICE
    response_type: str = "single_choice"
    prompt: str
    instructions: str | None = None
    stimulus_text: str | None = None
    stimulus_title: str | None = None
    audio_url: str | None = None
    media_url: str | None = None
    order_index: int = 0
    difficulty: int = Field(default=3, strict=True, ge=1, le=5)
    difficulty_rating: int | None = None
    level: str = "B1"
    target_cefr: str | None = None
    cognitive_complexity: str | None = None
    explanation: str | None = None
    points: int = 1
    penalty_points: int = 0
    scoring_payload: dict[str, Any] | None = None
    is_live_delivered: bool = False
    item_hash: str | None = None
    task_type_id: uuid.UUID | None = None
    options: list[AdminOptionCreate] = Field(default_factory=list)
    skill_tags: list[AdminQuestionSkillTagCreate] = Field(default_factory=list)


class AdminStandaloneQuestionCreate(QuestionBankFields):
    tef_section: TefSection | None = None
    section_id: uuid.UUID | None = None
    stimulus_id: uuid.UUID | None = None
    question_type: QuestionType = QuestionType.SINGLE_CHOICE
    response_type: str = "single_choice"
    prompt: str
    instructions: str | None = None
    stimulus_text: str | None = None
    stimulus_title: str | None = None
    audio_url: str | None = None
    media_url: str | None = None
    order_index: int = 0
    difficulty: int = Field(default=3, strict=True, ge=1, le=5)
    difficulty_rating: int | None = None
    level: str = "B1"
    target_cefr: str | None = None
    cognitive_complexity: str | None = None
    explanation: str | None = None
    points: int = 1
    penalty_points: int = 0
    scoring_payload: dict[str, Any] | None = None
    is_live_delivered: bool = False
    item_hash: str | None = None
    task_type_id: uuid.UUID | None = None
    options: list[AdminOptionCreate] = Field(default_factory=list)
    skill_tags: list[AdminQuestionSkillTagCreate] = Field(default_factory=list)


class AdminStandaloneQuestionUpdate(QuestionBankFields):
    tef_section: TefSection | None = None
    expected_version: int | None = None
    expected_updated_at: datetime.datetime | None = None
    section_id: uuid.UUID | None = None
    stimulus_id: uuid.UUID | None = None
    stimulus_text: str | None = None
    stimulus_title: str | None = None
    prompt: str | None = None
    instructions: str | None = None
    question_type: QuestionType | None = None
    response_type: str | None = None
    difficulty: int | None = Field(default=None, strict=True, ge=1, le=5)
    difficulty_rating: int | None = None
    level: str | None = None
    target_cefr: str | None = None
    cognitive_complexity: str | None = None
    explanation: str | None = None
    points: int | None = None
    penalty_points: int | None = None
    scoring_payload: dict[str, Any] | None = None
    media_url: str | None = None
    order_index: int | None = None
    status: ContentStatus | None = None
    is_live_delivered: bool | None = None
    item_hash: str | None = None
    task_type_id: uuid.UUID | None = None
    options: list[AdminOptionCreate] | None = None
    skill_tags: list[AdminQuestionSkillTagCreate] | None = None


class QuestionSubmitReviewRequest(BaseModel):
    comments: str | None = None


class QuestionReviewDecisionRequest(BaseModel):
    notes: str | None = None


class QuestionRevertDraftRequest(BaseModel):
    reason: str | None = None


class QuestionPublishRequest(BaseModel):
    changelog: str | None = None


class QuestionCreateDraftVersionRequest(BaseModel):
    changelog: str | None = None


class QuestionForkRequest(BaseModel):
    prompt_prefix: str | None = None
    changelog: str | None = None


class AdminTaskTypeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    modality: str
    code: str
    name: str
    description: str | None = None
    is_active: bool = True


class AdminQuestionSkillTagResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    skill_id: uuid.UUID
    role: str = "primary"
    weight: float = 1.0
    context: dict | None = None
    skill_code: str | None = None
    skill_name: str | None = None

    taxonomy_version_id: uuid.UUID | None = None
    dimension: str | None = None

    @model_validator(mode="before")
    @classmethod
    def populate_skill_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            d = dict(data.__dict__) if hasattr(data, "__dict__") else {}
            skill_obj = getattr(data, "skill", None)
            d["taxonomy_version_id"] = skill_obj.taxonomy_version_id if skill_obj else None
            d["dimension"] = (
                (
                    skill_obj.dimension.value
                    if hasattr(skill_obj.dimension, "value")
                    else skill_obj.dimension
                )
                if skill_obj
                else None
            )
            d["skill_code"] = getattr(data, "skill_code", None) or (
                getattr(skill_obj, "code", None) if skill_obj else None
            )
            d["skill_name"] = getattr(data, "skill_name", None) or (
                getattr(skill_obj, "name", None) if skill_obj else None
            )
            return d
        return data


class AdminQuestionResponse(QuestionBankFields):
    tef_section: TefSection | None = None
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    section_id: uuid.UUID | None = None
    stimulus_id: uuid.UUID | None = None
    stimulus: AdminStimulusResponse | None = None
    question_type: QuestionType
    response_type: str = "single_choice"
    prompt: str
    instructions: str | None = None
    stimulus_text: str | None = None
    audio_url: str | None = None
    media_url: str | None = None
    order_index: int
    difficulty: int
    difficulty_rating: int | None = None
    level: str = "B1"
    target_cefr: str | None = None
    cognitive_complexity: str | None = None
    explanation: str | None = None
    points: int
    penalty_points: int
    scoring_payload: dict[str, Any] | None = None
    status: str = "published"
    version: int = 1
    is_live_delivered: bool = False
    can_edit: bool | None = None
    item_hash: str | None = None
    task_type_id: uuid.UUID | None = None
    task_type: AdminTaskTypeResponse | None = None
    validation_status: str | None = None
    created_by_user_id: uuid.UUID | None = None
    updated_by_user_id: uuid.UUID | None = None
    created_at: datetime.datetime
    updated_at: datetime.datetime
    options: list[AdminOptionResponse] = Field(default_factory=list)
    skill_tags: list[AdminQuestionSkillTagResponse] = Field(default_factory=list)
    validations: list[AdminQuestionValidationResponse] = Field(default_factory=list)
    provenance: AdminQuestionProvenanceResponse | None = None

    @model_validator(mode="before")
    @classmethod
    def handle_unloaded_relationships(cls, data: Any) -> Any:
        if not isinstance(data, dict) and hasattr(data, "__table__"):
            d = dict(data.__dict__)
            for rel in ("stimulus", "provenance", "task_type"):
                if rel not in d:
                    d[rel] = None
            for rel_list in ("options", "skill_tags", "validations"):
                if rel_list not in d:
                    d[rel_list] = []
            if not d.get("stimulus_text"):
                stim_obj = d.get("stimulus")
                if stim_obj:
                    d["stimulus_text"] = getattr(stim_obj, "content_text", None)
            if not d.get("validation_status"):
                val_list = d.get("validations")
                if val_list and len(val_list) > 0:
                    first_val = val_list[0]
                    d["validation_status"] = getattr(first_val, "validation_status", None) or (
                        first_val.get("validation_status") if isinstance(first_val, dict) else None
                    )
            return d
        elif isinstance(data, dict):
            d = dict(data)
            if not d.get("validation_status") and d.get("validations"):
                first_val = d["validations"][0]
                d["validation_status"] = getattr(first_val, "validation_status", None) or (
                    first_val.get("validation_status") if isinstance(first_val, dict) else None
                )
            return d
        return data


class AdminQuestionListResponse(BaseModel):
    items: list[AdminQuestionResponse]
    total: int
    page: int
    page_size: int


# --- Section Admin Schemas ---
class AdminSectionCreate(BaseModel):
    title: str
    instructions: str | None = None
    order_index: int = 0
    time_limit_seconds: int | None = None
    media_url: str | None = None
    passage_text: str | None = None


class AdminSectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assessment_id: uuid.UUID
    title: str
    instructions: str | None = None
    order_index: int
    duration_seconds: int | None = None
    time_limit_seconds: int | None = None
    media_url: str | None = None
    passage_text: str | None = None
    questions: list[AdminQuestionResponse] = Field(default_factory=list)


# --- Assessment Admin Schemas ---
class AdminAssessmentCreate(BaseModel):
    title: str
    description: str | None = None
    assessment_type: AssessmentType
    duration_seconds: int = 3600
    navigation_policy: NavigationPolicy = NavigationPolicy.FREE
    scoring_policy: ScoringPolicy = ScoringPolicy.STANDARD_POINTS
    max_attempts: int | None = None
    pass_percentage: float | None = 60.0
    status: ContentStatus = ContentStatus.DRAFT
    is_diagnostic: bool = False
    adaptive_config: AdaptiveDiagnosticConfig | None = None
    cefr_calibration: AssessmentCalibration | None = None


class AdminAssessmentUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    duration_seconds: int | None = None
    navigation_policy: NavigationPolicy | None = None
    scoring_policy: ScoringPolicy | None = None
    max_attempts: int | None = None
    pass_percentage: float | None = None
    status: ContentStatus | None = None
    is_diagnostic: bool | None = None
    adaptive_config: AdaptiveDiagnosticConfig | None = None
    cefr_calibration: AssessmentCalibration | None = None


class AdminAssessmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None = None
    assessment_type: AssessmentType
    duration_seconds: int
    navigation_policy: NavigationPolicy
    scoring_policy: ScoringPolicy
    max_attempts: int | None = None
    pass_percentage: float | None = None
    status: str
    version: int
    is_published: bool
    is_diagnostic: bool = False
    adaptive_config: dict[str, Any] | None = None
    cefr_calibration: AssessmentCalibration | None = None
    created_by_user_id: uuid.UUID | None = None
    updated_by_user_id: uuid.UUID | None = None
    created_at: datetime.datetime
    updated_at: datetime.datetime
    sections: list[AdminSectionResponse] = Field(default_factory=list)


class AdminAssessmentListResponse(BaseModel):
    items: list[AdminAssessmentResponse]
    total: int
    page: int
    page_size: int


# --- Version History Snapshots ---
class AssessmentVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assessment_id: uuid.UUID
    version: int
    title: str
    description: str | None = None
    assessment_type: str
    duration_seconds: int
    navigation_policy: str
    scoring_policy: str
    pass_percentage: float | None = None
    sections_snapshot: list[dict[str, Any]] = Field(default_factory=list)
    created_by_user_id: uuid.UUID | None = None
    created_at: datetime.datetime


class QuestionVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_id: uuid.UUID
    version: int
    prompt: str
    explanation: str | None = None
    question_type: str
    difficulty: int
    level: str
    points: int
    options_snapshot: list[dict[str, Any]] = Field(default_factory=list)
    snapshot_payload: dict[str, Any] | None = None
    changelog: str | None = None
    media_asset_id: uuid.UUID | None = None
    created_by_user_id: uuid.UUID | None = None
    created_at: datetime.datetime


class ExerciseVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    exercise_id: uuid.UUID
    version: int
    title: str
    instructions: str | None = None
    category: str
    level: str
    difficulty: int
    prompt: str
    response_type: str = "single_choice"
    passage_text: str | None = None
    media_url: str | None = None
    explanation: str | None = None
    points: int
    options_payload: list[dict[str, Any]] = Field(default_factory=list)
    created_by_user_id: uuid.UUID | None = None
    created_at: datetime.datetime


class WritingTaskVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    writing_task_id: uuid.UUID
    version: int
    title: str
    instructions: str | None = None
    prompt: str
    task_type: str
    level: str
    min_words: int
    max_words: int
    duration_minutes: int
    evaluation_criteria: list[dict[str, Any]] = Field(default_factory=list)
    created_by_user_id: uuid.UUID | None = None
    created_at: datetime.datetime


# --- Content Review Schemas ---
class ContentReviewCreate(BaseModel):
    comments: str | None = None


class ContentReviewDecision(BaseModel):
    status: ReviewStatus  # APPROVED or REJECTED
    comments: str | None = None


class ContentReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    version: int
    reviewer_id: uuid.UUID | None = None
    status: str
    comments: str | None = None
    created_at: datetime.datetime
    updated_at: datetime.datetime


class ContentReviewListResponse(BaseModel):
    items: list[ContentReviewResponse]
    total: int
    page: int
    page_size: int


# --- Publishing Validation Engine Schemas ---
class ValidationIssue(BaseModel):
    field: str
    message: str
    severity: str = "error"  # "error" or "warning"


class PublishValidationResponse(BaseModel):
    is_valid: bool
    errors: list[ValidationIssue] = Field(default_factory=list)
    warnings: list[ValidationIssue] = Field(default_factory=list)


# --- Exercise Admin Schemas ---
class AdminExerciseCreate(BaseModel):
    title: str
    prompt: str
    category: SkillCategory | None = None
    domain: str | None = None
    level: str = "B1"
    difficulty: int = 3
    question_type: QuestionType = QuestionType.SINGLE_CHOICE
    response_type: str = "single_choice"
    passage_text: str | None = None
    media_url: str | None = None
    instructions: str | None = None
    explanation: str | None = None
    points: int = 10
    options_payload: list[dict[str, Any]] = Field(default_factory=list)
    status: ContentStatus = ContentStatus.DRAFT
    task_type_id: uuid.UUID | None = None
    skill_ids: list[uuid.UUID] = Field(default_factory=list)  # Deprecated: use skill_tags
    skill_tags: list[AdminExerciseSkillTagCreate] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def harmonize_domain_and_category(cls, data: Any) -> Any:
        if isinstance(data, dict):
            dom = data.get("domain")
            cat = data.get("category")
            if dom and not cat:
                try:
                    data["category"] = SkillCategory(dom.lower().strip())
                except ValueError, AttributeError, TypeError:
                    data["category"] = SkillCategory.READING
                data["domain"] = dom.lower().strip()
            elif cat and not dom:
                cat_val = getattr(cat, "value", None) if hasattr(cat, "value") else str(cat)
                data["domain"] = cat_val
            elif not dom and not cat:
                data["domain"] = "reading"
                data["category"] = SkillCategory.READING
        return data


class AdminExerciseUpdate(BaseModel):
    title: str | None = None
    prompt: str | None = None
    category: SkillCategory | None = None
    domain: str | None = None
    level: str | None = None
    difficulty: int | None = None
    question_type: QuestionType | None = None
    response_type: str | None = None
    passage_text: str | None = None
    media_url: str | None = None
    instructions: str | None = None
    explanation: str | None = None
    points: int | None = None
    options_payload: list[dict[str, Any]] | None = None
    status: ContentStatus | None = None
    task_type_id: uuid.UUID | None = None
    skill_ids: list[uuid.UUID] | None = None  # Deprecated: use skill_tags
    skill_tags: list[AdminExerciseSkillTagCreate] | None = None

    @model_validator(mode="before")
    @classmethod
    def harmonize_domain_and_category(cls, data: Any) -> Any:
        if isinstance(data, dict):
            dom = data.get("domain")
            cat = data.get("category")
            if dom and not cat:
                try:
                    data["category"] = SkillCategory(dom.lower().strip())
                except ValueError, AttributeError:
                    data["category"] = SkillCategory.READING
                data["domain"] = dom.lower().strip()
            elif cat and not dom:
                cat_val = getattr(cat, "value", None) if hasattr(cat, "value") else str(cat)
                data["domain"] = cat_val
        return data


class AdminExerciseSkillResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    skill_id: uuid.UUID
    subskill_id: uuid.UUID | None = None
    role: str = "primary"
    weight: float = 1.0
    context: dict | None = None
    skill_code: str | None = None
    skill_name: str | None = None
    subskill_code: str | None = None
    subskill_name: str | None = None

    @model_validator(mode="before")
    @classmethod
    def populate_skill_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            d = dict(data.__dict__) if hasattr(data, "__dict__") else {}
            skill_obj = getattr(data, "skill", None)
            subskill_obj = getattr(data, "subskill", None)
            d["skill_code"] = getattr(skill_obj, "code", None) if skill_obj else None
            d["skill_name"] = getattr(skill_obj, "name", None) if skill_obj else None
            d["subskill_code"] = getattr(subskill_obj, "code", None) if subskill_obj else None
            d["subskill_name"] = getattr(subskill_obj, "name", None) if subskill_obj else None
            return d
        return data


class AdminExerciseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    prompt: str
    category: SkillCategory
    domain: str = "reading"
    level: str
    difficulty: int
    question_type: QuestionType
    response_type: str = "single_choice"
    passage_text: str | None = None
    media_url: str | None = None
    instructions: str | None = None
    explanation: str | None = None
    points: int
    options_payload: list[dict[str, Any]]
    status: str
    version: int
    is_published: bool
    created_by_user_id: uuid.UUID | None = None
    updated_by_user_id: uuid.UUID | None = None
    created_at: datetime.datetime
    skills: list[AdminExerciseSkillResponse] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def safe_skills_and_domain_loader(cls, data: Any) -> Any:
        if not isinstance(data, dict) and hasattr(data, "__dict__"):
            d = {k: v for k, v in data.__dict__.items() if not k.startswith("_")}
            if "skills" not in data.__dict__:
                d["skills"] = []
            if "domain" not in d or not d["domain"]:
                cat = d.get("category")
                d["domain"] = (
                    getattr(cat, "value", None) if hasattr(cat, "value") else str(cat or "reading")
                )
            if "category" not in d or not d["category"]:
                dom = d.get("domain", "reading")
                try:
                    d["category"] = SkillCategory(dom)
                except ValueError, AttributeError, TypeError:
                    d["category"] = SkillCategory.READING
            return d
        elif isinstance(data, dict):
            if "domain" not in data or not data["domain"]:
                cat = data.get("category")
                data["domain"] = (
                    getattr(cat, "value", None) if hasattr(cat, "value") else str(cat or "reading")
                )
            if "category" not in data or not data["category"]:
                dom = data.get("domain", "reading")
                try:
                    data["category"] = SkillCategory(dom)
                except ValueError, AttributeError, TypeError:
                    data["category"] = SkillCategory.READING
        return data


class AdminExerciseListResponse(BaseModel):
    items: list[AdminExerciseResponse]
    total: int
    page: int
    page_size: int


# --- Writing Task Admin Schemas ---
class AdminWritingTaskCreate(BaseModel):
    title: str
    task_type: WritingTaskType = WritingTaskType.SECTION_A
    prompt: str
    stimulus_text: str | None = None
    min_words: int = 80
    max_words: int = 120
    duration_minutes: int = 60
    target_level: str = "B2"
    status: ContentStatus = ContentStatus.DRAFT
    evaluation_criteria: list[dict[str, Any]] = Field(default_factory=list)


class AdminWritingTaskUpdate(BaseModel):
    title: str | None = None
    task_type: WritingTaskType | None = None
    prompt: str | None = None
    stimulus_text: str | None = None
    min_words: int | None = None
    max_words: int | None = None
    duration_minutes: int | None = None
    target_level: str | None = None
    status: ContentStatus | None = None
    evaluation_criteria: list[dict[str, Any]] | None = None


class AdminWritingTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    task_type: WritingTaskType
    prompt: str
    stimulus_text: str | None = None
    min_words: int
    max_words: int
    duration_minutes: int
    target_level: str
    status: str
    version: int
    is_published: bool
    created_by_user_id: uuid.UUID | None = None
    updated_by_user_id: uuid.UUID | None = None
    created_at: datetime.datetime
    updated_at: datetime.datetime


class AdminWritingTaskListResponse(BaseModel):
    items: list[AdminWritingTaskResponse]
    total: int
    page: int
    page_size: int


# --- User Admin Schemas ---
class AdminUserRoleUpdate(BaseModel):
    role: UserRole


class AdminUserStatusUpdate(BaseModel):
    is_active: bool


# --- Taxonomy V2 Schemas Re-export ---
try:
    from app.modules.admin.taxonomy_schemas import (  # noqa: F401
        AdminSkillSummaryResponse,
        SkillLevelDescriptorCreate,
        SkillLevelDescriptorResponse,
        SkillLevelDescriptorUpdate,
        SkillRelationCreate,
        SkillRelationResponse,
        SkillRelationsListResponse,
        TaskTypeCreate,
        TaskTypeResponse,
        TaskTypeUpdate,
        TaxonomyChildSkillCreate,
        TaxonomyMetadataResponse,
        TaxonomyMetricsSummary,
        TaxonomyReparentRequest,
        TaxonomySkillCreate,
        TaxonomySkillDetailResponse,
        TaxonomySkillListItemResponse,
        TaxonomySkillListResponse,
        TaxonomySkillUpdate,
        TaxonomyTreeNodeResponse,
        TaxonomyVersionCreate,
        TaxonomyVersionResponse,
        TaxonomyVersionUpdate,
    )
except ImportError:
    pass
