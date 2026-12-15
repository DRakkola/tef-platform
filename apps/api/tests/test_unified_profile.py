"""Cross-mode, eligibility, privacy and retry checks on isolated accounts."""

import datetime as dt
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.cli.speaking_library import install
from app.core.config import settings
from app.modules.learning.concepts import VERSION, Demonstration, lifecycle, verified_signals
from app.modules.learning.profile_models import Difficulty, Drill
from app.modules.learning.profile_sources import event, speaking_rows
from app.modules.learning.unified import consolidate, oral_priorities, performance, profile, project
from app.modules.speaking.enums import SpeakingEvaluatorType, SpeakingExamState
from app.modules.speaking.models import SpeakingEvaluation, SpeakingExam

root = "/api/v1/learning/profile"
now = dt.datetime.now(dt.UTC)


@pytest.fixture(autouse=True)
def active(monkeypatch):
    monkeypatch.setattr(settings, "LEARNING_PROFILE_MODE", "active")


def signal(day, kind="error", material=None, user=None):
    data = {
        "activity": str(day),
        "material": material or str(day),
        "area": "grammar",
        "independent": kind != "assisted",
        "outcome": kind,
        "quote": "Si j’aurais",
        "correction": "Si j’avais",
    }
    return event(
        user or uuid.uuid4(),
        uuid.uuid4(),
        "speaking",
        "concept",
        "si_imparfait",
        "free",
        now + dt.timedelta(days=day),
        data,
    )


def test_lifecycle_counts_only_real_opportunities():
    events = [
        signal(0),
        signal(1),
        signal(2, "assisted"),
        signal(3, "success"),
        signal(4, "success"),
        signal(6, "success"),
        signal(8, "success", "6"),
        signal(20, "success"),
        signal(21),
    ]
    assert [lifecycle(events[:i])[0] for i in range(1, 10)] == [
        "detected",
        "recurring",
        "practicing",
        "practicing",
        "improving",
        "provisional",
        "provisional",
        "retained",
        "reopened",
    ]
    assert lifecycle(events)[2]["successes"] == 4
    assert lifecycle(events)[2]["assisted"] == 1
    assert lifecycle([signal(4, "success")]) is None
    assert lifecycle([signal(1), signal(1)])[0] == "detected"


def test_difficulty_and_repeats():
    rows = [signal(i, "success", "x" if i < 2 else "y") for i in range(3)]
    for i, r in enumerate(rows):
        r.data.update(score=10 + i * 30, difficulty="lenient" if i == 2 else "standard")
    summary = performance(rows, now)[0]
    assert summary["previous"] is None and summary["observations"] == 1
    rows[2].data["difficulty"] = "standard"
    assert performance(rows, now)[0]["previous"] == 10


def test_exact_evidence():
    item = Demonstration(evidence=1, quote="Si j’avais", concept="si_imparfait", result="success")
    review = SimpleNamespace(demonstrations=[item])
    assert not verified_signals(review, {1: {"text": "Si j’aurais"}}, [])
    assert not verified_signals(review, {}, [])
    assert verified_signals(review, {1: {"text": "Si j’avais"}}, [])


@pytest.mark.asyncio
async def test_independent_bands_and_ownership(
    client, db_session, test_student, student_auth_headers
):
    uid = test_student.id
    db = db_session
    headers = student_auth_headers
    before = await client.get(root, headers=headers)
    assert before.status_code == 200, before.text
    assert all(m["current"] is None for m in before.json()["modalities"])
    assert (await client.get(root)).status_code in (401, 403)
    for mode, grade in [("reading", "B2"), ("speaking", "A2"), ("speaking", "B2")]:
        db.add(
            event(
                uid,
                uuid.uuid4(),
                mode,
                "band",
                "cefr",
                "",
                now + dt.timedelta(days=int(mode == "speaking" and grade == "B2")),
                {
                    "material": "test",
                    "source": "Épreuve",
                    "independent": True,
                    "path": "/progress",
                    "band": grade,
                },
            )
        )
    await db.commit()
    data = await profile(db, uid, now + dt.timedelta(days=91))
    assert [m["current"]["band"] if m["current"] else None for m in data["modalities"]] == [
        "B2",
        None,
        None,
        "A2",
    ]
    assert data["modalities"][3]["confidence"] == "stale"
    assert data["modalities"][3]["volume"] == 1
    body = {"date": "2024-02-01", "modality": "speaking", "nclc": 9}
    assert (await client.post(root + "/official", headers=headers, json=body)).status_code == 200
    assert (await client.get(root, headers=headers)).json()["modalities"][3]["current"][
        "band"
    ] == "A2"
    assert len((await client.get(root + "/history?limit=2", headers=headers)).json()) == 2
    assert (
        await client.post(root + "/drills/" + str(uuid.uuid4()) + "/complete", headers=headers)
    ).status_code == 404


@pytest.mark.asyncio
async def test_drill_transfer_and_retry(client, db_session, test_student, student_auth_headers):
    uid = test_student.id
    db = db_session
    db.add_all([signal(-3, user=uid), signal(-2, user=uid)])
    await db.flush()
    await consolidate(db, uid)
    await consolidate(db, uid)
    await db.commit()
    assert await db.scalar(select(func.count()).select_from(Difficulty)) == 1
    assert await db.scalar(select(func.count()).select_from(Drill)) == 1
    p = (await client.get(root, headers=student_auth_headers)).json()
    assert p["priorities"][0]["area"] == "grammar"
    url = root + "/drills/" + p["priorities"][0]["id"] + "/complete"
    for _ in range(2):
        resp = await client.post(url, headers=student_auth_headers)
        assert resp.status_code == 200 and not resp.json()["outcome"]
    db.add(signal(1, "success", user=uid))
    await db.flush()
    await consolidate(db, uid)
    await db.commit()
    assert (await db.scalar(select(Drill).where(Drill.completed_at.is_not(None)))).outcome[
        "result"
    ] == "success"
    assert (await oral_priorities(db, uid))[0]["correction"] == "Si j’avais"


@pytest.mark.asyncio
async def test_real_exam_projection_and_export(
    client, db_session, test_student, test_admin, student_auth_headers, speaking_pair
):
    db = db_session
    uid = test_student.id
    await install(db, test_admin, activate=True)
    await db.commit()
    resp = await client.post(
        "/api/v1/speaking/exams",
        headers=student_auth_headers,
        json={"request_key": "unified-profile"},
    )
    assert resp.status_code == 201, resp.text
    exam = await db.scalar(select(SpeakingExam).where(SpeakingExam.student_id == uid))
    exam.status = SpeakingExamState.EVALUATED
    exam.completed_at = now
    parts = []
    for sec in ("section_a", "section_b"):
        assert exam.voice_plan[sec]["profile_version"] == VERSION
        assert "priorities" not in exam.voice_plan[sec]
        ratings = {
            k: {"evidence": 1, "score": 58, "observation": "Exemple"}
            for k in [
                "grammar",
                "fluency",
                "task",
                "vocabulary",
                "pronunciation",
                "coherence",
                "interaction",
                "register",
                "inquiry" if sec == "section_a" else "persuasion",
            ]
        }
        parts.append(
            {
                "section": sec,
                "level": "B1",
                "ratings": ratings,
                "scenario_points": 99,
                "turns": [
                    {
                        "number": i,
                        "text": "Si j’aurais du temps, je vous raconterais mon projet de voyage avec mes amis à Montréal cet été pendant nos vacances.",
                        "uncertain": False,
                        "audio_reviewed": True,
                    }
                    for i in (1, 2)
                ],
                "corrections": [
                    {"quote": "Si j’aurais", "correction": "Si j’avais", "evidence": 1}
                ],
            }
        )
    ev = SpeakingEvaluation(
        session_id=exam.session_id,
        student_id=uid,
        exam_id=exam.id,
        evaluator_type=SpeakingEvaluatorType.AI,
        estimated_level="B1",
        evaluation_version="v2",
        evidence_snapshot={"sections": parts},
    )
    db.add(ev)
    await db.flush()
    exam.evaluation_id = ev.id
    await db.commit()
    for _ in range(2):
        await project(db, uid)
        await db.commit()
    p = await profile(db, uid)
    assert p["modalities"][-1]["current"]["band"] == "B1"
    assert len(p["modalities"][-1]["skills"]) == 10
    assert (await oral_priorities(db, uid))[0]["concept"] == "si_imparfait"
    assert (await client.get(root + "/difficulties", headers=student_auth_headers)).json()[0][
        "errors"
    ] == 1
    exp = await client.post("/api/v1/students/me/export", headers=student_auth_headers)
    assert exp.status_code == 200 and exp.json()["learning"]["learning_observations"]
    exam.voice_plan = {**exam.voice_plan, "mode": "section_a"}
    assert not any(s.kind == "band" for s in speaking_rows(uid, ev, exam))


@pytest.mark.asyncio
async def test_calibrated_modalities_and_worker_retry(db_session, test_student):
    from app.modules.assessments.enums import AttemptStatus
    from app.modules.assessments.models import Attempt, AttemptScore
    from app.modules.learning.journey_projection import project_student
    from app.modules.learning.journey_service import JourneyService
    from app.modules.learning.profile_models import Observation
    from tests.test_student_practice_simulations import seed_mock

    db = db_session
    uid = test_student.id
    assessment, v, _, _ = await seed_mock(db)
    a = Attempt(
        assessment_id=assessment.id,
        user_id=uid,
        status=AttemptStatus.SUBMITTED,
        started_at=now - dt.timedelta(seconds=120),
        expires_at=now,
        submitted_at=now,
        assessment_version_id=v.id,
    )
    db.add(a)
    await db.flush()
    db.add(
        AttemptScore(
            attempt_id=a.id,
            total_points=1,
            max_points=2,
            percentage=50,
            estimated_level="C1",
            modality_estimates={
                "reading": {"band": "B2", "calculation_version": "fixture-v1"},
                "listening": {"band": "A2", "calculation_version": "fixture-v1"},
            },
        )
    )
    await JourneyService.complete(db, uid, "assessment", a.id, assessment.id, "mixed")
    await db.commit()
    for _ in range(2):
        await project_student(db, uid)
        await db.commit()
    assert len(list(await db.scalars(select(Observation)))) == 2
    assert [v["current"]["band"] for v in (await profile(db, uid))["modalities"][:2]] == [
        "B2",
        "A2",
    ]


@pytest.mark.asyncio
async def test_writing_transfer_and_private_file_retry(
    db_session, client, test_student, monkeypatch
):
    from app.modules.learning.profile_models import Observation, PendingErasure, ProfileSnapshot
    from app.modules.students import learning_privacy
    from app.modules.writing.enums import CorrectionProviderType
    from app.modules.writing.models import WritingCorrection, WritingCorrectionItem
    from tests.test_learning_production import submitted

    db = db_session
    uid = test_student.id
    sub, _ = await submitted(client, db, test_student)
    c = WritingCorrection(
        submission_id=uuid.UUID(sub["id"]),
        provider=CorrectionProviderType.TEACHER,
        score=60,
        estimated_level="B1",
        comments="Exercice",
        grammar=60,
    )
    c.items = [
        WritingCorrectionItem(
            category="precision",
            original_text="mon projet",
            corrected_text="mon projet personnel",
            explanation="Précision",
        ),
        WritingCorrectionItem(
            category="accord",
            original_text="absent du texte",
            corrected_text="autre",
            explanation="Invalide",
        ),
    ]
    db.add(c)
    await db.commit()
    await project(db, uid)
    await db.commit()
    p = await profile(db, uid)
    assert p["assessed"] == 0 and p["modalities"][2]["skills"][0]["mastery"] == 60
    assert not p["modalities"][3]["skills"]
    assert len(list(await db.scalars(select(Difficulty)))) == 1
    assert (await oral_priorities(db, uid))[0]["source"] == "writing"
    await learning_privacy.erase(db, uid, now)
    await db.commit()
    for model in [Observation, Difficulty, Drill, ProfileSnapshot]:
        assert not await db.scalar(select(model.id))
    results = iter([False, True])
    monkeypatch.setattr(
        learning_privacy,
        "get_storage",
        lambda: SimpleNamespace(delete_file=lambda _key: next(results)),
    )
    await learning_privacy.purge_files(db)
    assert await db.scalar(select(PendingErasure.id))
    await learning_privacy.purge_files(db)
    assert not await db.scalar(select(PendingErasure.id))


def test_verified_assistance_never_counts_as_independent():
    uid = uuid.uuid4()
    turn = {"text": "Si j’avais", "number": 1, "assisted": True, "uncertain": True}
    cfg = {
        "id": "free1",
        "profile_version": VERSION,
        "difficulty": "standard",
        "version": 2,
        "coach": True,
        "priorities": [{"concept": "si_imparfait", "correction": "Si j’avais"}],
    }
    exam = SpeakingExam(
        id=uuid.uuid4(), student_id=uid, voice_plan={"mode": "free", "section_a": cfg}
    )
    ev = SpeakingEvaluation(
        id=uuid.uuid4(),
        student_id=uid,
        evaluator_type=SpeakingEvaluatorType.AI,
        evidence_snapshot={"sections": [{"section": "free", "turns": [turn]}]},
    )
    assert not list(speaking_rows(uid, ev, exam))
    turn["verified_assistance"] = True
    obs = list(speaking_rows(uid, ev, exam))
    assert len(obs) == 1 and obs[0].data["outcome"] == "assisted" and not obs[0].data["independent"]


def test_easier_material_and_conflicting_signals_do_not_resolve_a_difficulty():
    row = signal(0)
    row.data.update(level="B2", difficulty="standard")
    attempts = [signal(i, "success") for i in (2, 4, 6)]
    for a in attempts:
        a.data.update(level="B2", difficulty="lenient")
    assert lifecycle([row, *attempts])[2]["successes"] == 0
    conflicting = signal(0, "success")
    assert lifecycle([conflicting, row])[0] == "detected"
    item = Demonstration(
        evidence=1, concept="si_imparfait", quote="Si j’aurais une maison", result="success"
    )
    assert not verified_signals(
        SimpleNamespace(demonstrations=[item]),
        {1: {"text": item.quote}},
        [{"evidence": 1, "quote": "Si j’aurais", "correction": "Si j’avais"}],
    )


@pytest.mark.asyncio
async def test_exercise_updates_mastery_without_creating_a_level(
    client, db_session, test_student, student_auth_headers
):
    from app.modules.learning.journey_projection import project_student
    from tests.test_learning_journey import exercises

    db = db_session
    uid = test_student.id
    items = await exercises(db, 2)
    for i, ex in enumerate(items):
        r = await client.post(
            f"/api/v1/exercises/{ex.id}/attempts",
            headers=student_auth_headers,
            json={"selected_option_index": 1, "idempotency_key": f"profile-incorrect-{i}"},
        )
        assert r.status_code == 201, r.text
        await project_student(db, uid)
        await db.commit()
    p = (await client.get(root, headers=student_auth_headers)).json()
    assert p["assessed"] == 0
    assert p["modalities"][0]["skills"][0]["mastery"] == 0
    assert p["priorities"][0]["name"] == "Lecture ciblée"
    d = await db.scalar(select(Difficulty))
    assert d.state == "recurring" and d.data["correction"] == "Oui"
    assert d.data["quote"] == "Non"
