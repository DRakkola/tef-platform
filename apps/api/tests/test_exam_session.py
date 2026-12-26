"""Deterministic UTC boundary and HTTP bypass checks."""

import datetime as dt
import itertools
from collections import Counter
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.exceptions import AppException
from app.modules.assessments import template_service, timing
from app.modules.assessments.enums import AssessmentType
from app.modules.assessments.models import Assessment, AttemptScore
from app.modules.assessments.seed import seed_demo_assessments
from app.modules.learning.exam_session import ExamSessionService as Clock
from app.modules.learning.exam_session import recover_elapsed
from tests.test_form_assembly import item, unit

T = dt.datetime(2030, 1, 1, tzinfo=dt.UTC)
EVENT = {
    "event_id": "a",
    "preview_ms": 100,
    "audio_duration_ms": 500,
    "response_ms": 1000,
    "transition_gap_ms": 400,
    "timing_basis": "SOURCE",
}


async def test_ordered_session_recovers_without_first_sync(db_session, test_student, monkeypatch):
    from app.modules.learning.journey_models import SimulationRun

    now = T
    monkeypatch.setattr(timing, "now_utc", lambda: now)
    run = SimulationRun(
        user_id=test_student.id,
        request_id=uuid4(),
        reservation_deadline=T + dt.timedelta(hours=3),
        timing_snapshot=session(["CO", "EE"]).data,
    )
    db_session.add(run)
    await db_session.commit()
    now += dt.timedelta(milliseconds=200)
    assert await recover_elapsed(db_session) == 1
    await db_session.refresh(run)
    assert run.next_transition_at.replace(tzinfo=dt.UTC) == T + dt.timedelta(milliseconds=600)
    assert await recover_elapsed(db_session) == 0
    now = T + dt.timedelta(hours=2)
    assert await recover_elapsed(db_session) == 1
    await db_session.refresh(run)
    assert run.closed_at.replace(tzinfo=dt.UTC) == T + dt.timedelta(seconds=6000)
    assert run.next_transition_at is None
    assert (
        run.timing_snapshot["timeline"]["CO:a:audio:expired"]
        == (T + dt.timedelta(milliseconds=600)).isoformat()
    )
    assert await recover_elapsed(db_session) == 0


async def test_unattended_oral_excludes_prep_and_queues_once(
    speaking_pair, client, student_auth_headers, db_session, monkeypatch
):
    from uuid import UUID

    from app.modules.learning.journey_models import ProductionFeedbackJob
    from app.modules.speaking.models import SpeakingExam

    now = T
    monkeypatch.setattr(timing, "now_utc", lambda: now)
    root = "/api/v1/speaking/exams"
    key = (await client.post(root, json={"level": "B2"}, headers=student_auth_headers)).json()["id"]
    assert (
        await client.post(f"{root}/{key}/start", headers=student_auth_headers)
    ).status_code == 200
    monkeypatch.setattr(timing, "PRACTICE_PREP", 999)
    now = T + dt.timedelta(seconds=300)
    assert await recover_elapsed(db_session) == 1
    assert await recover_elapsed(db_session) == 0
    now += dt.timedelta(seconds=60)
    assert await recover_elapsed(db_session) == 1
    now += dt.timedelta(seconds=700)
    assert await recover_elapsed(db_session) == 1
    assert await recover_elapsed(db_session) == 0
    exam = await db_session.get(SpeakingExam, UUID(key), populate_existing=True)
    assert exam.completed_at.replace(tzinfo=dt.UTC) == T + dt.timedelta(seconds=960)
    assert (
        await db_session.scalars(select(ProductionFeedbackJob))
    ).one().entity_id == exam.session_id


async def test_recovery_rolls_back_one_failure_and_continues(db_session, test_student, monkeypatch):
    from app.modules.learning import simulations
    from app.modules.learning.journey_models import SimulationRun

    monkeypatch.setattr(timing, "now_utc", lambda: T + dt.timedelta(hours=2))
    ids = sorted([uuid4(), uuid4()])
    for key in ids:
        db_session.add(
            SimulationRun(
                id=key,
                user_id=test_student.id,
                request_id=uuid4(),
                reservation_deadline=T + dt.timedelta(hours=3),
                timing_snapshot=session(["CE"]).data,
            )
        )
    await db_session.commit()
    view = simulations.view_run

    async def interrupt_first(db, run):
        result = await view(db, run)
        if run.id == ids[0]:
            raise RuntimeError("injected failure after finalization")
        return result

    with monkeypatch.context() as fault:
        fault.setattr(simulations, "view_run", interrupt_first)
        with pytest.raises(ExceptionGroup) as caught:
            await recover_elapsed(db_session)
        assert len(caught.value.exceptions) == 1
        assert str(caught.value.exceptions[0]) == "injected failure after finalization"
    first, second = (
        await db_session.scalars(select(SimulationRun).order_by(SimulationRun.id))
    ).all()
    assert first.closed_at is None and second.closed_at is not None
    assert await recover_elapsed(db_session) == 1
    assert await recover_elapsed(db_session) == 0


def test_practice_schedules_first_oral_boundary():
    grant = T + dt.timedelta(hours=1)
    run = SimpleNamespace(
        timing_snapshot=Clock.practice({"speaking": (None, None, None, 900)}, grant, T),
        reservation_deadline=grant,
        closed_at=None,
    )
    clock = Clock(run)
    clock.start("speaking", T)
    assert run.next_transition_at == T + dt.timedelta(seconds=300)
    assert clock.projection(T)["exam_time_remaining_seconds"] == 900
    clock.close("abandoned", T + dt.timedelta(seconds=5))
    assert clock.projection(T + dt.timedelta(seconds=10))["phase_expires_at"] is None


def session(sections, events=None):
    grant = T + dt.timedelta(hours=3)
    plan = Clock.plan(set(sections), events or [EVENT], allowance=90, grant=grant, now=T)
    return Clock(SimpleNamespace(timing_snapshot=plan, reservation_deadline=grant, closed_at=None))


@pytest.mark.parametrize(
    "sections",
    [c for n in range(1, 5) for c in itertools.combinations(("CE", "CO", "EE", "EO"), n)],
)
def test_canonical_deadlines_and_delayed_recovery(sections):
    clock = session(reversed(sections))
    durations = {"CE": 3600, "CO": 2400, "EE_A": 1500, "EE_B": 2100, "EO_A": 300, "EO_B": 600}
    assert sum(durations.values()) == 10500
    expected = {k: v for k, v in durations.items() if k[:2] in sections}
    assert clock.data["parts"] == expected
    clock.sync(T)
    assert clock.projection(T)["exam_time_remaining_seconds"] == sum(expected.values())
    clock.sync(clock.hard + dt.timedelta(days=1))
    cursor = T
    assert list(clock.windows) == list(expected)
    for k, v in expected.items():
        assert clock.windows[k]["start"] == cursor.isoformat()
        cursor += dt.timedelta(seconds=v)
        assert clock.windows[k]["end"] == cursor.isoformat()
    assert clock.run.closed_at == cursor
    assert clock.hard == cursor + dt.timedelta(seconds=90)


def test_order_duplicate_and_no_transfer(monkeypatch):
    clock = session(["EE", "EO"])
    monkeypatch.setitem(timing.DURATIONS, "EE_B", 1)
    with pytest.raises(AppException):
        clock.submit("EE_B", T)
    instant = T + dt.timedelta(seconds=12)
    clock.submit("EE_A", instant)
    replay = Clock(clock.run)
    replay.submit("EE_A", instant + dt.timedelta(seconds=3))
    expiry = instant + dt.timedelta(seconds=2100)
    assert replay.windows["EE_B"]["deadline"] == expiry.isoformat()
    with pytest.raises(AppException):
        replay.submit("EE_B", expiry)
    assert replay.windows["EO_A"]["start"] == expiry.isoformat()
    assert replay.windows["EE_B"]["outcome"] == "expired"
    with pytest.raises(AppException):
        Clock.plan({"EE"}, [], allowance=60, grant=T + dt.timedelta(seconds=1501), now=T)


def test_phase_reconnect_no_replay_or_backtracking():
    clock = session(["CO"], [EVENT, EVENT, dict(EVENT, event_id="b")])
    clock.sync(T)
    assert clock.phase(T)[1] == "preview"
    with pytest.raises(AppException):
        clock.authorize(T, "a")
    audio = T + dt.timedelta(milliseconds=100)
    response = audio + dt.timedelta(milliseconds=500)
    assert clock.authorize(audio, "a", audio=True) == response
    clock = Clock(clock.run)
    with pytest.raises(AppException):
        clock.authorize(audio, "a", audio=True)
    assert clock.authorize(response, "a") == response + dt.timedelta(seconds=1)
    with pytest.raises(AppException):
        clock.authorize(response + dt.timedelta(seconds=1), "a")
    assert clock.phase(T + dt.timedelta(seconds=2))[0]["event_id"] == "b"
    with pytest.raises(AppException):
        clock.authorize(T + dt.timedelta(milliseconds=2700), "a")
    for bad in [
        dict(EVENT, timing_basis="UNKNOWN"),
        dict(EVENT, transition_gap_ms=-1),
        dict(EVENT, preview_ms=1.5),
    ]:
        with pytest.raises(AppException):
            session(["CO"], [bad])


async def test_publish_and_freeze_same_millisecond_budget(monkeypatch):
    g, h = uuid4(), uuid4()
    pool = [
        unit(item(1, category="CO2", group_version=g), item(2, category="CO2", group_version=g)),
        unit(item(3, category="CO2", group_version=h)),
    ]
    events = {g: [EVENT], h: [dict(EVENT, event_id="b", audio_duration_ms=2396500)]}

    async def candidates(*args):
        return pool

    async def playback(*args):
        return events

    async def history(*args):
        return set(), Counter()

    monkeypatch.setattr(template_service, "pool_for", candidates)
    monkeypatch.setattr(template_service, "playback_pool", playback)
    monkeypatch.setattr(template_service, "exposures", history)
    row = SimpleNamespace(
        id=uuid4(),
        version=1,
        template_config={"cells": [{"section": "CO", "count": 3}]},
        assessment_type=AssessmentType.LISTENING,
        cefr_calibration=None,
        duration_seconds=2400,
        navigation_policy="free",
        scoring_policy="standard_points",
    )
    await template_service.check_readiness(None, row)
    form = await template_service.freeze_form(None, row, row, uuid4())
    assert len(form["playback_events"]) == 2
    events[h][0]["transition_gap_ms"] += 1
    with pytest.raises(AppException) as error:
        await template_service.check_readiness(None, row)
    assert error.value.code == "CO_SCHEDULE_INVALID"
    with pytest.raises(AppException) as error:
        await template_service.freeze_form(None, row, row, uuid4())
    assert error.value.code == "CO_SCHEDULE_INVALID"


@pytest.mark.parametrize("worker", [True, False])
async def test_exact_boundary_http_and_recovery(
    client, student_auth_headers, db_session, monkeypatch, worker
):
    await seed_demo_assessments(db_session)
    row = await db_session.scalar(
        select(Assessment).where(Assessment.assessment_type == AssessmentType.READING)
    )
    headers = student_auth_headers
    now = dt.datetime.now(dt.UTC)
    monkeypatch.setattr(timing, "now_utc", lambda: now)
    path = f"/api/v1/assessments/{row.id}"
    detail = (await client.get(path, headers=headers)).json()
    question = detail["sections"][0]["questions"][0]
    start = (await client.post(path + "/attempts", headers=headers)).json()
    base = f"/api/v1/attempts/{start['id']}"
    expiry = dt.datetime.fromisoformat(start["expires_at"])
    row.duration_seconds = 1
    await db_session.commit()
    now = expiry - dt.timedelta(microseconds=1)
    state = (await client.get(base + "/state", headers=headers)).json()
    assert state["remaining_seconds"] == 1 and state["timing_profile"] == "practice-countdown-v1"
    now = expiry
    if worker:
        assert await recover_elapsed(db_session) == 1
        assert await recover_elapsed(db_session) == 0
    else:
        late = await client.put(
            base + "/answers/" + question["id"],
            json={
                "selected_option_id": question["options"][0]["id"],
                "client_timestamp": T.isoformat(),
            },
            headers=headers,
        )
        assert late.json()["error"]["code"] == "ATTEMPT_EXPIRED", late.text
        invalid = await client.post(
            base + "/navigation", headers=headers, json={"question_index": 0}
        )
        assert invalid.status_code == 409
    for _ in range(2):
        state = (await client.get(base + "/state", headers=headers)).json()
        assert state["status"] == "expired" and state["answers"] == {}
    assert len((await db_session.scalars(select(AttemptScore))).all()) == 1


async def test_oral_reconnect_across_prep(speaking_pair, client, student_auth_headers, monkeypatch):
    headers = student_auth_headers
    now = dt.datetime.now(dt.UTC)
    monkeypatch.setattr(timing, "now_utc", lambda: now)
    root = "/api/v1/speaking/exams"
    key = (await client.post(root, json={"level": "B2"}, headers=headers)).json()["id"]
    path = f"{root}/{key}"
    assert (await client.post(path + "/start", headers=headers)).status_code == 200
    monkeypatch.setattr(timing, "PRACTICE_PREP", 1000)
    now += dt.timedelta(seconds=422)
    state = (await client.get(path + "/state", headers=headers)).json()
    assert state["timing_profile"] == "oral-practice-v1"
    assert state["remaining_section_seconds"] == 538
    now += dt.timedelta(seconds=538)
    for _ in range(2):
        state = (await client.get(path + "/state", headers=headers)).json()
        assert state["status"] == "evaluating" and not state["can_submit_turn"]


async def test_fixed_form_uses_pinned_audio_and_rejects_before_charge(db_session, test_student):
    from app.modules.admin.models import AssessmentVersion
    from app.modules.assessments.bank_models import (
        QuestionBankRevision,
        QuestionGroup,
        QuestionGroupVersion,
    )
    from app.modules.assessments.models import Attempt
    from app.modules.assessments.playback_schedule import fixed_schedule
    from app.modules.assessments.service import AssessmentService
    from app.modules.billing.learning_access_models import LearningUsage
    from tests.test_student_practice_simulations import seed_mock

    db = db_session
    group = QuestionGroup(title="Radio", modality="listening")
    db.add(group)
    await db.flush()
    event = dict(
        EVENT, audio_target={"stimulus": {"id": "source", "revision": 3}, "block_id": "sound"}
    )
    del event["audio_duration_ms"]
    version = QuestionGroupVersion(
        group_id=group.id,
        version=1,
        snapshot_payload={
            "presentation": {"playback_events": [event]},
            "stimuli": [
                {
                    "snapshot": {
                        "external_id": "source",
                        "source_revision": 3,
                        "content_blocks": [
                            {
                                "type": "audio",
                                "block_id": "sound",
                                "asset": {"id": "radio", "revision": 2},
                            }
                        ],
                    }
                }
            ],
        },
    )
    db.add(version)
    for revision, ms in [(1, 100), (2, 118501)]:
        db.add(
            QuestionBankRevision(
                entity_kind="assets",
                external_id="radio",
                source_revision=revision,
                target_id=uuid4(),
                content_hash="a" * 64,
                canonical_payload={"record": {"duration_ms": ms}},
            )
        )
    await db.flush()
    assessment, *_ = await seed_mock(db)
    published = await db.scalar(
        select(AssessmentVersion).where(AssessmentVersion.assessment_id == assessment.id)
    )
    sections = [
        dict(
            s,
            questions=[dict(q, question_group_version_id=str(version.id)) for q in s["questions"]],
        )
        for s in published.sections_snapshot
    ]
    published.sections_snapshot = sections
    await db.commit()
    events = await fixed_schedule(db, sections, 121)
    assert len(events) == 1 and events[0]["audio_duration_ms"] == 118501
    with pytest.raises(AppException) as error:
        await AssessmentService.create_attempt(db, assessment.id, test_student.id)
    assert error.value.code == "CO_SCHEDULE_INVALID"
    assert await db.scalar(select(Attempt.id)) is None
    assert await db.scalar(select(LearningUsage.id)) is None

    # A short segment cannot mask a missing asset revision or exceed its real length.
    from copy import deepcopy

    for revision, start, end in [(3, 0, 10), (2, -1, 1), (2, 118500, 118502)]:
        payload = deepcopy(version.snapshot_payload)
        block = payload["stimuli"][0]["snapshot"]["content_blocks"][0]
        block["asset"]["revision"] = revision
        block["segment"] = {"start_ms": start, "end_ms": end}
        pinned = QuestionGroupVersion(
            group_id=group.id, version=version.version + 1, snapshot_payload=payload
        )
        db.add(pinned)
        await db.flush()
        with pytest.raises(AppException) as invalid:
            await fixed_schedule(
                db, [{"questions": [{"question_group_version_id": str(pinned.id)}]}], 121
            )
        assert invalid.value.code == "CO_SCHEDULE_INVALID"
        version = pinned


async def test_persisted_phase_sync_does_not_grant_client_time(
    db_session, test_student, student_auth_headers, client, monkeypatch
):
    from app.modules.learning.journey_models import SimulationRun

    now = T
    monkeypatch.setattr(timing, "now_utc", lambda: now)
    run = SimulationRun(
        user_id=test_student.id,
        request_id=uuid4(),
        reservation_deadline=T + dt.timedelta(hours=3),
        timing_snapshot=session(["CO", "EE"]).data,
    )
    db_session.add(run)
    await db_session.commit()
    url = f"/api/v1/exam-sessions/{run.id}"
    headers = student_auth_headers
    first = (await client.get(url + "/state", headers=headers)).json()["timing"]
    assert first["phase"] == "preview"
    now += dt.timedelta(milliseconds=101)
    for _ in range(2):
        state = (
            await client.post(
                url + "/sync", headers=headers, json={"next": "EE_B", "phase": "response"}
            )
        ).json()["timing"]
        assert state["phase"] == "audio" and state["deadlines"] == first["deadlines"]
        assert dt.datetime.fromisoformat(state["phase_expires_at"]) == T + dt.timedelta(
            milliseconds=600
        )
    now = T + dt.timedelta(seconds=3900)
    state = (await client.get(url + "/state", headers=headers)).json()["timing"]
    assert list(state["deadlines"]) == ["EE_B"]
    assert state["exam_time_remaining_seconds"] == 2100
    await db_session.commit()
    await db_session.refresh(run)
    assert run.next_transition_at.replace(tzinfo=dt.UTC) == T + dt.timedelta(seconds=6000)
    now += dt.timedelta(seconds=2100)
    assert await recover_elapsed(db_session) == 1
    assert await recover_elapsed(db_session) == 0
    final = (await client.post(url + "/sync", headers=headers)).json()
    assert final["closed"] and final["timing"]["outcome"] == "completed"


async def test_practice_submit_routes_once_and_closes(
    db_session, client, test_student, student_auth_headers, monkeypatch
):
    from app.modules.assessments.service import AssessmentService
    from app.modules.learning.journey_models import SimulationPart, SimulationRun

    await seed_demo_assessments(db_session)
    assessment = await db_session.scalar(
        select(Assessment).where(Assessment.assessment_type == AssessmentType.READING)
    )
    now = dt.datetime.now(dt.UTC)
    monkeypatch.setattr(timing, "now_utc", lambda: now)
    attempt = await AssessmentService.create_attempt(db_session, assessment.id, test_student.id)
    grant = now + dt.timedelta(days=1)
    content = {"comprehension": (assessment.id, 1, None, assessment.duration_seconds)}
    run = SimulationRun(
        user_id=test_student.id,
        request_id=uuid4(),
        reservation_deadline=grant,
        timing_snapshot=Clock.practice(content, grant, now),
    )
    Clock(run).start("comprehension", now)
    db_session.add(run)
    await db_session.flush()
    db_session.add(
        SimulationPart(
            simulation_id=run.id,
            kind="comprehension",
            activity_id=attempt.id,
            usage_reference=str(uuid4()),
        )
    )
    await db_session.commit()
    url = f"/api/v1/exam-sessions/{run.id}"
    for _ in range(2):
        result = await client.post(
            url + "/parts/comprehension/submit", headers=student_auth_headers
        )
        assert result.status_code == 200, result.text
        assert result.json()["timing"]["outcome"] == "completed"
        assert result.json()["timing"]["exam_time_remaining_seconds"] == 0
        await db_session.commit()
        now += dt.timedelta(seconds=12)
    timeline = await client.get(url + "/timeline", headers=student_auth_headers)
    assert [event["key"] for event in timeline.json()["items"]].count(
        "comprehension:submitted"
    ) == 1
    assert len((await db_session.scalars(select(AttemptScore))).all()) == 1
