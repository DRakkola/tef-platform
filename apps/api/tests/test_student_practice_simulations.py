"""Student practice and simulation invariants across the public API."""

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.modules.admin.models import AssessmentVersion
from app.modules.admin.speaking_scenario_models import SpeakingScenario
from app.modules.assessments.cefr_calibration import calibrated_modalities
from app.modules.assessments.enums import AssessmentType
from app.modules.assessments.models import Assessment
from app.modules.billing.credits_service import CreditsService
from app.modules.billing.enums import CreditGrantType
from app.modules.billing.learning_access_models import LearningUsage
from app.modules.learning import simulations
from app.modules.learning.journey_models import SimulationRun
from app.modules.writing.enums import WritingTaskType
from app.modules.writing.models import WritingTask
from tests.test_assessment_management import auth
from tests.test_learning_journey import exercises


@pytest.mark.asyncio
async def test_library_and_quick_round_share_saved_practice(client, db_session, test_student):
    await exercises(db_session, 4)
    headers = auth(test_student)
    library = await client.get(
        "/api/v1/practice/catalog",
        params={
            "q": "Lecture ciblée",
            "modality": "reading",
            "level": "B1",
            "page": 2,
            "page_size": 2,
        },
        headers=headers,
    )
    assert library.status_code == 200, library.text
    page = library.json()
    assert page["total"] == 4 and len(page["items"]) == 2
    assert "prompt" not in page["items"][0]
    skill = page["items"][0]["skills"][0]
    facets = await client.get(
        "/api/v1/practice/catalog/skills", params={"q": skill["name"]}, headers=headers
    )
    assert facets.json()["items"] == [skill]

    standard = await client.post(
        "/api/v1/practice-sessions", json={"request_key": "standard"}, headers=headers
    )
    quick = await client.post(
        "/api/v1/practice-sessions/quick", json={"request_key": "quick"}, headers=headers
    )
    assert quick.status_code == 201, quick.text
    data = quick.json()
    assert data["mode"] == "quick" and data["total_questions"] == 3
    assert standard.json()["id"] != data["id"]
    assert await db_session.scalar(select(func.count()).select_from(LearningUsage)) == 0
    resume = await client.post(
        "/api/v1/practice-sessions/quick", json={"request_key": "resume"}, headers=headers
    )
    assert resume.json()["id"] == data["id"]

    item = data["items"][0]
    path = f"/api/v1/practice-sessions/{data['id']}/answers"
    for _ in range(2):
        result = await client.post(
            path, json={"item_id": item["id"], "selected_option_index": 0}, headers=headers
        )
        assert result.status_code == 200, result.text
        assert result.json()["answered_count"] == 1
    assert await db_session.scalar(select(func.count()).select_from(LearningUsage)) == 1
    assert (await client.get("/api/v1/practice-sessions/quick", headers=headers)).json()[
        "answered_count"
    ] == 1
    for item in data["items"][1:]:
        answer = await client.post(
            path, json={"item_id": item["id"], "selected_option_index": 0}, headers=headers
        )
        assert answer.status_code == 200, answer.text
    late_retry = await client.post(
        "/api/v1/practice-sessions/quick", json={"request_key": "resume"}, headers=headers
    )
    assert late_retry.json()["id"] == data["id"]
    assert late_retry.json()["status"] == "completed"


async def seed_mock(db):
    assessment = Assessment(
        title="Lecture + écoute",
        assessment_type=AssessmentType.MIXED,
        duration_seconds=120,
        is_published=True,
        version=1,
    )
    db.add(assessment)
    await db.flush()
    reading, listening = str(uuid.uuid4()), str(uuid.uuid4())
    bands = {
        "version": "fixture-v1",
        "modalities": {
            "reading": {"question_ids": [reading], "thresholds": {"A2": 0, "B2": 70}},
            "listening": {"question_ids": [listening], "thresholds": {"A2": 0, "B2": 70}},
        },
    }
    version = AssessmentVersion(
        assessment_id=assessment.id,
        version=1,
        title=assessment.title,
        assessment_type="mixed",
        duration_seconds=120,
        navigation_policy="free",
        scoring_policy="standard_points",
        sections_snapshot=[
            {"questions": [{"id": reading, "points": 1}]},
            {"media_url": "audio.ogg", "questions": [{"id": listening, "points": 1}]},
        ],
        cefr_calibration=bands,
    )
    db.add(version)
    await db.flush()
    return assessment, version, reading, listening


@pytest.mark.asyncio
async def test_simulation_quote_and_confirm_are_atomic(
    speaking_pair, client, db_session, test_student, test_teacher, monkeypatch
):
    monkeypatch.setattr(settings, "LEARNING_PAID_PACKAGES_ENABLED", False)
    monkeypatch.setattr(settings, "LEARNING_REFERRALS_ENABLED", False)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fixture-provider")
    monkeypatch.setattr(settings, "AI_WRITING_ENABLED", True)
    monkeypatch.setattr(settings, "AI_SPEAKING_ENABLED", True)
    assessment, _, _, _ = await seed_mock(db_session)
    for name, task_type in (("A", WritingTaskType.SECTION_A), ("B", WritingTaskType.SECTION_B)):
        db_session.add(
            WritingTask(title=f"Écriture {name}", prompt="Rédigez un texte.", task_type=task_type)
        )
        db_session.add(
            SpeakingScenario(
                title=f"Oral {name}",
                section=task_type.value,
                code=f"SIM-{name}",
                document_title="Annonce",
                document_content="Texte",
                role_title="Conseiller",
                persona_name="Camille",
            )
        )
    await CreditsService.grant_credits(db_session, test_student.id, 10, CreditGrantType.PURCHASE)
    await db_session.commit()
    headers = auth(test_student)
    root = "/api/v1/students/me/simulations/full"
    quote = await client.get(root + "/quote", headers=headers)
    assert quote.status_code == 200, quote.text
    assert quote.json()["allowed"] and len(quote.json()["lines"]) == 4
    assert await db_session.scalar(select(func.count()).select_from(LearningUsage)) == 0
    assert await CreditsService.get_balance(db_session, test_student.id) == 10

    key = str(uuid.uuid4())
    stale = await client.post(
        root, headers=headers, json={"request_id": key, "quote_key": "0" * 64}
    )
    assert stale.status_code == 409, stale.text
    assert await db_session.scalar(select(func.count()).select_from(SimulationRun)) == 0
    payload = {"request_id": key, "quote_key": quote.json()["quote_key"]}
    # Fail after the ledger has reserved the mixed test and both corrections.
    from app.core.exceptions import AppException
    from app.modules.speaking.exam_service import SpeakingExamService

    async def offline(*args, **kwargs):
        raise AppException("Indisponible", "SIMULATION_CONTENT_UNAVAILABLE", 409)

    with monkeypatch.context() as fault:
        fault.setattr(SpeakingExamService, "create_exam", offline)
        failed = await client.post(root, headers=headers, json=payload)
        assert failed.json()["error"]["code"] == "SIMULATION_CONTENT_UNAVAILABLE"
    assert await db_session.scalar(select(func.count()).select_from(SimulationRun)) == 0
    assert await db_session.scalar(select(func.count()).select_from(LearningUsage)) == 0
    assert await CreditsService.get_balance(db_session, test_student.id) == 10
    confirm = await client.post(root, headers=headers, json=payload)
    assert confirm.status_code == 201, confirm.text
    run = confirm.json()
    assert len(run["components"]) == 4 and run["bands"] == {}
    assert all(component["status"] == "ready" for component in run["components"])
    assert await db_session.scalar(select(func.count()).select_from(LearningUsage)) == 4
    repeat = await client.post(root, headers=headers, json=payload)
    assert repeat.json()["id"] == run["id"]
    for mismatch in ({"quote_key": "0" * 64}, {"request_id": str(uuid.uuid4())}):
        replay = await client.post(root, headers=headers, json={**payload, **mismatch})
        assert replay.status_code == 409
    assert await db_session.scalar(select(func.count()).select_from(LearningUsage)) == 4
    assert (await client.get(f"{root}/{run['id']}", headers=auth(test_teacher))).status_code == 403

    assessment.version = 2
    writing_task = await db_session.scalar(
        select(WritingTask).where(WritingTask.task_type == WritingTaskType.SECTION_A)
    )
    writing_task.version = 2
    writing_task.prompt = "Un nouveau sujet."
    await db_session.commit()
    writing = await client.post(f"{root}/{run['id']}/parts/writing_a", headers=headers)
    assert writing.status_code == 200, writing.text
    editor_url = writing.json()["components"][1]["path"]
    attempt_id = editor_url.split("attempt=")[1].split("&")[0]
    draft = await client.get(f"/api/v1/writing/attempts/{attempt_id}", headers=headers)
    assert draft.status_code == 200, draft.text
    assert draft.json()["task"]["prompt"] == "Rédigez un texte."
    speaking_path = run["components"][3]["path"].split("?")[0]

    start = await client.post(f"{root}/{run['id']}/parts/comprehension", headers=headers)
    assert start.status_code == 200, start.text
    assert start.json()["components"][0]["path"].startswith("/attempts/")
    resumed = await client.post(f"{root}/{run['id']}/parts/comprehension", headers=headers)
    assert resumed.json()["components"][0]["path"] == start.json()["components"][0]["path"]
    assert await db_session.scalar(select(func.count()).select_from(LearningUsage)) == 4

    sync_url = f"/api/v1/exam-sessions/{run['id']}"
    alias = await client.post("/api/v1/simulations/start", headers=headers, json=payload)
    assert alias.json()["id"] == run["id"]
    invalid = await client.post(
        sync_url + "/parts/writing_b/submit", headers=headers, json={"started_at": "yesterday"}
    )
    assert invalid.status_code == 409
    assert (await client.post(sync_url + "/parts/EO_B/submit", headers=headers)).status_code == 409
    state = (await client.get(sync_url + "/state", headers=headers)).json()["timing"]
    assert state["profile"] == "flexible-practice-v1"
    assert set(state["deadlines"]) == {"comprehension", "writing_a"}
    retry = await client.post(
        sync_url + "/sync", headers=headers, json={"next": "speaking", "remaining_seconds": 999999}
    )
    assert retry.json()["timing"]["deadlines"] == state["deadlines"]
    assert (
        retry.json()["timing"]["exam_time_remaining_seconds"]
        <= state["exam_time_remaining_seconds"]
    )
    closed = await client.post(f"{root}/{run['id']}/close", headers=headers)
    assert closed.json()["timing"]["outcome"] == "abandoned"
    assert (
        await client.post(f"{root}/{run['id']}/parts/writing_b", headers=headers)
    ).status_code == 409
    assert closed.json()["closed"]
    repeated = (await client.post(sync_url + "/close", headers=headers)).json()["timing"]
    assert (
        repeated["outcome"] == "abandoned"
        and repeated["elapsed_seconds"] == closed.json()["timing"]["elapsed_seconds"]
    )
    timeline = (await client.get(sync_url + "/timeline?page_size=2", headers=headers)).json()
    assert timeline["total"] == 6 and len(timeline["items"]) == 2
    assert timeline["items"][0]["key"] == "reserved"
    locked = await client.put(
        f"/api/v1/writing/attempts/{attempt_id}/draft",
        headers=headers,
        json={"content": "Trop tard.", "revision_number": 1},
    )
    assert locked.status_code == 409, locked.text
    assert (
        await client.post(sync_url + "/parts/writing_a/submit", headers=headers)
    ).status_code == 409
    assert (await client.post(f"/api/v1{speaking_path}/start", headers=headers)).status_code == 409
    usages = (await db_session.scalars(select(LearningUsage))).all()
    assert sorted(row.status for row in usages) == ["consumed", "released", "released", "released"]
    assert await CreditsService.get_balance(db_session, test_student.id) == 10


@pytest.mark.asyncio
async def test_calibration_separates_modalities_and_preserves_missing_evidence(db_session):
    _, version, reading, listening = await seed_mock(db_session)
    responses = [
        SimpleNamespace(question_id=reading, scoring_status="correct", points_awarded=1),
        SimpleNamespace(question_id=listening, scoring_status="incorrect", points_awarded=0),
    ]
    result = calibrated_modalities(version, responses)
    assert result["reading"]["band"] == "B2"
    assert result["listening"]["band"] == "A2"
    assert set(calibrated_modalities(version, responses[:1])) == {"reading"}


@pytest.mark.asyncio
async def test_simulation_recommendations_follow_evidence(db_session, test_student, monkeypatch):
    assessment, _, _, _ = await seed_mock(db_session)
    requirements = dict.fromkeys(("comprehension", "writing", "speaking"), False)

    async def requirements_for(_db, _user_id):
        return requirements.copy()

    monkeypatch.setattr(simulations, "production_requirements", requirements_for)
    improvement = [
        {"modality": domain, "trend": "improving"} for domain in ("reading", "listening")
    ]
    first = await simulations.recommendation(db_session, test_student.id, improvement[:1])
    assert first["kind"] == "practice"
    assert first["practice_modality"] == "listening"
    second = await simulations.recommendation(db_session, test_student.id, improvement)
    assert second["path"] == f"/assessments/{assessment.id}"
    requirements.update(comprehension=True, writing=True)
    waiting = await simulations.recommendation(db_session, test_student.id, improvement)
    assert waiting["kind"] == "practice"
    assert waiting["requirements"]["speaking"] is False
    requirements["speaking"] = True
    ready = await simulations.recommendation(db_session, test_student.id, improvement)
    assert ready["path"] == "/simulations/full"
