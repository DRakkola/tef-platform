"""Integration tests for G1 evidence persistence (Alembic 0074 tables).

Covers:
- Persistence of evidence events and contributions via the same
  idempotency SQL used by ``process_assessment_submission``.
- Retry/idempotency: duplicate event insert is a no-op; duplicate
  contribution insert is a no-op.
- Shadow mastery projection rebuild from persisted evidence, with
  correct/incorrect/unanswered handling.
"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select, text

from app.modules.assessments.enums import CEFRLevel
from app.modules.learning.evidence_models import EvidenceContribution, EvidenceEvent
from app.modules.learning.evidence_projection import rebuild_shadow_mastery_projections
from app.modules.learning.evidence_contracts import (
    EvidenceSource,
    ObjectiveOutcome,
    ObjectiveResponse,
    build_objective_evidence,
)


def _make_response(learner_id, outcome=ObjectiveOutcome.CORRECT, skill_weights=None):
    """Build a minimal ObjectiveResponse for testing."""
    skill_weights = skill_weights if skill_weights is not None else {"skill-1": 1.0}
    return ObjectiveResponse(
        attempt_item_id=uuid.uuid4(),
        activity_attempt_id=uuid.uuid4(),
        question_version_id=uuid.uuid4(),
        learner_id=learner_id,
        target_cefr=CEFRLevel.B2,
        source=EvidenceSource.FOCUSED_DRILL,
        outcome=outcome,
        skill_weights=skill_weights,
        exposure_index=1,
    )


async def _persist_event(db_session, response) -> str:
    """Persist one evidence event + contributions using the same SQL as
    process_assessment_submission (idempotent via ON CONFLICT)."""
    evidence_event = build_objective_evidence(response)
    await db_session.execute(
        text(
            """
            INSERT INTO evidence_events (
                id, learner_id, source, outcome, status, event_key,
                policy_version, source_factor, item_quality_factor,
                exposure_factor, observation_weight, created_at,
                stimulus_id, question_version_id, activity_attempt_id,
                policy_snapshot
            ) VALUES (
                :id, :learner_id, :source, :outcome, :status, :event_key,
                :policy_version, :source_factor, :item_quality_factor,
                :exposure_factor, :observation_weight, :created_at,
                :stimulus_id, :question_version_id, :activity_attempt_id,
                :policy_snapshot
            ) ON CONFLICT (event_key) DO NOTHING
            """
        ),
        {
            "id": str(uuid.uuid4()),
            "learner_id": str(evidence_event.learner_id),
            "source": evidence_event.source,
            "outcome": evidence_event.outcome,
            "status": evidence_event.status.value,
            "event_key": evidence_event.event_key,
            "policy_version": evidence_event.policy_version,
            "source_factor": evidence_event.source_factor,
            "item_quality_factor": evidence_event.item_quality_factor,
            "exposure_factor": evidence_event.exposure_factor,
            "observation_weight": evidence_event.observation_weight,
            "created_at": datetime.now(UTC),
            "stimulus_id": None,
            "question_version_id": None,
            "activity_attempt_id": None,
            "policy_snapshot": {"policy_version": evidence_event.policy_version},
        },
    )
    # Fetch the event id by event_key
    row = await db_session.execute(
        text("SELECT id FROM evidence_events WHERE event_key = :event_key"),
        {"event_key": evidence_event.event_key},
    )
    event_id = row.scalar_one_or_none()
    # Persist contributions
    for contrib in evidence_event.contributions:
        await db_session.execute(
            text(
                """
                INSERT INTO evidence_contributions (
                    id, event_id, skill_code, cefr_level, skill_weight,
                    observation_weight, contribution_weight, outcome,
                    weighted_success, weighted_failure, activation_state,
                    event_key, stimulus_id
                ) VALUES (
                    :id, :event_id, :skill_code, :cefr_level, :skill_weight,
                    :observation_weight, :contribution_weight, :outcome,
                    :weighted_success, :weighted_failure, :activation_state,
                    :event_key, :stimulus_id
                ) ON CONFLICT (event_id, skill_code, cefr_level) DO NOTHING
                """
            ),
            {
                "id": str(uuid.uuid4()),
                "event_id": str(event_id),
                "skill_code": contrib.skill_code,
                "cefr_level": contrib.cefr_level,
                "skill_weight": contrib.skill_weight,
                "observation_weight": contrib.observation_weight,
                "contribution_weight": contrib.contribution_weight,
                "outcome": contrib.outcome,
                "weighted_success": contrib.weighted_success,
                "weighted_failure": contrib.weighted_failure,
                "activation_state": contrib.activation_state.value,
                "event_key": contrib.event_key,
                "stimulus_id": None,
            },
        )
    return evidence_event.event_key


@pytest.mark.asyncio
async def test_evidence_persistence_idempotent_on_retry(db_session):
    learner_id = uuid.uuid4()
    response = _make_response(learner_id, outcome=ObjectiveOutcome.CORRECT)
    key1 = await _persist_event(db_session, response)
    # Retry: same event key, must not duplicate
    key2 = await _persist_event(db_session, response)
    assert key1 == key2

    events = (await db_session.scalars(select(EvidenceEvent))).all()
    assert len(events) == 1

    contribs = (await db_session.scalars(select(EvidenceContribution))).all()
    assert len(contribs) == 1


@pytest.mark.asyncio
async def test_incorrect_answer_persists_negative_evidence(db_session):
    learner_id = uuid.uuid4()
    response = _make_response(learner_id, outcome=ObjectiveOutcome.INCORRECT)
    await _persist_event(db_session, response)
    contribs = (await db_session.scalars(select(EvidenceContribution))).all()
    assert len(contribs) == 1
    # Incorrect: weighted_success == 0, weighted_failure > 0
    assert contribs[0].weighted_success == 0.0
    assert contribs[0].weighted_failure > 0.0


@pytest.mark.asyncio
async def test_unanswered_produces_no_contributions(db_session):
    learner_id = uuid.uuid4()
    response = _make_response(learner_id, outcome=ObjectiveOutcome.UNANSWERED)
    await _persist_event(db_session, response)
    events = (await db_session.scalars(select(EvidenceEvent))).all()
    assert len(events) == 1
    # UNANSWERED -> BEHAVIOR_ONLY, no contributions
    assert events[0].status == "behavior_only"
    contribs = (await db_session.scalars(select(EvidenceContribution))).all()
    assert len(contribs) == 0


@pytest.mark.asyncio
async def test_shadow_projection_rebuild_deterministic(db_session):
    learner_id = uuid.uuid4()
    correct = _make_response(learner_id, outcome=ObjectiveOutcome.CORRECT)
    incorrect = _make_response(learner_id, outcome=ObjectiveOutcome.INCORRECT)
    await _persist_event(db_session, correct)
    await _persist_event(db_session, incorrect)

    projections1 = await rebuild_shadow_mastery_projections(db_session)
    projections2 = await rebuild_shadow_mastery_projections(db_session)

    assert len(projections1) == 1
    assert projections1 == projections2  # deterministic

    p = projections1[0]
    # Prior Beta(1,1): alpha=1, beta=1, mean=0.5 (no evidence).
    # Posterior: correct contributes succ=0.75 (weighted_success=0.75),
    # incorrect contributes fail=0.75 (weighted_failure=0.75); both have
    # contribution_weight=0.75 (FOCUSED_DRILL 0.75 * exposure 1.0 * skill 1.0).
    # alpha=1+0.75=1.75, beta=1+0.75=1.75, mean=0.5,
    # effective_evidence=0.75+0.75=1.5 (sum of contribution weights).
    assert p.alpha == pytest.approx(1.75)
    assert p.beta == pytest.approx(1.75)
    assert p.mastery_mean == pytest.approx(0.5)
    assert p.effective_evidence == pytest.approx(1.5)
    assert p.evidence_state.value == "PROVISIONAL"


@pytest.mark.asyncio
async def test_voided_contribution_yields_not_assessed(db_session):
    learner_id = uuid.uuid4()
    response = _make_response(learner_id, outcome=ObjectiveOutcome.CORRECT)
    await _persist_event(db_session, response)
    # Void the single contribution
    await db_session.execute(
        text("UPDATE evidence_contributions SET activation_state = 'voided'")
    )
    projections = await rebuild_shadow_mastery_projections(db_session)
    # The (learner, skill, cefr) group now has no active contributions.
    assert len(projections) == 1
    assert projections[0].evidence_state.value == "NOT_ASSESSED"
    assert projections[0].effective_evidence == 0.0
    # NOT_ASSESSED is distinct from a numeric zero: neutral prior only
    # (alpha=1, beta=1, mean=0.5).
    assert projections[0].alpha == pytest.approx(1.0)
    assert projections[0].beta == pytest.approx(1.0)
    assert projections[0].mastery_mean == pytest.approx(0.5)


@pytest.mark.asyncio
async def test_superseded_contribution_is_excluded(db_session):
    learner_id = uuid.uuid4()
    correct = _make_response(learner_id, outcome=ObjectiveOutcome.CORRECT)
    incorrect = _make_response(learner_id, outcome=ObjectiveOutcome.INCORRECT)
    await _persist_event(db_session, correct)
    incorrect_key = await _persist_event(db_session, incorrect)
    # Supersede only the incorrect event's contribution (same event key).
    await db_session.execute(
        text(
            "UPDATE evidence_contributions SET activation_state = 'superseded' "
            "WHERE event_key = :event_key"
        ),
        {"event_key": incorrect_key},
    )
    projections = await rebuild_shadow_mastery_projections(db_session)
    assert len(projections) == 1
    p = projections[0]
    # Only the correct contribution (contribution_weight=0.75) remains active.
    assert p.alpha == pytest.approx(1.75)  # 1 + 0.75 success
    assert p.beta == pytest.approx(1.0)  # no failures
    assert p.mastery_mean == pytest.approx(1.75 / 2.75)
    assert p.effective_evidence == pytest.approx(0.75)
    assert p.evidence_state.value == "PROVISIONAL"


@pytest.mark.asyncio
async def test_shadow_projection_rebuild_no_evidence(db_session):
    projections = await rebuild_shadow_mastery_projections(db_session)
    assert projections == []
