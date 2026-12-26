"""Exercise the transactional 0074 writer and rebuild persisted projections."""

import uuid

import pytest
from sqlalchemy import select, text

from app.core.exceptions import AppException
from app.modules.assessments.enums import CEFRLevel
from app.modules.learning.evidence_contracts import (
    EvidenceSource,
    ObjectiveOutcome,
    ObjectiveResponse,
)
from app.modules.learning.evidence_models import EvidenceContribution, EvidenceEvent
from app.modules.learning.evidence_persistence import persist_objective_evidence
from app.modules.learning.evidence_projection import rebuild_shadow_mastery_projections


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
        stimulus_id=uuid.uuid4(),
    )


@pytest.mark.asyncio
async def test_evidence_persistence_idempotent_on_retry(db_session):
    learner_id = uuid.uuid4()
    response = _make_response(learner_id, outcome=ObjectiveOutcome.CORRECT)
    key1 = await persist_objective_evidence(db_session, response)
    # Retry: same event key, must not duplicate
    key2 = await persist_objective_evidence(db_session, response)
    assert key1 == key2

    events = (await db_session.scalars(select(EvidenceEvent))).all()
    assert len(events) == 1

    contribs = (await db_session.scalars(select(EvidenceContribution))).all()
    assert len(contribs) == 1
    assert events[0].policy_snapshot == response.model_dump(mode="json")
    assert events[0].stimulus_id == contribs[0].stimulus_id == response.stimulus_id
    assert key1 == f"{response.attempt_item_id}:{response.policy_version}"


@pytest.mark.asyncio
async def test_incorrect_answer_persists_negative_evidence(db_session):
    learner_id = uuid.uuid4()
    response = _make_response(learner_id, outcome=ObjectiveOutcome.INCORRECT)
    await persist_objective_evidence(db_session, response)
    contribs = (await db_session.scalars(select(EvidenceContribution))).all()
    assert len(contribs) == 1
    # Incorrect: weighted_success == 0, weighted_failure > 0
    assert contribs[0].weighted_success == 0.0
    assert contribs[0].weighted_failure > 0.0


@pytest.mark.asyncio
async def test_unanswered_produces_no_contributions(db_session):
    learner_id = uuid.uuid4()
    response = _make_response(learner_id, outcome=ObjectiveOutcome.UNANSWERED)
    await persist_objective_evidence(db_session, response)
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
    await persist_objective_evidence(db_session, correct)
    await persist_objective_evidence(db_session, incorrect)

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
    await persist_objective_evidence(db_session, response)
    # Void the single contribution
    await db_session.execute(text("UPDATE evidence_contributions SET activation_state = 'voided'"))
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
    await persist_objective_evidence(db_session, correct)
    incorrect_key = await persist_objective_evidence(db_session, incorrect)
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


@pytest.mark.parametrize("change", ["parent", "mapping", "missing_child", "changed_child"])
async def test_conflicting_retry_is_rejected(db_session, change):
    response = _make_response(uuid.uuid4(), skill_weights={"a": 0.7, "b": 0.3})
    await persist_objective_evidence(db_session, response)
    if change == "parent":
        response = response.model_copy(update={"learner_id": uuid.uuid4()})
    elif change == "mapping":
        response = response.model_copy(update={"skill_weights": {"a": 0.7, "c": 0.3}})
    elif change == "missing_child":
        await db_session.execute(text("DELETE FROM evidence_contributions WHERE skill_code = 'b'"))
    else:
        await db_session.execute(text("UPDATE evidence_contributions SET weighted_success = 0"))
    with pytest.raises(AppException) as error:
        await persist_objective_evidence(db_session, response)
    assert (error.value.status_code, error.value.code) == (409, "EVIDENCE_DUPLICATE_CONFLICT")
    assert set(await db_session.scalars(select(EvidenceContribution.skill_code))) == (
        {"a"} if change == "missing_child" else {"a", "b"}
    )
