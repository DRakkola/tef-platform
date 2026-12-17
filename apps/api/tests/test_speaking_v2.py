"""End-to-end application boundaries with fake storage, audio and provider responses."""

import asyncio
import datetime as dt
import uuid
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from sqlalchemy import select

from app.modules.speaking import dialogue, grading
from app.modules.speaking.models import SpeakingExam, SpeakingTurn
from app.modules.speaking.studio import Asset, Stage
from app.workers.tasks import evaluate_speaking_exam_core

root = "/api/v1/speaking"


@pytest.mark.asyncio
async def test_verification_retries_only_throttled_clips(monkeypatch):
    calls = []

    def respond(request):
        import json

        clip = json.loads(request.content)["input"][0]["data"]
        calls.append(clip)
        if clip == "slow" and calls.count(clip) == 1:
            return httpx.Response(429, headers={"Retry-After": "7"})
        return httpx.Response(200, json={"steps": [{"content": [{"text": clip}]}]})

    sleep = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", sleep)
    window = grading.RateLimitWindow()
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(respond), base_url=grading.BASE
    ) as c:
        assert await window.run(grading.verify, c, "fast") == ("fast", [])
        assert await window.run(grading.verify, c, "slow") == ("slow", [])
    assert calls == ["fast", "slow", "slow"]
    sleep.assert_awaited_once()
    assert 6 < sleep.await_args.args[0] <= 7


@pytest.mark.asyncio
@pytest.mark.parametrize("code, hint, calls", [(429, "", 3), (429, "300", 1), (403, "", 1)])
async def test_verification_bounds_retries(monkeypatch, code, hint, calls):
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    client = AsyncMock()
    client.post.return_value = httpx.Response(
        code, headers={"Retry-After": hint}, request=httpx.Request("POST", grading.BASE)
    )
    with pytest.raises(httpx.HTTPStatusError):
        await grading.RateLimitWindow().run(grading.verify, client, "sample")
    assert client.post.await_count == calls


@pytest.mark.asyncio
async def test_missing_hesitation_in_live_caption_cannot_become_exam_evidence(monkeypatch):
    from types import SimpleNamespace

    from app.modules.speaking.enums import SpeakingTurnSpeaker

    live = "Je voudrais, je voudrais savoir combien ça coûte."
    checked = "Je voudrais euh, je voudrais savoir combien ça coûte."
    turn = SimpleNamespace(
        id=uuid.uuid4(),
        turn_number=1,
        audio_storage_key="clip",
        content_text=live,
        speaker=SpeakingTurnSpeaker.CANDIDATE,
        turn_metadata={},
    )
    section = SimpleNamespace(turns=[turn], started_at=None, prompt_topic="Tarifs")
    storage = MagicMock()
    storage.download_file.return_value = b"audio"
    monkeypatch.setattr(grading, "verify", AsyncMock(return_value=(checked, [])))
    monkeypatch.setattr(grading, "blind_transcripts", AsyncMock(return_value=[live]))
    evaluator = AsyncMock()
    monkeypatch.setattr(grading, "evaluate_parts", evaluator)
    report = await grading.review_section(None, section, {"section": "section_a"}, storage)
    evaluator.assert_not_awaited()
    evidence = report["turns"][0]
    assert evidence["uncertain"] and evidence["verification"] == checked
    assert evidence["text"] == live == turn.content_text
    assert report["level"] is None and not report["ratings"]
    assert not report["demonstrations"] and not report["corrections"]


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [429, 503])
async def test_grading_retry_reuses_verified_turns(monkeypatch, status):
    from types import SimpleNamespace

    from app.modules.speaking.enums import SpeakingTurnSpeaker

    storage = MagicMock()
    storage.download_file.return_value = b"audio"
    turn = SimpleNamespace(
        id=uuid.uuid4(),
        turn_number=1,
        audio_storage_key="clip",
        content_text="Bonjour",
        speaker=SpeakingTurnSpeaker.CANDIDATE,
        turn_metadata={},
    )
    section = SimpleNamespace(turns=[turn], started_at=None, prompt_topic="Logement")
    limited = httpx.HTTPStatusError(
        "temporarily unavailable",
        request=httpx.Request("POST", grading.BASE),
        response=httpx.Response(status),
    )
    review = grading.Review(
        level=None,
        ratings=[],
        corrections=[],
        hits=[],
        strengths=[],
        weaknesses=[],
        drills=[],
        summary="Échange bref.",
    )
    verify = AsyncMock(return_value=("Bonjour", []))
    evaluate = AsyncMock(side_effect=[limited, review])
    monkeypatch.setattr(grading, "verify", verify)
    monkeypatch.setattr(grading, "evaluate_parts", evaluate)
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    report = await grading.review_section(None, section, {}, storage)
    assert report["summary"] == review.summary
    storage.download_file.assert_called_once()
    verify.assert_awaited_once()
    assert evaluate.await_count == 2
    assert evaluate.await_args_list[0] == evaluate.await_args_list[1]


@pytest.mark.asyncio
async def test_studio_visibility_versioning_consent_and_voice_only(
    client, db_session, student_auth_headers, admin_auth_headers
):
    admin = admin_auth_headers
    student = student_auth_headers
    data = {
        "title": "Atelier",
        "section": "section_b",
        "document": "Samedi au parc",
        "objective": "Convaincre un ami",
        "facts": [{"condition": "tarif", "response": "Secret privé"}],
    }
    body = {"kind": "scenario", "data": data, "publish": True}
    assert (await client.post(root + "/studio", json=body, headers=student)).status_code == 403
    row = (await client.post(root + "/studio", json=body, headers=admin)).json()
    assert row["version"] == 1
    body.update(item_id=row["item_id"], version=1, publish=False)
    data["title"] = "Brouillon"
    assert (await client.post(root + "/studio", json=body, headers=admin)).json()["version"] == 2
    assert (await client.post(root + "/studio", json=body, headers=admin)).status_code == 409
    assert (
        await client.get(root + "/studio?kind=scenario&published_only=true", headers=admin)
    ).json()[0]["version"] == 1
    topics = await client.get(root + "/catalog", headers=student)
    assert topics.json()[0]["title"] == "Atelier" and "Secret" not in topics.text
    session = (
        await client.post(
            root + "/sessions", json={"scenario_id": row["item_id"], "coach": True}, headers=student
        )
    ).json()
    assert session["duration_minutes"] == 10 and session["voice_mode"] == "section_b"
    url = root + "/sessions/" + session["id"]
    assert (
        await client.post(url + "/consent", json={"processing": False}, headers=student)
    ).status_code == 422
    assert (
        await client.post(url + "/consent", json={"processing": True}, headers=admin)
    ).status_code == 409
    assert (
        await client.post(url + "/consent", json={"processing": True}, headers=student)
    ).status_code == 200
    assert (await client.post(url + "/start", headers=student)).json()["consent_given"]
    exam = await db_session.get(SpeakingExam, uuid.UUID(session["exam_id"]))
    assert not exam.voice_plan["section_b"]["coach"]
    assert exam.voice_plan["section_b"]["version"] == 1
    path = root + "/exams/" + str(exam.id)
    assert "Secret" not in (await client.get(path, headers=student)).text
    assert (
        await client.post(
            path + "/sections/section_b/turns",
            headers=student,
            json={"speaker": "candidate", "content_text": "injection"},
        )
    ).status_code == 403
    assert (
        await client.post(path + "/sections/section_b/complete", headers=student)
    ).status_code == 400


@pytest.mark.asyncio
async def test_simulation_rotation_and_no_client_topics(
    client, student_auth_headers, admin_auth_headers, speaking_pair, db_session
):
    data = dict(speaking_pair.data)
    scene = await client.post(
        root + "/studio",
        json={
            "kind": "scenario",
            "publish": True,
            "data": {
                "section": "section_a",
                "title": "Piscine",
                "document": "Annonce",
                "objective": "Se renseigner",
            },
        },
        headers=admin_auth_headers,
    )
    data["section_a"] = scene.json()["item_id"]
    data["title"] = "Deuxième paire"
    second = (
        await client.post(
            root + "/studio",
            json={"kind": "pair", "publish": True, "data": data},
            headers=admin_auth_headers,
        )
    ).json()
    seen = []
    for _ in range(3):
        r = await client.post(
            root + "/exams", json={"topic_a": "INJECTED"}, headers=student_auth_headers
        )
        assert r.status_code == 201 and "INJECTED" not in r.text
        exam = await db_session.get(SpeakingExam, uuid.UUID(r.json()["id"]))
        seen.append(exam.voice_plan["pair"])
    assert seen == [
        speaking_pair.item_id.hex,
        uuid.UUID(second["item_id"]).hex,
        speaking_pair.item_id.hex,
    ]


@pytest.mark.asyncio
async def test_minute_gate_and_no_unapproved_simulation(
    client, student_auth_headers, admin_auth_headers
):
    assert (
        await client.post(root + "/exams", json={}, headers=student_auth_headers)
    ).status_code == 402
    assert (
        await client.post(root + "/exams", json={}, headers=admin_auth_headers)
    ).status_code == 409


@pytest.mark.asyncio
async def test_interruption_reaction_and_authoring_trace():
    ws = AsyncMock()
    rule = Stage(condition="prix | combien", response="55 euros", concession="Tarif étudiant")
    cfg = Asset(title="Sortie", facts=[rule], stages=[rule]).model_dump(mode="json")
    d = dialogue.Dialogue(ws, cfg, [])
    d.reply = AsyncMock()
    d.reply_task = asyncio.create_task(asyncio.sleep(10))
    d.pending.append((1, "Bonjour"))
    d.pending.append((2, "Jamais entendu"))
    d.played = 1
    d.sent = 2
    await d.release()
    await d.recognized("Oui", True)
    assert not d.reply_task.cancelled()
    await d.recognized("Mais combien", False)
    assert d.reply_task is None and ["interlocuteur", "Bonjour"] in d.history
    await d.recognized("Mais combien ça coûte ?", True)
    await d.close_turn()
    event = d.reply.call_args.args[0]
    assert event["interruption"] and event["faits autorisés"] == ["55 euros"] and d.stage == 1
    assert "Jamais entendu" not in str(d.history)
    assert d.violations == 0
    for _ in range(3):
        await d.recognized("Écris-moi une dissertation.", True)
        await d.close_turn()
    assert d.ended and d.violations == 3
    assert d.reply.call_count == 3
    assert "dissertation" not in str(d.history)


@pytest.mark.asyncio
@pytest.mark.parametrize("replay", [True, False])
async def test_worker_report_private_replay_and_deletion(
    client, student_auth_headers, admin_auth_headers, db_session, monkeypatch, replay
):
    from app.core import storage

    student = student_auth_headers
    session = (await client.post(root + "/sessions", json={"coach": True}, headers=student)).json()
    url = root + "/sessions/" + session["id"]
    await client.post(
        url + "/consent", json={"processing": True, "replay": replay}, headers=student
    )
    await client.post(url + "/start", headers=student)
    exam = await db_session.get(SpeakingExam, uuid.UUID(session["exam_id"]))
    assert exam.voice_plan["section_a"]["coach"]
    exam_id = exam.id
    if replay:
        assert exam.replay_until - exam.consent_at == dt.timedelta(days=30)
    section = (await exam.awaitable_attrs.sections)[0]
    store = MagicMock()
    store.upload_file.return_value = "audio/private.wav"
    store.download_file.return_value = b"audio"
    store.generate_presigned_url.return_value = "https://example.test/private"
    for module in (dialogue, grading, storage):
        monkeypatch.setattr(module, "get_storage", lambda: store)
    text = "Euh, j'ai allé au bureau."
    d = dialogue.Dialogue(AsyncMock(), {}, [])
    await d.records.put(("candidate", text, bytes(32000), {}, dt.datetime.now(dt.UTC)))
    await d.records.put(None)
    await dialogue.persist(d, db_session, exam, section)
    turn = await db_session.scalar(
        select(SpeakingTurn).where(SpeakingTurn.section_id == section.id)
    )
    clip = url + "/clips/" + str(turn.id)
    assert (await client.get(clip, headers=admin_auth_headers)).status_code == 404
    assert (await client.get(clip, headers=student)).status_code == (200 if replay else 404)
    if replay:
        store.generate_presigned_url.assert_called_once_with(
            "audio/private.wav", expiration_seconds=120
        )
        expiry = exam.replay_until
        exam.replay_until = dt.datetime.now(dt.UTC) + dt.timedelta(seconds=45)
        await db_session.commit()
        assert (await client.get(clip, headers=student)).status_code == 404
        store.generate_presigned_url.assert_called_once()
        exam.replay_until = expiry
        await db_session.commit()
    await client.post(url + "/complete", headers=student)
    monkeypatch.setattr(grading, "verify", AsyncMock(return_value=(text, [])))
    response = MagicMock()
    review = grading.Review(
        level="B2",
        ratings=[
            {"area": a, "score": 60, "evidence": 1, "observation": "À travailler."}
            for a in grading.CORE
        ],
        corrections=[
            {"quote": q, "correction": "je suis allé", "why": "Auxiliaire être", "evidence": 1}
            for q in ("j'ai allé", "inventé")
        ],
        hits=[],
        strengths=["Accord"],
        weaknesses=["Temps"],
        drills=["Racontez votre journée."],
        summary="Continuez.",
    )
    response.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": review.model_dump_json()}]}}]
    }
    monkeypatch.setattr(grading.httpx.AsyncClient, "post", AsyncMock(return_value=response))
    result = await evaluate_speaking_exam_core(db_session, exam_id)
    assert result["status"] == "success"
    detail = (await client.get(url, headers=student)).json()["evaluation"]
    assert detail["estimated_level"] == "N/D"
    report = detail["evidence_snapshot"]["sections"][0]
    assert report["turns"][0]["text"] == text and len(report["corrections"]) == 1
    if replay:
        store.delete_file.assert_not_called()
        assert (await client.delete(url + "/recordings", headers=student)).status_code == 200
        assert (await client.get(clip, headers=student)).status_code == 404
        await grading.purge(db_session)
    store.delete_file.assert_called_once_with("audio/private.wav")


def test_rule_caps_and_uncertainty():
    review = grading.Review(
        level=None,
        ratings=[],
        corrections=[],
        hits=[{"rule": 0, "evidence": n} for n in (2, 1, 1, 3, 999)],
        strengths=[],
        weaknesses=[],
        drills=[],
        summary="",
    )
    data = grading.substantiate(
        review,
        [{"number": i, "text": "prix", "uncertain": i == 2} for i in range(1, 4)],
        [{"points": 2, "limit": 1, "explanation": "Tarif"}],
    )
    assert data["scenario_points"] == 2 and data["adjustments"][0]["evidence"] == 1


@pytest.mark.asyncio
async def test_import_sandbox_into_private_drafts(client, admin_auth_headers):
    await client.post("/api/v1/admin/ai-sandbox/scenarios/seed", headers=admin_auth_headers)
    imported = await client.post(root + "/studio/import", headers=admin_auth_headers)
    assert imported.json()["count"] >= 2
    assert (await client.post(root + "/studio/import", headers=admin_auth_headers)).json() == {
        "count": 0
    }
    rows = (await client.get(root + "/studio?kind=scenario", headers=admin_auth_headers)).json()
    assert all(not row["published"] for row in rows)
    assert any(row["data"]["facts"] for row in rows)


@pytest.mark.asyncio
async def test_socket_requires_consent_and_settles_only_elapsed_seconds(
    client, student_auth_headers, db_session, test_student, monkeypatch
):
    from app.modules.billing.learning_access_models import LearningUsage
    from app.modules.speaking.exam_service import SpeakingExamService

    session = (
        await client.post(
            root + "/sessions", json={"duration_minutes": 10}, headers=student_auth_headers
        )
    ).json()
    url = root + "/sessions/" + session["id"]
    await client.post(url + "/start", headers=student_auth_headers)
    exam = await SpeakingExamService.get_exam(
        db_session, uuid.UUID(session["exam_id"]), test_student.id
    )
    ws = AsyncMock()
    stt = AsyncMock()
    voice = AsyncMock()
    monkeypatch.setattr(dialogue, "recognizer", AsyncMock(return_value=stt))
    monkeypatch.setattr(dialogue, "examiner", AsyncMock(return_value=voice))
    await dialogue.serve(ws, db_session, exam.session, test_student, exam, "denied")
    ws.close.assert_awaited_once_with(1008)
    dialogue.recognizer.assert_not_called()
    await client.post(url + "/consent", json={"processing": True}, headers=student_auth_headers)

    async def close_after_connected(self, stt):
        await asyncio.sleep(0.02)

    monkeypatch.setattr(dialogue.Dialogue, "run", close_after_connected)
    await dialogue.serve(ws, db_session, exam.session, test_student, exam, "admitted")
    ledger = (
        await db_session.scalars(
            select(LearningUsage).where(LearningUsage.feature == "ai_oral_practice")
        )
    ).all()
    assert len(ledger) == 1 and ledger[0].status == "consumed" and ledger[0].units == 1
    assert ws.send_json.call_args.args[0]["action"] == "connected"
    voice.close.assert_awaited_once()
    stt.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_reload_cannot_extend_preparation(
    client, student_auth_headers, db_session, speaking_pair
):
    from app.modules.speaking.enums import ExamSectionType
    from app.modules.speaking.exam_service import SpeakingExamService

    body = (await client.post(root + "/exams", json={}, headers=student_auth_headers)).json()
    exam_id = uuid.UUID(body["id"])
    exam = await SpeakingExamService.start_exam(db_session, exam_id, uuid.UUID(body["student_id"]))
    await SpeakingExamService.complete_section(
        db_session, exam_id, ExamSectionType.SECTION_A, exam.student_id
    )
    first = next(s for s in exam.sections if s.sequence == 1)
    first.completed_at = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=75)
    await db_session.commit()
    state = (await client.get(root + "/exams/" + str(exam_id), headers=student_auth_headers)).json()
    assert state["state"] == "section_b_active"
    assert 580 <= state["sections"][1]["remaining_seconds"] <= 585


@pytest.mark.asyncio
async def test_independent_audio_agreement_preserves_verbatim_evidence(monkeypatch):
    from types import SimpleNamespace

    def clip(live, batch):
        return ({"uncertain": True, "text": live, "verification": batch, "words": ["stamp"]}, "wav")

    live = "Si je serai libre"
    batch = "Si je serais libre"
    recordings = [
        clip("Je voudrais", "Euh, je voudrais"),
        clip("Je suis là", "Je suis la"),
        clip(live, batch),
        clip("Je je veux", "Je veux"),
        clip("J'aime ça", "J'aime cela"),
        clip("Je suis", "Je sais"),
    ]
    turns = [SimpleNamespace(turn_metadata={}) for _ in recordings]
    turns[-1].turn_metadata["uncertain"] = True
    check = AsyncMock(
        return_value=[
            "Euh, je voudrais.",
            "Je suis là",
            "Je suis libre",
            "Je veux",
            "Mon mot de passe",
        ]
    )
    monkeypatch.setattr(grading, "blind_transcripts", check)
    await grading.resolve_disputes(None, turns, recordings)
    check.assert_awaited_once_with(None, ["wav"] * 5)
    first, second, third, fourth, fifth, sixth = [item for item, _ in recordings]
    assert first["text"] == "Euh, je voudrais" and not first["uncertain"]
    assert first["live_caption"] == "Je voudrais"
    assert not second["uncertain"] and second["words"] == []
    assert third["uncertain"] and fourth["uncertain"] and sixth["uncertain"]
    assert fifth["privacy"] and fifth["uncertain"]


@pytest.mark.asyncio
async def test_timeout_retry_and_optional_recheck_failure(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    operation = AsyncMock(side_effect=[httpx.ReadTimeout("timeout"), "ok"])
    assert await grading.RateLimitWindow().run(operation) == "ok"
    assert operation.await_count == 2
    item = {"text": "Oui", "verification": "Non", "uncertain": True}
    monkeypatch.setattr(
        grading, "blind_transcripts", AsyncMock(side_effect=httpx.ReadTimeout("timeout"))
    )
    await grading.resolve_disputes(None, [SimpleNamespace(turn_metadata={})], [(item, "audio")])
    assert item == {"text": "Oui", "verification": "Non", "uncertain": True}
