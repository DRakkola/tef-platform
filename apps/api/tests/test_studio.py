"""The authoring draft is not the student-facing document."""

import datetime
import uuid
from unittest.mock import Mock

import pytest

from app.core.config import settings
from app.modules.admin import listening_provider, listening_service
from app.modules.admin.listening_models import ListeningAudioJob, ListeningStudio
from app.modules.assessments.models import Stimulus
from app.workers.tasks import run_listening_audio_job_task
from tests.conftest import mock_storage
from tests.test_listening_authoring import ROOT, wav_bytes


@pytest.mark.asyncio
async def test_studio_preview_and_approval(client, admin_auth_headers, db_session, monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(run_listening_audio_job_task, "delay", Mock(return_value=Mock(id="task")))
    synth = Mock(return_value=wav_bytes())
    monkeypatch.setattr(listening_provider, "generate_audio", synth)
    row = await client.post(
        ROOT + "/listening-transcripts",
        headers=admin_auth_headers,
        json={
            "title": "Réservation",
            "turns": [
                {"turn_id": "T1", "speaker": "Ana", "text": "Bonjour."},
                {"turn_id": "T2", "speaker": "Bob", "text": "Bonsoir."},
            ],
        },
    )
    id = uuid.UUID(row.json()["id"])
    url = f"{ROOT}/studio/{id}"

    async def get():
        r = await client.get(url, headers=admin_auth_headers)
        assert r.status_code == 200, r.text
        return r.json()

    def rev(s):
        return {k: s[k] for k in ("version", "revision")}

    async def save(s):
        r = await client.put(
            url, headers=admin_auth_headers, json={**rev(s), "script": s["script"]}
        )
        assert r.status_code == 200, r.text
        return r.json()

    async def run(s, mode="smart", **kw):
        r = await client.post(
            url + "/jobs", headers=admin_auth_headers, json={**rev(s), "mode": mode, **kw}
        )
        assert r.status_code == 202, r.text
        job = await listening_service.run_audio_job(
            db_session, uuid.UUID(r.json()["id"]), mock_storage
        )
        assert job.status == "succeeded", job.error_message
        return await get()

    s = await get()
    assert not synth.called
    s["script"]["lines"][0]["cues"] = [{"pos": 0, "label": "Soupir"}, {"pos": 0, "label": "Euh…"}]
    s["script"]["ambience"]["source"] = "cafe"
    s = await run(await save(s))
    assert s["preview"] and not s["approved_id"] and len(s["takes"]) == 2
    state = await db_session.get(ListeningStudio, id)
    job = await db_session.get(ListeningAudioJob, uuid.UUID(state.resources["preview"]["job"]))
    assert s["preview_version"] == job.stimulus_version == 1
    assert datetime.datetime.fromisoformat(s["preview_generated_at"]).replace(
        tzinfo=None
    ) == job.completed_at.replace(tzinfo=None)
    assert synth.call_count == 2
    assert "<sigh>" in synth.call_args_list[0].args[1]["transcript"]
    old = rev(s)
    s["script"]["cast"][1]["effect"] = "Radio"
    s = await run(await save(s))
    assert synth.call_count == 2
    assert (
        await client.post(url + "/approve", headers=admin_auth_headers, json=old)
    ).status_code == 409
    r = await client.post(url + "/approve", headers=admin_auth_headers, json=rev(s))
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["approved_timings"] == [s["timings"][k] for k in ("T1", "T2")]
    assert s["approved_id"] and not s["preview"] and "euh…" in s["approved_text"]
    assert s["preview_version"] is None and s["preview_generated_at"] is None
    assert "euh" not in s["script"]["lines"][0]["text"]
    s["script"]["lines"][1]["text"] = "À demain."
    s = await run(await save(s))
    assert synth.call_count == 3 and "Bonsoir" in s["approved_text"]
    assert (await db_session.get(Stimulus, id)).version == 2
    s["script"]["cast"][0]["voice"] = "not-a-voice"
    assert (
        await client.put(url, headers=admin_auth_headers, json={**rev(s), "script": s["script"]})
    ).status_code == 422
    await db_session.delete(await db_session.get(ListeningStudio, id))
    await db_session.commit()
    legacy = await get()
    assert legacy["needs_conversion"] and synth.call_count == 3
    r = await client.post(
        url + "/jobs", headers=admin_auth_headers, json={**rev(legacy), "mode": "full"}
    )
    assert r.status_code == 409
    partial = await run(legacy, "line", turn_ids=["T2"])
    assert partial["pending"] == ["T1"] and not partial["preview"]
    assert partial["approved_id"] == legacy["approved_id"] and synth.call_count == 4
    assert len(partial["timings"]["T2"]["starts"]) == 1
    partial = await run(partial, "line", turn_ids=["T2"])
    assert partial["pending"] == ["T1"] and synth.call_count == 5
    converted = await run(partial, "smart")
    assert synth.call_count == 6
    assert converted["approved_id"] == legacy["approved_id"] and converted["preview"]
