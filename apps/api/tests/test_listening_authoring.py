"""Listening authoring, filtering, generation isolation and private delivery."""

import hashlib
import importlib.util
import io
import json
import uuid
import wave
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, select

from app.core.config import settings
from app.core.security import create_access_token
from app.modules.admin import listening_service
from app.modules.admin.bank_asset_service import resolve_stimulus_assets
from app.modules.admin.enums import MediaType
from app.modules.admin.models import MediaAsset
from app.modules.assessments.bank_models import StimulusVersion
from app.modules.assessments.models import Question, Stimulus, TaskType
from app.modules.assessments.schemas import StimulusStudentResponse

ROOT = "/api/v1/admin/content"


def wav_bytes():
    stream = io.BytesIO()
    with wave.open(stream, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(24000)
        audio.writeframes(b"\0\0" * 24000)
    return stream.getvalue()


async def create_transcript(client, headers):
    response = await client.post(
        f"{ROOT}/listening-transcripts",
        headers=headers,
        json={
            "title": "Titre éditorial privé",
            "transcript": "SECRET_SCRIPT Le train part à dix heures.",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.asyncio
async def test_modality_filters_rows_and_count_before_pagination(
    client, db_session, admin_auth_headers
):
    listening = Stimulus(title="Écoute", modality="listening", content_hash=uuid.uuid4().hex)
    reading = Stimulus(title="Lecture", modality="reading", content_hash=uuid.uuid4().hex)
    task = TaskType(code="writing-test", name="Écriture", modality="writing")
    db_session.add_all([listening, reading, task])
    await db_session.flush()
    questions = [
        Question(prompt="Écoute 1", stimulus_id=listening.id),
        Question(prompt="Écoute 2", stimulus_id=listening.id),
        Question(prompt="Lecture", stimulus_id=reading.id),
        Question(
            prompt="Écriture avec document sonore", task_type_id=task.id, stimulus_id=listening.id
        ),
        Question(prompt="Non classée"),
    ]
    db_session.add_all(questions)
    await db_session.flush()
    listing = await client.get(f"{ROOT}/stimuli?modality=listening", headers=admin_auth_headers)
    assert listing.status_code == 200, listing.text
    (item,) = listing.json()["items"]
    assert item["id"] == str(listening.id)
    assert item["linked_question_count"] == 3
    assert item["audio_media_asset_id"] is None
    for page in (1, 2):
        result = await client.get(
            f"{ROOT}/questions?modality=listening&page_size=1&page={page}",
            headers=admin_auth_headers,
        )
        assert result.status_code == 200, result.text
        assert result.json()["total"] == 2
        assert len(result.json()["items"]) == 1
        assert result.json()["items"][0]["prompt"] in {"Écoute 1", "Écoute 2"}
    for modality, expected in [
        ("reading", "Lecture"),
        ("writing", "Écriture avec document sonore"),
    ]:
        result = await client.get(
            f"{ROOT}/questions?modality={modality}", headers=admin_auth_headers
        )
        assert result.json()["total"] == 1
        assert result.json()["items"][0]["prompt"] == expected
    assert (
        await client.get(f"{ROOT}/questions?modality=invalid", headers=admin_auth_headers)
    ).status_code == 422


@pytest.mark.asyncio
async def test_removal_archives_questions_and_deletes_unpinned_audio(
    client, db_session, admin_auth_headers, monkeypatch
):
    from app.core.storage import get_storage
    from app.main import app

    row = await create_transcript(client, admin_auth_headers)
    stimulus_id = uuid.UUID(row["id"])
    stimulus = await db_session.get(Stimulus, stimulus_id)
    original = await db_session.scalar(
        select(StimulusVersion).where(StimulusVersion.stimulus_id == stimulus_id)
    )
    question = Question(prompt="Quelle est l’heure ?", stimulus_id=stimulus_id, status="draft")
    media = MediaAsset(
        title="Audio de brouillon",
        filename="test.wav",
        content_type="audio/wav",
        file_size=1,
        storage_object_key="listening/test.wav",
        media_type=MediaType.AUDIO,
        is_public=False,
    )
    db_session.add_all([question, media])
    await db_session.flush()
    stimulus.media_asset_id = media.id
    await db_session.flush()
    delete_file = Mock(return_value=True)
    monkeypatch.setitem(
        app.dependency_overrides, get_storage, lambda: Mock(delete_file=delete_file)
    )
    endpoint = f"{ROOT}/stimuli/{row['id']}/transcript"
    plan = (await client.get(f"{endpoint}/removal", headers=admin_auth_headers)).json()
    assert plan["linked_question_count"] == plan["audio_count"] == 1
    assert plan["retained_audio_count"] == 0
    stale = await client.request(
        "DELETE", endpoint, headers=admin_auth_headers, json={"token": "f" * 64}
    )
    assert stale.status_code == 409
    delete_file.assert_not_called()
    removed = await client.request(
        "DELETE", endpoint, headers=admin_auth_headers, json={"token": plan["token"]}
    )
    assert removed.status_code == 200, removed.text
    assert removed.json() == {"archived_questions": 1, "audio_cleanup_failures": 0}
    delete_file.assert_called_once_with("listening/test.wav")
    assert (await db_session.get(Question, question.id)).status == "archived"
    assert await db_session.get(StimulusVersion, original.id) is not None
    assert (await client.get(endpoint, headers=admin_auth_headers)).status_code == 404
    listing = await client.get(f"{ROOT}/stimuli?modality=listening", headers=admin_auth_headers)
    assert listing.json()["total"] == 0


@pytest.mark.asyncio
async def test_removal_refuses_published_questions(client, db_session, admin_auth_headers):
    row = await create_transcript(client, admin_auth_headers)
    db_session.add(
        Question(
            prompt="Question en production",
            stimulus_id=uuid.UUID(row["id"]),
            status="published",
            is_live_delivered=True,
        )
    )
    await db_session.flush()
    endpoint = f"{ROOT}/stimuli/{row['id']}/transcript"
    plan = (await client.get(f"{endpoint}/removal", headers=admin_auth_headers)).json()
    assert plan["blocked_reason"]
    result = await client.request(
        "DELETE", endpoint, headers=admin_auth_headers, json={"token": plan["token"]}
    )
    assert result.status_code == 409
    assert (await client.get(endpoint, headers=admin_auth_headers)).status_code == 200


@pytest.mark.asyncio
async def test_private_transcript_saves_a_revision_and_rejects_stale_edits(
    client, db_session, admin_auth_headers
):
    row = await create_transcript(client, admin_auth_headers)
    response = await client.put(
        f"{ROOT}/stimuli/{row['id']}/transcript",
        headers=admin_auth_headers,
        json={"expected_version": 1, "transcript": "SECRET_REVISED Le train part à onze heures."},
    )
    assert response.status_code == 200, response.text
    assert response.json()["version"] == 2
    assert response.json()["content_text"] is None
    old = await db_session.scalar(
        select(StimulusVersion).where(
            StimulusVersion.stimulus_id == uuid.UUID(row["id"]), StimulusVersion.version == 1
        )
    )
    assert "SECRET_SCRIPT" in json.dumps(old.snapshot_payload)
    assert "SECRET_REVISED" not in json.dumps(old.snapshot_payload)
    stale = await client.put(
        f"{ROOT}/stimuli/{row['id']}/transcript",
        headers=admin_auth_headers,
        json={"expected_version": 1, "transcript": "Perte de mise à jour"},
    )
    assert stale.status_code == 409
    public = StimulusStudentResponse.model_validate(
        await db_session.get(Stimulus, uuid.UUID(row["id"]))
    ).model_dump(mode="json")
    assert "SECRET" not in json.dumps(public) and "éditorial" not in json.dumps(public)


@pytest.mark.parametrize("use_profile", [False, True], ids=["legacy", "structured"])
@pytest.mark.asyncio
async def test_generation_is_queued_once_then_audio_is_automatically_attached(
    client, db_session, admin_auth_headers, monkeypatch, use_profile
):
    from app.workers.tasks import run_listening_audio_job_task
    from tests.conftest import mock_storage

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(settings, "GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
    dispatch = Mock(return_value=Mock(id="queued-test-task"))
    monkeypatch.setattr(run_listening_audio_job_task, "delay", dispatch)
    synthesize = Mock(return_value=(wav_bytes(), 1.0))
    monkeypatch.setattr(listening_service, "synthesize_speech", synthesize)
    row = await create_transcript(client, admin_auth_headers)
    body = {"expected_version": 1, "voice": "Kore", "style": "Français standard."}
    if use_profile:
        body = {
            "expected_version": 1,
            "options": {
                "accent": "quebec",
                "voice_age": "older_adult",
                "tone": "sarcastic",
                "speech_register": "informal",
                "pace": "very_fast",
                "oral_markers": True,
            },
        }
    first = await client.post(
        f"{ROOT}/stimuli/{row['id']}/audio-jobs", headers=admin_auth_headers, json=body
    )
    second = await client.post(
        f"{ROOT}/stimuli/{row['id']}/audio-jobs", headers=admin_auth_headers, json=body
    )
    assert first.status_code == second.status_code == 202
    assert first.json()["id"] == second.json()["id"]
    assert first.json()["profile"] == second.json()["profile"]
    if use_profile:
        assert first.json()["profile"] == {
            **body["options"],
            "voice_gender": first.json()["profile"]["voice_gender"],
            "first_language": None,
        }
        assert first.json()["profile"]["voice_gender"] in {"male", "female"}
    else:
        assert first.json()["profile"] is None
    assert dispatch.call_count == 1 and synthesize.call_count == 0
    job_id = uuid.UUID(first.json()["id"])
    job = await listening_service.run_audio_job(db_session, job_id, mock_storage)
    assert job.status == "succeeded", job.error_message
    await listening_service.run_audio_job(db_session, job_id, mock_storage)
    assert synthesize.call_count == 1
    request = synthesize.call_args[0][0]
    assert request["transcript"] == "SECRET_SCRIPT Le train part à dix heures."
    if use_profile:
        assert request["spoken_transcript"] == "Eh bien, SECRET_SCRIPT Le train part à dix heures."
        assert "débit très rapide" in request["style"]
        assert "sarcastique" in request["style"]
        assert "québécois" in request["voice_design"]["input"]
        assert "personne âgée" in request["voice_design"]["input"]
        assert request["profile"] == first.json()["profile"]
    else:
        assert request["voice"] == "Kore"
    media = await db_session.get(MediaAsset, job.media_asset_id)
    assert not media.is_public
    assert media.checksum == hashlib.sha256(wav_bytes()).hexdigest()
    assert media.duration_seconds == 1.0
    unchanged = await db_session.get(Stimulus, uuid.UUID(row["id"]))
    assert unchanged.version == 2
    transcript_response = await client.get(
        f"{ROOT}/stimuli/{row['id']}/transcript", headers=admin_auth_headers
    )
    assert transcript_response.json()["attached_job_id"] == str(job_id)
    assert transcript_response.json()["transcript"] == request["transcript"]
    listing = await client.get(f"{ROOT}/stimuli?modality=listening", headers=admin_auth_headers)
    assert listing.status_code == 200, listing.text
    listed = next(item for item in listing.json()["items"] if item["id"] == row["id"])
    assert listed["audio_media_asset_id"] == str(media.id)
    assert listed["linked_question_count"] == transcript_response.json()["linked_question_count"]
    public = StimulusStudentResponse.model_validate(unchanged).model_dump(mode="json")
    assert len(public["audio_assets"]) == 1
    assert "SECRET_SCRIPT" not in json.dumps(public)
    assets = await resolve_stimulus_assets(db_session, mock_storage, unchanged.id, 2, 1, 100)
    assert assets.total == 1 and assets.items[0].media_type == "audio/wav"
    historical = await resolve_stimulus_assets(db_session, mock_storage, unchanged.id, 1, 1, 100)
    assert historical.total == 0
    # A later script edit drops only the new revision's stale audio.
    updated = await client.put(
        f"{ROOT}/stimuli/{row['id']}/transcript",
        headers=admin_auth_headers,
        json={"expected_version": 2, "transcript": "Un nouveau texte."},
    )
    assert updated.status_code == 200
    assert not [b for b in updated.json()["content_blocks"] if b["type"] == "audio"]
    assert (
        await resolve_stimulus_assets(db_session, mock_storage, unchanged.id, 2, 1, 100)
    ).total == 1


@pytest.mark.asyncio
async def test_dialogue_stores_ordered_turns_and_requires_every_speaker_profile(
    client, db_session, admin_auth_headers, monkeypatch
):
    from app.workers.tasks import run_listening_audio_job_task
    from tests.conftest import mock_storage

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(settings, "GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
    monkeypatch.setattr(
        run_listening_audio_job_task, "delay", Mock(return_value=Mock(id="dialogue"))
    )
    synthesize = Mock(return_value=(wav_bytes(), 1.0))
    monkeypatch.setattr(listening_service, "synthesize_speech", synthesize)
    turns = [
        {"turn_id": "T1", "speaker": "Ariane", "text": "Le train part à huit heures."},
        {"turn_id": "T2", "speaker": "Salim", "text": "De quel quai ?"},
        {"turn_id": "T3", "speaker": "Léa", "text": "Il part du quai deux."},
        {"turn_id": "T4", "speaker": "Ariane", "text": "Merci pour la précision."},
    ]
    created = await client.post(
        f"{ROOT}/listening-transcripts",
        headers=admin_auth_headers,
        json={"title": "Dialogue à la gare", "turns": turns},
    )
    assert created.status_code == 201, created.text
    stimulus_id = created.json()["id"]
    url = f"{ROOT}/stimuli/{stimulus_id}"
    assert (await client.get(f"{url}/transcript", headers=admin_auth_headers)).json()[
        "turns"
    ] == turns
    turns[1]["text"] = "Pouvez-vous me dire de quel quai ?"
    saved = await client.put(
        f"{url}/transcript",
        headers=admin_auth_headers,
        json={"expected_version": 1, "turns": turns},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["version"] == 2
    profiles = [
        {"speaker": "Ariane", "options": {"voice_gender": "female", "accent": "quebec"}},
        {"speaker": "Salim", "options": {"voice_gender": "male", "accent": "moroccan"}},
        {"speaker": "Léa", "options": {"voice_gender": "female", "accent": "belgian"}},
    ]
    missing = await client.post(
        f"{url}/audio-jobs",
        headers=admin_auth_headers,
        json={"expected_version": 2, "speaker_options": profiles[:2]},
    )
    assert missing.status_code == 422
    queued = await client.post(
        f"{url}/audio-jobs",
        headers=admin_auth_headers,
        json={"expected_version": 2, "speaker_options": profiles[::-1]},
    )
    assert queued.status_code == 202, queued.text
    assert [entry["speaker"] for entry in queued.json()["speaker_profiles"]] == [
        "Ariane",
        "Salim",
        "Léa",
    ]
    job_id = uuid.UUID(queued.json()["id"])
    job = await listening_service.run_audio_job(db_session, job_id, mock_storage)
    assert job.status == "succeeded", job.error_message
    stored = synthesize.call_args[0][0]["turns"]
    assert [{key: turn[key] for key in ("turn_id", "speaker", "text")} for turn in stored] == turns
    fetched = (await client.get(f"{url}/transcript", headers=admin_auth_headers)).json()
    assert fetched["turns"] == turns and fetched["attached_job_id"] == str(job_id)


@pytest.mark.asyncio
async def test_changed_transcript_rejects_old_generated_audio(
    client, db_session, admin_auth_headers, monkeypatch
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    row = await create_transcript(client, admin_auth_headers)
    job, _ = await listening_service.queue_audio(
        db_session,
        uuid.UUID(row["id"]),
        listening_service.AudioGenerationRequest(expected_version=1),
        uuid.uuid4(),
    )
    job.status = "succeeded"
    media = MediaAsset(
        title="Old",
        filename="old.wav",
        content_type="audio/wav",
        file_size=1,
        storage_object_key="private-old",
        media_type="audio",
        is_public=False,
    )
    db_session.add(media)
    await db_session.flush()
    job.media_asset_id = media.id
    await client.put(
        f"{ROOT}/stimuli/{row['id']}/transcript",
        headers=admin_auth_headers,
        json={"expected_version": 1, "transcript": "Un autre texte."},
    )
    response = await client.post(
        f"{ROOT}/stimuli/{row['id']}/audio-jobs/{job.id}/attach",
        headers=admin_auth_headers,
        json={"expected_version": 2},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "AUDIO_TRANSCRIPT_CHANGED"


@pytest.mark.asyncio
@pytest.mark.parametrize("provider_status", [None, 429])
async def test_worker_failure_is_terminal_and_sanitized(
    client, db_session, admin_auth_headers, test_admin, monkeypatch, provider_status
):
    from tests.conftest import mock_storage

    private_message = "secret-not-for-output SECRET_SCRIPT"
    if provider_status:
        request = httpx.Request("POST", "https://provider.invalid/interactions")
        failure = httpx.HTTPStatusError(
            private_message,
            request=request,
            response=httpx.Response(provider_status, request=request),
        )
    else:
        failure = RuntimeError(private_message)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "secret-not-for-output")
    monkeypatch.setattr(
        listening_service,
        "synthesize_speech",
        Mock(side_effect=failure),
    )
    row = await create_transcript(client, admin_auth_headers)
    job, _ = await listening_service.queue_audio(
        db_session,
        uuid.UUID(row["id"]),
        listening_service.AudioGenerationRequest(expected_version=1),
        test_admin.id,
    )
    finished = await listening_service.run_audio_job(db_session, job.id, mock_storage)
    assert finished.status == "failed" and finished.completed_at
    response = await client.get(f"{ROOT}/listening-audio-jobs/{job.id}", headers=admin_auth_headers)
    assert response.json()["status"] == "failed"
    if provider_status == 429:
        assert response.json()["error_message"].startswith("Gemini limite les demandes")
    assert "secret-not-for-output" not in response.text and "SECRET_SCRIPT" not in response.text


@pytest.mark.asyncio
async def test_transcript_endpoints_require_admin_and_cookie_mutations_require_csrf(
    client, admin_auth_headers, test_admin, student_auth_headers, monkeypatch
):
    row = await create_transcript(client, admin_auth_headers)
    assert (
        await client.get(f"{ROOT}/stimuli/{row['id']}/transcript", headers=student_auth_headers)
    ).status_code == 403
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    unavailable = await client.post(
        f"{ROOT}/stimuli/{row['id']}/audio-jobs",
        headers=admin_auth_headers,
        json={"expected_version": 1},
    )
    assert unavailable.status_code == 503
    client.cookies.set(
        "access_token", create_access_token(subject=test_admin.id, role=test_admin.role.value)
    )
    response = await client.put(
        f"{ROOT}/stimuli/{row['id']}/transcript",
        json={"expected_version": 1, "transcript": "Changement interdit."},
    )
    assert response.status_code == 403


def test_listening_migration_roundtrip():
    path = Path(__file__).parents[1] / "alembic/versions/0056_listening_audio_jobs.py"
    spec = importlib.util.spec_from_file_location("listening_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine("sqlite://")
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        module.upgrade()
        assert "listening_audio_jobs" in inspect(connection).get_table_names()
        module.downgrade()
        assert "listening_audio_jobs" not in inspect(connection).get_table_names()
    engine.dispose()
    sql = io.StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql", opts={"as_sql": True, "output_buffer": sql}
    )
    with Operations.context(context):
        module.upgrade()
    assert "ENABLE ROW LEVEL SECURITY" in sql.getvalue()
    assert "REVOKE ALL ON TABLE public.listening_audio_jobs FROM PUBLIC" in sql.getvalue()


@pytest.mark.asyncio
async def test_broker_failure_stays_visible_without_exposing_exception_data(
    client, admin_auth_headers, monkeypatch
):
    from app.workers.tasks import run_listening_audio_job_task

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        run_listening_audio_job_task,
        "delay",
        Mock(side_effect=RuntimeError("SECRET_BROKER_DETAILS")),
    )
    row = await create_transcript(client, admin_auth_headers)
    response = await client.post(
        f"{ROOT}/stimuli/{row['id']}/audio-jobs",
        headers=admin_auth_headers,
        json={"expected_version": 1},
    )
    assert response.status_code == 202 and response.json()["status"] == "failed"
    assert "SECRET_BROKER_DETAILS" not in response.text
    persisted = await client.get(
        f"{ROOT}/listening-audio-jobs/{response.json()['id']}", headers=admin_auth_headers
    )
    assert persisted.json()["status"] == "failed"


@pytest.mark.asyncio
async def test_lost_commit_ack_does_not_remove_successfully_stored_audio(
    client, db_session, admin_auth_headers, test_admin, monkeypatch
):
    from tests.conftest import MockStorageService

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(
        listening_service, "synthesize_speech", Mock(return_value=(wav_bytes(), 1.0))
    )
    row = await create_transcript(client, admin_auth_headers)
    job, _ = await listening_service.queue_audio(
        db_session,
        uuid.UUID(row["id"]),
        listening_service.AudioGenerationRequest(expected_version=1),
        test_admin.id,
    )
    original = db_session.commit
    commits = 0

    async def lost_ack():
        nonlocal commits
        commits += 1
        await original()
        if commits == 2:
            raise ConnectionError("Acknowledgement lost after commit")

    monkeypatch.setattr(db_session, "commit", lost_ack)
    storage = MockStorageService()
    finished = await listening_service.run_audio_job(db_session, job.id, storage)
    assert finished.status == "succeeded"
    media = await db_session.get(MediaAsset, finished.media_asset_id)
    assert storage.files[media.storage_object_key] == wav_bytes()


@pytest.mark.asyncio
async def test_upload_transcribes_to_a_private_draft_and_preserves_original_audio(
    client, db_session, admin_auth_headers, monkeypatch
):
    from app.core.storage import get_storage
    from app.main import app
    from app.modules.admin.listening_models import ListeningAudioJob
    from app.workers.tasks import run_listening_audio_job_task
    from tests.conftest import MockStorageService

    storage = MockStorageService()
    monkeypatch.setitem(app.dependency_overrides, get_storage, lambda: storage)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    dispatch = Mock(return_value=Mock(id="transcription-task"))
    monkeypatch.setattr(run_listening_audio_job_task, "delay", dispatch)
    transcribe = Mock(return_value="Le train partira avec dix minutes de retard.")
    monkeypatch.setattr(listening_service, "transcribe_audio", transcribe)

    await db_session.commit()
    upload_id = uuid.uuid4()
    form = {"title": "Annonce de gare", "upload_id": str(upload_id)}
    files = {"file": ("gare.wav", wav_bytes(), "audio/wav")}
    response = await client.post(
        f"{ROOT}/listening-transcriptions", headers=admin_auth_headers, data=form, files=files
    )
    assert response.status_code == 202, response.text
    queued = response.json()
    assert (queued["status"], queued["operation"]) == ("queued", "transcription")
    assert queued["id"] == str(upload_id)
    assert transcribe.call_count == 0
    dispatch.assert_called_once_with(str(upload_id))

    repeated = await client.post(
        f"{ROOT}/listening-transcriptions", headers=admin_auth_headers, data=form, files=files
    )
    assert repeated.json()["stimulus_id"] == queued["stimulus_id"]
    dispatch.assert_called_once()

    job = await listening_service.run_audio_job(db_session, upload_id, storage)
    assert job.status == "succeeded", job.error_message
    transcribe.assert_called_once_with(
        wav_bytes(), "audio/wav", settings.GEMINI_TRANSCRIPTION_MODEL
    )
    assert await db_session.get(ListeningAudioJob, upload_id)
    media = await db_session.get(MediaAsset, job.media_asset_id)
    assert media and not media.is_public
    assert storage.files[media.storage_object_key] == wav_bytes()

    asset_path = f"{ROOT}/stimuli/{queued['stimulus_id']}/transcript"
    transcript = (await client.get(asset_path, headers=admin_auth_headers)).json()
    assert transcript["transcript"] == transcribe.return_value
    assert transcript["uploaded_audio"] is True
    assert transcript["attached_job_id"] == str(upload_id)

    saved = await client.put(
        asset_path,
        headers=admin_auth_headers,
        json={"expected_version": transcript["version"], "transcript": "Transcript corrigé."},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["content_text"] is None
    assert {block["audience"] for block in saved.json()["content_blocks"]} == {
        "CANDIDATE",
        "REVIEW_ONLY",
    }
    assert saved.json()["source_metadata"]["listening_audio"]["media_asset_id"] == str(media.id)
    document = await db_session.get(Stimulus, uuid.UUID(queued["stimulus_id"]))
    public = StimulusStudentResponse.model_validate(document).model_dump(mode="json")
    assert "Transcript corrigé" not in json.dumps(public)


@pytest.mark.asyncio
async def test_transcription_upload_rejects_spoofed_audio_and_requires_admin(
    client, admin_auth_headers, monkeypatch
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    form = {"title": "Annonce", "upload_id": str(uuid.uuid4())}
    files = {"file": ("gare.wav", b"not an audio file", "audio/wav")}
    denied = await client.post(f"{ROOT}/listening-transcriptions", data=form, files=files)
    assert denied.status_code == 401
    rejected = await client.post(
        f"{ROOT}/listening-transcriptions", headers=admin_auth_headers, data=form, files=files
    )
    assert rejected.status_code == 415
    assert rejected.json()["error"]["code"] == "MIME_SPOOFING_DETECTED"


@pytest.mark.asyncio
async def test_upload_audio_to_existing_transcript_pins_versions_without_transcribing(
    client, db_session, admin_auth_headers, student_auth_headers, monkeypatch
):
    from app.core.storage import get_storage
    from app.main import app
    from app.modules.admin.listening_models import ListeningAudioJob
    from tests.conftest import MockStorageService

    storage = MockStorageService()
    monkeypatch.setitem(app.dependency_overrides, get_storage, lambda: storage)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    document = await create_transcript(client, admin_auth_headers)
    target = uuid.UUID(document["id"])
    question = Question(stimulus_id=target, prompt="Quand part le train ?", status="draft")
    published = Question(stimulus_id=target, prompt="Ancienne question", status="published")
    db_session.add_all([question, published])
    await db_session.commit()
    endpoint = f"{ROOT}/stimuli/{target}/transcript"
    upload_id = uuid.uuid4()
    data = {"expected_version": "1", "upload_id": str(upload_id)}
    files = {"file": ("gare.wav", wav_bytes(), "audio/wav")}

    denied = await client.post(
        f"{endpoint}/audio", headers=student_auth_headers, data=data, files=files
    )
    assert denied.status_code == 403
    spoofed = await client.post(
        f"{endpoint}/audio",
        headers=admin_auth_headers,
        data=data,
        files={"file": ("gare.wav", b"not audio", "audio/wav")},
    )
    assert spoofed.status_code == 415
    assert not storage.files

    uploaded = await client.post(
        f"{endpoint}/audio", headers=admin_auth_headers, data=data, files=files
    )
    assert uploaded.status_code == 200, uploaded.text
    first = uploaded.json()
    assert first["version"] == 2
    assert (
        first["content_blocks"][1]["turns"][0]["text"]
        == "SECRET_SCRIPT Le train part à dix heures."
    )
    await db_session.refresh(question)
    await db_session.refresh(published)
    assert question.version == 2 and published.version == 1
    media = await db_session.get(MediaAsset, upload_id)
    assert media and not media.is_public
    assert storage.files[media.storage_object_key] == wav_bytes()
    assert await db_session.get(ListeningAudioJob, upload_id) is None
    metadata = (await client.get(endpoint, headers=admin_auth_headers)).json()
    assert metadata["audio_media_asset_id"] == str(upload_id)
    assert metadata["uploaded_audio"] is True
    repeated = await client.post(
        f"{endpoint}/audio", headers=admin_auth_headers, data=data, files=files
    )
    assert repeated.json()["version"] == 2
    assert len(storage.files) == 1

    new_data = {**data, "upload_id": str(uuid.uuid4())}
    stale = await client.post(
        f"{endpoint}/audio", headers=admin_auth_headers, data=new_data, files=files
    )
    assert stale.status_code == 409 and len(storage.files) == 1
    replaced = await client.post(
        f"{endpoint}/audio",
        headers=admin_auth_headers,
        data={**new_data, "expected_version": "2"},
        files=files,
    )
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["version"] == 3
    await db_session.refresh(question)
    await db_session.refresh(published)
    assert question.version == 3 and published.version == 1
    assert len(storage.files) == 2
    prior = await db_session.scalar(
        select(StimulusVersion).where(
            StimulusVersion.stimulus_id == target,
            StimulusVersion.version == 2,
        )
    )
    assert (
        prior.snapshot_payload["content_blocks"][0]["asset"] == first["content_blocks"][0]["asset"]
    )
