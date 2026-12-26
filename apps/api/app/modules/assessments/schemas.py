"""Pydantic schemas for the generic assessment domain."""

import datetime
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.assessments.bank_schemas import AssetReference, CandidateImage, StudentPresentation
from app.modules.assessments.enums import (
    AssessmentType,
    AttemptStatus,
    NavigationPolicy,
    QuestionType,
    ScoringPolicy,
)

DiagnosticFormat = Literal["ce", "ce_co"]


class DiagnosticStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: DiagnosticFormat = "ce"


class AdaptiveDiagnosticConfig(BaseModel):
    """Admin-configurable parameters for the adaptive reading diagnostic.

    Defaults encode the approved v1 design: A1-C2 theta bands starting from an
    A2/B1 prior, ~10-15 items, SE-based stopping, info-gain + skill-coverage selection.
    Stored as JSONB on assessments.adaptive_config; absent/null means defaults.
    """

    model_config = ConfigDict(extra="forbid")

    initial_theta: float = -0.5
    theta_min: float = -2.0
    theta_max: float = 2.0
    min_items: int = Field(default=10, ge=5, le=50)
    max_items: int = Field(default=15, ge=5, le=50)
    anchor_items: int = Field(default=4, ge=2, le=10)
    se_stop: float = Field(default=0.5, gt=0.0, le=1.5)
    skill_coverage_weight: float = Field(default=0.4, ge=0.0, le=1.0)
    band_thresholds: dict[str, float] = Field(
        default_factory=lambda: {
            "A1": -2,
            "A2": -1.5,
            "B1": -0.5,
            "B2": 0.7,
            "C1": 1.25,
            "C2": 1.75,
        }
    )

    @model_validator(mode="after")
    def _check_bounds(self) -> AdaptiveDiagnosticConfig:
        if self.theta_min >= self.theta_max:
            raise ValueError("theta_min must be < theta_max")
        if not self.theta_min <= self.initial_theta <= self.theta_max:
            raise ValueError("initial_theta must lie within [theta_min, theta_max]")
        if self.min_items > self.max_items:
            raise ValueError("min_items must be <= max_items")
        if self.anchor_items >= self.min_items:
            raise ValueError("anchor_items must be < min_items")
        if not self.band_thresholds:
            raise ValueError("band_thresholds must not be empty")
        for band, threshold in self.band_thresholds.items():
            if not self.theta_min <= threshold <= self.theta_max:
                raise ValueError(
                    f"band_thresholds[{band!r}] must lie within [theta_min, theta_max]"
                )
        return self

    @classmethod
    def from_assessment(cls, adaptive_config: dict[str, Any] | None) -> AdaptiveDiagnosticConfig:
        """Build the effective config for an assessment (null/absent = defaults)."""
        values = dict(adaptive_config or {})
        if values.get("band_thresholds") == {"A2": -1.5, "B1": -0.5, "B2": 0.7} and (
            values.get("theta_min", -2) <= -2 and values.get("theta_max", 2) >= 1.75
        ):
            # Previously published definitions explicitly stored the old defaults.
            values.pop("band_thresholds")
        return cls.model_validate(values)

    def theta_to_band(self, theta: float) -> str:
        """Map a theta estimate to a CEFR band label (highest threshold <= theta, floored at lowest band)."""
        band = min(self.band_thresholds, key=lambda b: self.band_thresholds[b])
        for candidate, threshold in self.band_thresholds.items():
            if theta >= threshold >= self.band_thresholds[band]:
                band = candidate
        return band


# ==========================================
# Student / In-Progress Taking Views
# (NO correct answers or explanations leaked)
# ==========================================


class QuestionOptionStudentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    content: str
    order_index: int
    image: CandidateImage | None = None


class StimulusStudentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    modality: str
    content_text: str | None = None
    text_format: str = "plain_text"
    word_count: int | None = None
    media_url: str | None = None
    media_type: str | None = None
    source_citation: str | None = None
    student_presentation: StudentPresentation | None = None
    display_label: str | None = None
    images: list[CandidateImage] = Field(default_factory=list)
    audio_assets: list[AssetReference] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def public_rich_document(cls, data: Any) -> Any:
        presentation = (
            data.get("student_presentation")
            if isinstance(data, dict)
            else getattr(data, "student_presentation", None)
        )
        blocks = (
            data.get("content_blocks")
            if isinstance(data, dict)
            else getattr(data, "content_blocks", None)
        )
        modality = (
            data.get("modality") if isinstance(data, dict) else getattr(data, "modality", None)
        )
        if presentation or (modality == "listening" and blocks):
            from app.modules.admin.bank_service import student_stimulus

            public = student_stimulus(data)
            if isinstance(data, dict):
                public["display_label"] = data.get("display_label")
            return public
        return data


class QuestionSkillTagResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    skill_id: uuid.UUID
    subskill: str | None = None
    weight: float = 1.0


class QuestionStudentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    section_id: uuid.UUID | None = None
    stimulus_id: uuid.UUID | None = None
    stimulus: StimulusStudentResponse | None = None
    documents: list[StimulusStudentResponse] = Field(default_factory=list)
    document_group_id: str | None = None
    question_set_id: str | None = None
    group_instruction: str | None = None
    prompt: str
    instructions: str | None = None
    question_type: QuestionType
    response_type: str = "single_choice"
    order_index: int
    level: str
    target_cefr: str | None = None
    difficulty: int
    difficulty_rating: int | None = None
    cognitive_complexity: str | None = None
    points: int
    media_url: str | None = None
    options: list[QuestionOptionStudentResponse] = []
    skill_tags: list[QuestionSkillTagResponse] = []

    @model_validator(mode="before")
    @classmethod
    def handle_unloaded_relationships(cls, data: Any) -> Any:
        if not isinstance(data, dict) and hasattr(data, "__table__"):
            d = dict(data.__dict__)
            if "stimulus" not in d:
                d["stimulus"] = None
            if "options" not in d:
                d["options"] = []
            if "skill_tags" not in d:
                d["skill_tags"] = []
            return d
        return data


class AssessmentSectionQuestionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    section_id: uuid.UUID
    question_id: uuid.UUID
    order_index: int
    points_override: int | None = None


class AssessmentSectionStudentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assessment_id: uuid.UUID
    title: str
    instructions: str | None = None
    order_index: int
    duration_seconds: int | None = None
    media_url: str | None = None
    passage_text: str | None = None
    questions: list[QuestionStudentResponse] = []


class AssessmentListItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None = None
    assessment_type: AssessmentType
    duration_seconds: int
    estimated_completion_time_minutes: int = 40
    level: str = "B1-C1"
    navigation_policy: NavigationPolicy
    scoring_policy: ScoringPolicy
    max_attempts: int | None = None
    pass_percentage: float | None = None
    section_count: int = 0
    question_count: int = 0
    total_points: int = 0
    is_diagnostic: bool = False


class PaginatedAssessmentsResponse(BaseModel):
    items: list[AssessmentListItemResponse]
    total: int
    page: int
    page_size: int


class AssessmentDetailResponse(BaseModel):
    planned_question_count: int | None = None
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None = None
    assessment_type: AssessmentType
    duration_seconds: int
    estimated_completion_time_minutes: int = 40
    level: str = "B1-C1"
    navigation_policy: NavigationPolicy
    scoring_policy: ScoringPolicy
    max_attempts: int | None = None
    pass_percentage: float | None = None
    is_diagnostic: bool = False
    sections: list[AssessmentSectionStudentResponse] = []


class AnswerSubmitRequest(BaseModel):
    """Payload for submitting or updating an answer within an attempt."""

    question_id: uuid.UUID
    selected_option_id: uuid.UUID | None = None
    selected_option_ids: list[uuid.UUID] = Field(default_factory=list)
    text_response: str | None = None
    response_payload: dict[str, Any] | list[Any] | None = None
    client_timestamp: datetime.datetime | None = None


class PutAnswerRequest(BaseModel):
    """Payload for PUT /api/v1/attempts/{id}/answers/{question_id}."""

    selected_option_id: uuid.UUID | None = None
    selected_option_ids: list[uuid.UUID] = Field(default_factory=list)
    text_response: str | None = None
    response_payload: dict[str, Any] | list[Any] | None = None
    client_timestamp: datetime.datetime | None = None


class AttemptNavigationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_index: int = Field(ge=0, le=10000)


class AttemptAnswerStudentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    attempt_id: uuid.UUID
    question_id: uuid.UUID
    selected_option_id: uuid.UUID | None = None
    selected_option_ids: list[str] = []
    text_response: str | None = None
    response_payload: dict[str, Any] | list[Any] | None = None
    scoring_status: str | None = None
    answered_at: datetime.datetime


class AttemptDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assessment_id: uuid.UUID
    assessment_version_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    student_id: uuid.UUID | None = None
    status: AttemptStatus
    started_at: datetime.datetime | None = None
    expires_at: datetime.datetime | None = None
    submitted_at: datetime.datetime | None = None
    remaining_seconds: int
    answers: list[AttemptAnswerStudentResponse] = []


class AttemptStateResponse(BaseModel):
    """Server-authoritative state for active attempt sync and reconnection."""

    current_question_index: int = 0
    attempt_id: uuid.UUID
    assessment_id: uuid.UUID
    assessment_version_id: uuid.UUID | None = None
    user_id: uuid.UUID | None = None
    student_id: uuid.UUID | None = None
    status: AttemptStatus
    started_at: datetime.datetime | None = None
    expires_at: datetime.datetime | None = None
    timing_profile: str = "legacy"
    server_time: datetime.datetime
    remaining_seconds: int
    is_expired: bool
    answered_count: int
    total_questions: int
    answers: dict[str, Any] = Field(default_factory=dict)


# ==========================================
# Adaptive Diagnostic Flow
# ==========================================


class DiagnosticProgressResponse(BaseModel):
    answered_count: int
    delivered_count: int
    min_items: int
    max_items: int


class DiagnosticNextResponse(BaseModel):
    """One step of the adaptive diagnostic: pending question or completion."""

    finished: bool = False
    question: QuestionStudentResponse | None = None
    questions: list[QuestionStudentResponse] = Field(default_factory=list)
    saved_answers: dict[str, str] = Field(default_factory=dict)
    order_index: int | None = None
    progress: DiagnosticProgressResponse
    expires_at: datetime.datetime | None = None


# ==========================================
# Post-Submission Results Views
# (Full breakdown, explanations, scores)
# ==========================================


class QuestionOptionResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    content: str
    order_index: int
    is_correct: bool
    explanation: str | None = None


class AttemptAnswerResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_id: uuid.UUID
    selected_option_id: uuid.UUID | None = None
    selected_option_ids: list[str] = []
    text_response: str | None = None
    response_payload: dict[str, Any] | list[Any] | None = None
    is_correct: bool | None = None
    points_awarded: float = 0.0
    scoring_status: str | None = None
    answered_at: datetime.datetime


class QuestionResultResponse(BaseModel):
    id: uuid.UUID
    section_id: uuid.UUID
    prompt: str
    question_type: QuestionType
    order_index: int
    level: str
    difficulty: int
    points: int
    explanation: str | None = None
    media_url: str | None = None
    options: list[QuestionOptionResultResponse] = []
    user_answer: AttemptAnswerResultResponse | None = None


class SectionResultResponse(BaseModel):
    id: uuid.UUID
    title: str
    instructions: str | None = None
    order_index: int
    passage_text: str | None = None
    media_url: str | None = None
    questions: list[QuestionResultResponse] = []


class ModalityEstimateResponse(BaseModel):
    band: str
    accuracy: float
    calculation_version: str


class AttemptScoreResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    attempt_id: uuid.UUID
    total_points: float
    max_points: float
    percentage: float
    is_passed: bool | None = None
    estimated_level: str | None = None
    scoring_algorithm_version: str = "v2"
    skill_scores: dict[str, Any] = {}
    modality_estimates: dict[str, ModalityEstimateResponse] | None = None
    scored_at: datetime.datetime


class MistakeItemResponse(BaseModel):
    """Educational breakdown of an incorrectly answered question."""

    question_id: uuid.UUID
    prompt: str
    level: str
    points: int
    user_answer: str | None = None
    correct_answer: str | None = None
    explanation: str | None = None
    skill_name: str | None = None
    subskill: str | None = None


class RecommendedExerciseResultResponse(BaseModel):
    """Targeted exercise suggestion generated after grading."""

    id: uuid.UUID
    title: str
    category: str
    difficulty: int
    level: str
    target_skill_name: str
    reason: str
    priority: str = "medium"


class StructuredWeaknessResponse(BaseModel):
    skill_id: uuid.UUID | None = None
    skill_code: str
    skill_name: str
    score_percentage: float
    subskill_name: str | None = None
    section_title: str | None = None
    task_type: str | None = None
    exercise_id: uuid.UUID | None = None
    exercise_title: str | None = None


class DiagnosticObservedSkillResponse(BaseModel):
    skill_id: uuid.UUID
    name: str
    question_count: int
    independent_documents: int
    percentage: float
    evidence_label: str


class DiagnosticReportResponse(BaseModel):
    complete: bool
    answered_count: int
    minimum_answers: int
    scope: str = "reading"
    estimated_level_label: str | None = None
    assessed_skills: list[DiagnosticObservedSkillResponse] = Field(default_factory=list)
    unassessed_modalities: list[str] = Field(
        default_factory=lambda: ["listening", "writing", "speaking"]
    )
    attempts_remaining: int = 0
    levels_by_modality: dict[str, str] = Field(default_factory=dict)


class AttemptResultsResponse(BaseModel):
    attempt_id: uuid.UUID
    assessment_id: uuid.UUID
    user_id: uuid.UUID | None = None
    status: AttemptStatus
    started_at: datetime.datetime | None = None
    expires_at: datetime.datetime | None = None
    submitted_at: datetime.datetime | None = None
    score: AttemptScoreResponse
    simulation_id: uuid.UUID | None = None
    diagnostic: DiagnosticReportResponse | None = None
    sections: list[SectionResultResponse] = []
    disclaimer: str = (
        "Ce résultat constitue une estimation indicative de performance basée sur notre algorithme de simulation. "
        "Il ne s'agit en aucun cas d'une attestation ou certification officielle TEF délivrée par la CCI Paris Île-de-France."
    )
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    structured_weaknesses: list[StructuredWeaknessResponse] = Field(default_factory=list)
    mistakes: list[MistakeItemResponse] = Field(default_factory=list)
    recommended_exercises: list[RecommendedExerciseResultResponse] = Field(default_factory=list)


class ActiveAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assessment_id: uuid.UUID
    title: str
    assessment_type: AssessmentType
    level: str = "B1-C1"
    duration_seconds: int
    remaining_seconds: int
    started_at: datetime.datetime
    expires_at: datetime.datetime
    total_questions: int = 0
    answered_count: int = 0


class AttemptHistoryItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    assessment_id: uuid.UUID
    title: str
    assessment_type: AssessmentType
    level: str = "B1-C1"
    score_percentage: float | None = None
    passed: bool | None = None
    estimated_level: str | None = None
    status: AttemptStatus
    started_at: datetime.datetime
    submitted_at: datetime.datetime | None = None
    duration_seconds: int | None = None


class AssessmentRecommendationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    assessment_id: uuid.UUID
    title: str
    assessment_type: AssessmentType
    level: str = "B2"
    duration_seconds: int
    estimated_completion_time_minutes: int
    question_count: int = 0
    section_count: int = 0
    reason: str
    recommendation_type: str = "simulation"


# ==========================================
# Public / Guest Diagnostic Flow
# (anonymous session, results locked until signup)
# ==========================================


class GuestSessionResponse(BaseModel):
    """Anonymous session contract returned by the public bootstrap endpoint."""

    expires_at: datetime.datetime


class GuestDiagnosticOverviewResponse(BaseModel):
    """Public summary of the adaptive diagnostic available to visitors."""

    assessment_id: uuid.UUID
    title: str
    description: str | None = None
    duration_seconds: int
    estimated_completion_time_minutes: int
    min_items: int
    max_items: int
    resume_window_hours: int = 24
    listening_available: bool
    combined_estimated_minutes: int
    active_format: DiagnosticFormat | None = None
    active_attempt_id: uuid.UUID | None = None
    last_result_id: uuid.UUID | None = None
    attempts_remaining: int


class GuestDiagnosticCompletionResponse(BaseModel):
    """Locked completion payload: never contains scores, answers, or explanations."""

    attempt_id: uuid.UUID
    status: AttemptStatus
    submitted_at: datetime.datetime | None = None
    completed: bool
    results_locked: bool
    results_require_account: bool


class GuestClaimResponse(BaseModel):
    """Minimal machine-readable outcome of a guest account-claim request.

    Deliberately excludes scores, answers, and explanations: the authenticated
    results endpoint remains the source of truth. ``outcome`` tells the client
    what to do next without leaking assessment data.
    """

    claimed: bool
    outcome: str
    attempt_id: uuid.UUID | None = None
    status: AttemptStatus | None = None
    resumable: bool = False
    has_results: bool = False
    guest_session_cleared: bool = False
