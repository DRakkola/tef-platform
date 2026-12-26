"""Canonical G1 objective evidence and mastery projection contracts.

Authority: ``docs/tef-platform-specs/05_SCORING_AND_FORMULAS.md`` (§2, §4-§7, §9)
and ``docs/tef-platform-specs/12_DATA_MODEL_AND_EVENTS.md`` (§3, §5).

Only DECIDED and MVP DEFAULT rules are encoded here. Decisions still marked OPEN
in ``15_OPEN_DECISIONS_AND_CONFIG.md`` (minimum PROVISIONAL/ESTABLISHED gates,
mastery bands, shared-stimulus cap, spaced-refresh factor, item-quality
adjustment policy) are intentionally NOT silently resolved:
  - projections never display a definitive mastery band;
  - spaced-refresh exposure requires an explicitly supplied, signed factor;
  - a reduced item quality factor requires an audited correction reference.

These are pure domain functions. Persistence (outbox table, worker consumption,
rebuild) must be added behind the same event keys and policy version.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Sequence
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.exceptions import AppException
from app.modules.assessments.enums import CEFRLevel
from app.modules.assessments.published_metadata import WEIGHT_TOLERANCE

EVIDENCE_POLICY_VERSION = "glps-evidence-v1"
PRIOR_ALPHA = 1.0
PRIOR_BETA = 1.0
SPACED_REFRESH_DAYS = 30.0
FIRST_EXPOSURE_FACTOR = 1.00
SECOND_EXPOSURE_FACTOR = 0.20
RECENT_REPEAT_EXPOSURE_FACTOR = 0.05


class EvidenceSource(str, Enum):
    DIAGNOSTIC = "diagnostic"
    FOCUSED_DRILL = "focused_drill"
    VARIABLE_TEST = "variable_test"
    PARTIAL_SIMULATION = "partial_simulation"
    FULL_SIMULATION = "full_simulation"
    AI_PRODUCTIVE = "ai_productive"
    HUMAN_PRODUCTIVE = "human_productive"


SOURCE_FACTORS: dict[EvidenceSource, float] = {
    EvidenceSource.DIAGNOSTIC: 0.45,
    EvidenceSource.FOCUSED_DRILL: 0.75,
    EvidenceSource.VARIABLE_TEST: 0.90,
    EvidenceSource.PARTIAL_SIMULATION: 1.00,
    EvidenceSource.FULL_SIMULATION: 1.00,
    EvidenceSource.AI_PRODUCTIVE: 0.60,
    EvidenceSource.HUMAN_PRODUCTIVE: 0.95,
}


class ObjectiveOutcome(str, Enum):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    UNANSWERED = "unanswered"
    NOT_REACHED = "not_reached"
    TECHNICAL_FAILURE = "technical_failure"
    INVALIDATED = "invalidated"
    HINT_USED = "hint_used"


MASTERY_OUTCOMES = frozenset({ObjectiveOutcome.CORRECT, ObjectiveOutcome.INCORRECT})
BEHAVIOR_OUTCOMES = frozenset({ObjectiveOutcome.UNANSWERED, ObjectiveOutcome.NOT_REACHED})
VOID_OUTCOMES = frozenset({ObjectiveOutcome.TECHNICAL_FAILURE, ObjectiveOutcome.INVALIDATED})


class EvidenceEventStatus(str, Enum):
    MASTERY_EVIDENCE = "mastery_evidence"
    BEHAVIOR_ONLY = "behavior_only"
    VOIDED = "voided"
    SUPPRESSED = "suppressed"


class EvidenceState(str, Enum):
    NOT_ASSESSED = "NOT_ASSESSED"
    PROVISIONAL = "PROVISIONAL"
    ESTABLISHED = "ESTABLISHED"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class ContributionState(str, Enum):
    """Activation state of a contribution in a rebuildable projection."""

    ACTIVE = "active"
    SUPERSEDED = "superseded"
    VOIDED = "voided"


ACTIVE_CONTRIBUTION_STATES = frozenset({ContributionState.ACTIVE})


class ObjectiveResponse(BaseModel):
    """One immutable, server-scored objective response eligible for evidence."""

    model_config = ConfigDict(extra="forbid")

    attempt_item_id: uuid.UUID
    activity_attempt_id: uuid.UUID
    question_version_id: uuid.UUID
    learner_id: uuid.UUID
    target_cefr: CEFRLevel
    source: EvidenceSource
    outcome: ObjectiveOutcome
    skill_weights: dict[str, float]
    exposure_index: int = Field(ge=1)
    days_since_first_exposure: float = Field(default=0.0, ge=0.0)
    item_quality_factor: float = Field(default=1.0, ge=0.0, le=1.0)
    quality_audit_ref: str | None = None
    stimulus_id: uuid.UUID | None = None
    policy_version: str = EVIDENCE_POLICY_VERSION
    spaced_refresh_factor: float | None = Field(default=None, gt=0.0, le=1.0)

    @field_validator("skill_weights")
    @classmethod
    def validate_skill_weights(cls, weights: dict[str, float]) -> dict[str, float]:
        if not weights:
            raise ValueError("at least one skill weight is required")
        for code, weight in weights.items():
            if not code.strip():
                raise ValueError("skill code must not be blank")
            if not isinstance(weight, (int, float)) or isinstance(weight, bool):
                raise TypeError(f"skill weight for {code} must be numeric")
            if not math.isfinite(weight) or weight <= 0.0:
                raise ValueError(f"skill weight for {code} must be positive and finite")
        total = sum(weights.values())
        if abs(total - 1.0) > WEIGHT_TOLERANCE:
            raise ValueError(f"skill weights must sum to 1 (got {total:.4f})")
        return weights

    @field_validator("policy_version")
    @classmethod
    def validate_policy_version(cls, value: str) -> str:
        if value != EVIDENCE_POLICY_VERSION:
            raise ValueError(f"unsupported evidence policy version: {value}")
        return value

    @model_validator(mode="after")
    def validate_audited_quality(self) -> ObjectiveResponse:
        if self.item_quality_factor < 1.0 and not self.quality_audit_ref:
            raise ValueError("reduced item quality factor requires quality_audit_ref")
        return self


class EvidenceContribution(BaseModel):
    """One skill-level contribution derived from a parent evidence event."""

    event_key: str
    skill_code: str
    cefr_level: CEFRLevel
    skill_weight: float
    observation_weight: float
    contribution_weight: float
    outcome: float
    weighted_success: float
    weighted_failure: float
    activation_state: ContributionState = ContributionState.ACTIVE


class EvidenceEvent(BaseModel):
    """Parent event payload suitable for transactional outbox persistence."""

    event_key: str
    policy_version: str
    learner_id: uuid.UUID
    activity_attempt_id: uuid.UUID
    attempt_item_id: uuid.UUID
    question_version_id: uuid.UUID
    stimulus_id: uuid.UUID | None
    target_cefr: CEFRLevel
    source: EvidenceSource
    outcome: ObjectiveOutcome
    status: EvidenceEventStatus
    source_factor: float
    item_quality_factor: float
    exposure_factor: float
    observation_weight: float
    contributions: list[EvidenceContribution]


class MasteryProjection(BaseModel):
    """Beta-Bernoulli mastery projection for one (learner, skill, CEFR) target."""

    learner_id: uuid.UUID
    skill_code: str
    cefr_level: CEFRLevel
    alpha: float
    beta: float
    mastery_mean: float
    effective_evidence: float
    evidence_state: EvidenceState
    mastery_band: str | None = None
    algorithm_version: str = EVIDENCE_POLICY_VERSION


def objective_raw_score(outcome: ObjectiveOutcome) -> float:
    """TEF-style raw points: 1 correct, 0 for anything else; no negative marking."""
    return 1.0 if outcome == ObjectiveOutcome.CORRECT else 0.0


def section_raw_score(outcomes: Sequence[ObjectiveOutcome]) -> tuple[float, float]:
    """Return (raw_points, max_raw_points) independent of CEFR/difficulty/weights."""
    return sum(objective_raw_score(o) for o in outcomes), float(len(outcomes))


def exposure_factor_for(response: ObjectiveResponse) -> float:
    """Resolve the exposure factor under 05 §4.

    Spaced refresh (>30 days) remains an OPEN decision; callers must supply an
    explicit factor instead of silently choosing one.
    """
    if response.exposure_index == 1:
        return FIRST_EXPOSURE_FACTOR
    if response.exposure_index == 2:
        return SECOND_EXPOSURE_FACTOR
    if response.days_since_first_exposure < SPACED_REFRESH_DAYS:
        return RECENT_REPEAT_EXPOSURE_FACTOR
    if response.spaced_refresh_factor is None:
        raise AppException(
            message="Spaced-refresh exposure factor requires signed policy decision",
            code="EVIDENCE_POLICY_UNSIGNED",
            status_code=422,
            details={"policy_version": response.policy_version},
        )
    return response.spaced_refresh_factor


def event_key_for(attempt_item_id: uuid.UUID, policy_version: str = EVIDENCE_POLICY_VERSION) -> str:
    """Stable idempotency key: attempt_item_id + evidence policy version."""
    return f"{attempt_item_id}:{policy_version}"


def build_objective_evidence(response: ObjectiveResponse) -> EvidenceEvent:
    """Build one parent evidence event and its per-skill contributions.

    Wrong answers carry the same non-zero observation weight as correct
    answers; outcome affects alpha/beta, never observation_weight (05 §5).
    """
    source_factor = SOURCE_FACTORS[response.source]
    outcome_is_mastery = response.outcome in MASTERY_OUTCOMES
    # Unresolved spaced-refresh policy must never abort non-mastery events.
    exposure_factor = exposure_factor_for(response) if outcome_is_mastery else 0.0
    observation_weight = (
        source_factor * response.item_quality_factor * exposure_factor
        if outcome_is_mastery
        else 0.0
    )

    if outcome_is_mastery:
        status = EvidenceEventStatus.MASTERY_EVIDENCE
        outcome_value = 1.0 if response.outcome == ObjectiveOutcome.CORRECT else 0.0
    elif response.outcome in BEHAVIOR_OUTCOMES:
        status = EvidenceEventStatus.BEHAVIOR_ONLY
        outcome_value = 0.0
    elif response.outcome in VOID_OUTCOMES:
        status = EvidenceEventStatus.VOIDED
        outcome_value = 0.0
    else:
        status = EvidenceEventStatus.SUPPRESSED
        outcome_value = 0.0

    event_key = event_key_for(response.attempt_item_id, response.policy_version)
    contributions = [
        EvidenceContribution(
            event_key=event_key,
            skill_code=skill_code,
            cefr_level=response.target_cefr,
            skill_weight=skill_weight,
            observation_weight=observation_weight,
            contribution_weight=observation_weight * skill_weight,
            outcome=outcome_value,
            weighted_success=observation_weight * skill_weight * outcome_value,
            weighted_failure=observation_weight * skill_weight * (1.0 - outcome_value),
        )
        for skill_code, skill_weight in response.skill_weights.items()
        if status == EvidenceEventStatus.MASTERY_EVIDENCE
    ]

    return EvidenceEvent(
        event_key=event_key,
        policy_version=response.policy_version,
        learner_id=response.learner_id,
        activity_attempt_id=response.activity_attempt_id,
        attempt_item_id=response.attempt_item_id,
        question_version_id=response.question_version_id,
        stimulus_id=response.stimulus_id,
        target_cefr=response.target_cefr,
        source=response.source,
        outcome=response.outcome,
        status=status,
        source_factor=source_factor,
        item_quality_factor=response.item_quality_factor,
        exposure_factor=exposure_factor,
        observation_weight=observation_weight,
        contributions=contributions,
    )


def supersede_contributions(
    contributions: Sequence[EvidenceContribution],
    *,
    superseded_event_keys: frozenset[str] | set[str],
    reason: str,
) -> list[EvidenceContribution]:
    """Retract prior contributions when a later evaluation/audit replaces them.

    Original records are retained with an audit reason in the caller's event log;
    only the returned activation state changes for projection rebuilds.
    """
    if not reason.strip():
        raise ValueError("supersession reason is required")
    return [
        c.model_copy(
            update={
                "activation_state": ContributionState.SUPERSEDED,
            }
        )
        if c.event_key in superseded_event_keys
        else c
        for c in contributions
    ]


def void_contributions(
    contributions: Sequence[EvidenceContribution],
    *,
    voided_event_keys: frozenset[str] | set[str],
) -> list[EvidenceContribution]:
    """Void contributions (e.g. invalidated content) without deleting history."""
    return [
        c.model_copy(update={"activation_state": ContributionState.VOIDED})
        if c.event_key in voided_event_keys
        else c
        for c in contributions
    ]


def active_contributions(
    contributions: Sequence[EvidenceContribution],
) -> list[EvidenceContribution]:
    """Return one deterministic, active contribution per idempotency key.

    Retries of the same `(event_key, skill_code, cefr_level)` cannot double count.
    Conflicting payloads under one immutable key fail closed instead of silently
    choosing a winner.
    """
    seen: dict[tuple[str, str, CEFRLevel], EvidenceContribution] = {}
    for contribution in contributions:
        if contribution.activation_state not in ACTIVE_CONTRIBUTION_STATES:
            continue
        key = (contribution.event_key, contribution.skill_code, contribution.cefr_level)
        existing = seen.get(key)
        if existing is not None and existing != contribution:
            raise AppException(
                message="Conflicting payload for an immutable evidence contribution key",
                code="EVIDENCE_DUPLICATE_CONFLICT",
                status_code=409,
                details={"event_key": contribution.event_key},
            )
        seen[key] = contribution
    return list(seen.values())


def project_mastery(
    learner_id: uuid.UUID,
    skill_code: str,
    cefr_level: CEFRLevel,
    contributions: Sequence[EvidenceContribution],
) -> MasteryProjection:
    """Calculate Beta-Bernoulli mastery for one skill/level target.

    Duplicate/retried events are deduplicated by immutable event key; superseded
    and voided contributions are excluded. No evidence remains NOT_ASSESSED; the
    neutral prior mean is never shown as proficiency. Definitive mastery bands
    are withheld pending pilot validation of the OPEN evidence gates in 15 §4.
    """
    scoped = [
        c
        for c in active_contributions(contributions)
        if c.skill_code == skill_code and c.cefr_level == cefr_level
    ]
    succ = sum(c.weighted_success for c in scoped)
    fail = sum(c.weighted_failure for c in scoped)
    effective_evidence = sum(c.contribution_weight for c in scoped)
    alpha = PRIOR_ALPHA + succ
    beta = PRIOR_BETA + fail
    return MasteryProjection(
        learner_id=learner_id,
        skill_code=skill_code,
        cefr_level=cefr_level,
        alpha=alpha,
        beta=beta,
        mastery_mean=alpha / (alpha + beta),
        effective_evidence=effective_evidence,
        evidence_state=EvidenceState.NOT_ASSESSED if not scoped else EvidenceState.PROVISIONAL,
        mastery_band=None,
    )
