"""Public contracts for the complete student learning journey."""

import datetime as dt
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.learning.schemas import ExerciseAttemptRequest, ExerciseAttemptResponse

from .profile_schemas import Summary

Modality = Literal["reading", "listening", "writing", "speaking"]


class AccessDecision(BaseModel):
    feature: str
    allowed: bool
    unlimited: bool
    remaining: int | None
    included_limit: int | None = None
    included_cycle: Literal["day", "calendar_month", "billing_period", "one_time"] | None = None
    included_scope: Literal["section_a"] | None = None
    pack_remaining: int = 0
    referral_remaining: int = 0
    reset_at: dt.datetime | None
    timezone: str
    credit_cost: int
    wallet_credit_cost: int = 0
    credit_balance: int
    requires_confirmation: bool
    enabled: bool
    upgrade_path: str
    alternative_path: str
    covered_by_session: bool = False


class Action(BaseModel):
    kind: str
    title: str
    reason: str
    path: str
    entity_id: uuid.UUID | None = None
    estimated_minutes: int = 0


class PlanTask(BaseModel):
    id: str
    title: str
    description: str
    task_type: str
    target_entity_id: uuid.UUID
    skill_name: str = ""
    modality: str
    estimated_minutes: int
    priority: str = "normal"
    status: str
    is_completed: bool
    path: str
    completed_source_id: uuid.UUID | None = None
    replacement_reason: str | None = None


class PlanResponse(BaseModel):
    id: uuid.UUID
    date: str
    timezone: str
    revision: int
    daily_minutes_available: int
    estimated_minutes_total: int
    total_estimated_minutes: int
    total_tasks: int
    completed_tasks: int
    completion_percentage: float
    tasks: list[PlanTask]
    unavailable_reason: str | None = None


class Coverage(BaseModel):
    trend: str = "insufficient_data"
    recent_accuracy: float | None = None
    previous_accuracy: float | None = None
    fresh_observations: int = 0
    modality: Modality
    state: str
    estimate: float | None
    estimated_level: str | None
    confidence: float
    independent_observations: int
    last_observed_at: dt.datetime | None = None


class GoalGap(BaseModel):
    skill_id: uuid.UUID
    skill_name: str
    modality: Modality
    estimate: float
    target_threshold: float
    gap: float
    confidence: float


class GoalProgress(BaseModel):
    target_level: str
    target_date: dt.date | None = None
    assessed_modalities: int
    confirmed_gaps: list[GoalGap]


class ReadingPracticePriority(BaseModel):
    skill_id: uuid.UUID
    skill_name: str


class ReadingDiagnosticSummary(BaseModel):
    attempt_id: uuid.UUID
    estimated_level_label: str
    practice_priorities: list[ReadingPracticePriority]


class PracticeDay(BaseModel):
    date: dt.date
    practiced: bool


class WeeklySummary(BaseModel):
    completed_activities: int
    practice_days: int
    reviewed_items: int
    days: list[PracticeDay] | None = None


class JourneyResponse(BaseModel):
    learning_profile: Summary | None = None
    goal: GoalProgress | None = None
    reading_diagnostic: ReadingDiagnosticSummary | None = None
    feedback_pending: bool = False
    feedback_path: str | None = None
    state: str
    next_action: Action | None
    plan: PlanResponse
    coverage: list[Coverage]
    access: list[AccessDecision]
    projection_status: str
    last_calculated_at: dt.datetime | None
    calculation_version: str
    weekly_summary: WeeklySummary
    exam_date_passed: bool
    inactivity_days: int
    disclaimer: str
    simulation: SimulationRecommendation | None = None
    cefr_bands: dict[Modality, SavedBand] = Field(default_factory=dict)


class SimulationRecommendation(BaseModel):
    kind: Literal["practice", "comprehension", "full"]
    path: str | None
    requirements: dict[str, bool]
    practice_modality: Literal["reading", "listening"] | None = None


class SavedBand(BaseModel):
    band: str
    source: str
    recorded_at: dt.datetime
    path: str


class SimulationQuoteLine(BaseModel):
    reserved_units: int
    unit: Literal["seconds", "activity"]
    period_basis: str | None
    component: str
    duration_seconds: int | None = None
    source: str
    wallet_cost: int
    wallet_balance: int
    included_remaining: int | None
    pack_remaining: int
    referral_remaining: int
    reset_at: dt.datetime | None


class SimulationQuote(BaseModel):
    allowed: bool
    lines: list[SimulationQuoteLine]
    deadline: dt.datetime | None
    referral_cost: int
    referral_balance: int
    quote_key: str | None
    quote_expires_at: dt.datetime | None = None
    message: str | None


class AssessmentConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quote_key: str = Field(pattern=r"^[0-9a-f]{64}$")


class SimulationConfirmation(AssessmentConfirmation):
    request_id: uuid.UUID


SimulationComponentKind = Literal["comprehension", "writing_a", "writing_b", "speaking"]


class SimulationComponent(BaseModel):
    kind: SimulationComponentKind
    label: str
    status: str
    path: str | None


class SessionEvent(BaseModel):
    key: str
    at: dt.datetime


class SessionTimeline(BaseModel):
    items: list[SessionEvent]
    total: int
    page: int
    page_size: int


class SessionTiming(BaseModel):
    phase: str | None = None
    phase_expires_at: dt.datetime | None = None
    profile: str
    server_time: dt.datetime
    session_hard_deadline_at: dt.datetime
    reservation_expires_at: dt.datetime
    exam_time_remaining_seconds: int
    elapsed_seconds: int
    deadlines: dict[str, dt.datetime]
    outcome: str | None


class SimulationView(BaseModel):
    timing: SessionTiming | None = None
    id: uuid.UUID
    deadline: dt.datetime
    closed: bool
    components: list[SimulationComponent]
    bands: dict[Modality, str]
    band_details: dict[Modality, SavedBand]


class SessionStart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_key: str = Field(min_length=1, max_length=100)
    modality: Literal["reading", "listening"] = "reading"
    skill_id: uuid.UUID | None = None
    task_id: uuid.UUID | None = None
    review_id: uuid.UUID | None = None
    exercise_id: uuid.UUID | None = None
    count: int = Field(default=5, ge=1, le=10)


class QuickStart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_key: str = Field(min_length=1, max_length=100)


class QuickStatus(BaseModel):
    answered_count: int
    total_questions: int


class PracticeSkill(BaseModel):
    id: uuid.UUID
    name: str


class PracticeCatalogItem(BaseModel):
    id: uuid.UUID
    title: str
    modality: Literal["reading", "listening"]
    level: str
    skills: list[PracticeSkill]
    reason: str | None = None


class PracticeCatalogPage(BaseModel):
    items: list[PracticeCatalogItem]
    total: int
    page: int
    page_size: int


class PracticeSkillPage(BaseModel):
    items: list[PracticeSkill]
    total: int
    page: int
    page_size: int


class SessionAnswer(ExerciseAttemptRequest):
    model_config = ConfigDict(extra="forbid")
    item_id: uuid.UUID


class PracticeItem(BaseModel):
    id: uuid.UUID
    exercise_id: uuid.UUID
    position: int
    answered: bool
    is_review: bool = False
    question: dict[str, Any]
    result: ExerciseAttemptResponse | None = None


class SessionResponse(BaseModel):
    skill_id: uuid.UUID | None = None
    review_id: uuid.UUID | None = None
    id: uuid.UUID
    modality: str
    mode: Literal["standard", "quick"] = "standard"
    status: str
    answered_count: int
    total_questions: int
    items: list[PracticeItem]


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_key: str = Field(min_length=1, max_length=100)
    outcome: Literal["viewed", "retrieved", "failed"]
    attempt_id: uuid.UUID | None = None


class ReviewItem(BaseModel):
    id: uuid.UUID
    skill_id: uuid.UUID
    entity_id: uuid.UUID
    entity_type: str
    next_review_at: dt.datetime | None
    interval_days: int
    explanation: str | None = None
    user_answer: str | None = None
    correct_answer: str | None = None
    practice_path: str | None = None


class ReviewPage(BaseModel):
    items: list[ReviewItem]
    total: int
    page: int
    page_size: int


class PracticeTrend(BaseModel):
    trend: str
    previous_accuracy: float | None
    recent_accuracy: float | None
    fresh_observations: int


class EvidencePage(BaseModel):
    items: list[dict[str, Any]]
    total: int
    page: int
    page_size: int
    comparison: PracticeTrend | None = None


class CreditConfirmation(BaseModel):
    confirmed: bool = False


class ReferralCapture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=8, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")


class ReferralStatus(BaseModel):
    id: uuid.UUID
    status: str
    email_verified: bool
    diagnostic_completed: bool
    practice_days: int
    reward_credits: int
    invitee_reward_credits: int = 0
    rewarded_at: dt.datetime | None


ReferralFeature = Literal["exercises", "mock_tests", "full_mock_tests", "ai_writing", "ai_speaking"]


class ReferralRate(BaseModel):
    feature: ReferralFeature
    cost: int
    units: int
    available: bool


class ReferralAllowance(BaseModel):
    feature: ReferralFeature
    units: int
    next_expiry: dt.datetime


class ReferralRedemptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    feature: ReferralFeature
    request_id: uuid.UUID


class ReferralRedemptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    feature: ReferralFeature
    units: int
    credits: int
    expires_at: dt.datetime


class ReferralPage(BaseModel):
    enabled: bool
    code: str | None
    share_path: str | None
    monthly_cap: int = 20
    reward_per_referral: int = 5
    credits_earned_this_month: int
    balance: int
    reward_days: int
    rates: list[ReferralRate]
    allowances: list[ReferralAllowance]
    welcome_rewarded: bool
    items: list[ReferralStatus]
    total: int
    page: int
    page_size: int


class FeedbackJobResponse(BaseModel):
    id: uuid.UUID
    feature: str
    entity_id: uuid.UUID
    status: str
    error_code: str | None
    result_id: uuid.UUID | None
    updated_at: dt.datetime


class AccessOverview(BaseModel):
    decisions: list[AccessDecision]
    packages_available: bool
    referrals_available: bool


class SpeakingScenarioView(BaseModel):
    id: uuid.UUID
    title: str
    target_level: str
    document_title: str
    document_content: str


class ScoreEstimate(BaseModel):
    score: float
    estimated_cefr: str
    estimated_nclc: str
    disclaimer: str


class LearningPlanOffer(BaseModel):
    sku: str
    name: str
    eur_cents: int
    tnd_monthly: int
    checkout_price_id: uuid.UUID | None = None


class LearningPackages(BaseModel):
    plans: list[LearningPlanOffer] = Field(default_factory=list)
    benefits_available: bool = False
    starter_daily_questions: int = 10
    starter_monthly_simulations: int = 1
    prep_ai_credits: int = 20
    writing_credit_cost: int = 1
    speaking_credit_cost: int = 2
    paid_packages_available: bool
    referrals_available: bool
