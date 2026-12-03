"""Admin-wide background AI job visibility and safe lifecycle controls."""

import datetime
import uuid
from unittest.mock import Mock

from app.core.config import settings
from app.modules.admin import listening_service
from app.modules.admin.ai_question_service import AIQuestionGenerationService
from app.modules.admin.listening_models import ListeningAudioJob
from app.modules.admin.models import AIGenerationJob
from app.modules.assessments.models import Stimulus
from app.modules.learning.journey_models import ProductionFeedbackJob
from app.modules.speaking.enums import SpeakingExamState
from app.modules.speaking.models import SpeakingExam
from app.workers.tasks import run_listening_audio_job_task

ROOT = "/api/v1/admin/ai-jobs"


async def add_audio_job(db, status="queued", current_version=1):
    stimulus = Stimulus(
        title="Train en retard",
        modality="listening",
        version=current_version,
        content_hash=uuid.uuid4().hex,
    )
    db.add(stimulus)
    await db.flush()
    job = ListeningAudioJob(
        stimulus_id=stimulus.id,
        stimulus_version=1,
        status=status,
        request_payload={"model": "gemini-3.8-flash-tts", "transcript": "PRIVATE_SCRIPT"},
    )
    db.add(job)
    await db.commit()
    return job


async def test_console_unifies_jobs_and_limits_access(
    client, db_session, admin_auth_headers, student_auth_headers, test_student
):
    audio = await add_audio_job(db_session, status="failed")
    question = AIGenerationJob(
        modality="reading",
        target_cefr="B2",
        requested_count=2,
        status="queued",
        request_payload={"topic": "PRIVATE_TOPIC"},
    )
    writing = ProductionFeedbackJob(
        user_id=test_student.id, feature="ai_writing", entity_id=uuid.uuid4(), status="processing"
    )
    speaking = ProductionFeedbackJob(
        user_id=test_student.id, feature="ai_speaking", entity_id=uuid.uuid4(), status="completed"
    )
    legacy_exam = SpeakingExam(student_id=test_student.id, status=SpeakingExamState.EVALUATED)
    db_session.add_all([question, writing, speaking, legacy_exam])
    await db_session.commit()

    assert (await client.get(ROOT)).status_code == 401
    assert (await client.get(ROOT, headers=student_auth_headers)).status_code == 403
    response = await client.get(ROOT, headers=admin_auth_headers)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total"] == 5
    by_id = {item["id"]: item for item in payload["items"]}
    assert by_id[str(audio.id)]["title"] == "Train en retard"
    assert by_id[str(audio.id)]["can_retry"]
    assert by_id[str(question.id)]["can_cancel"]
    assert by_id[str(writing.id)]["status"] == "running"
    assert by_id[str(speaking.id)]["status"] == "succeeded"
    assert by_id[str(legacy_exam.id)]["kind"] == "speaking_feedback"
    assert all(not by_id[str(job.id)]["can_retry"] for job in (writing, speaking, legacy_exam))
    assert "PRIVATE_SCRIPT" not in response.text and "PRIVATE_TOPIC" not in response.text

    filtered = await client.get(
        f"{ROOT}?kind=speaking_feedback&status=succeeded&page=2&page_size=1",
        headers=admin_auth_headers,
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 2
    assert len(filtered.json()["items"]) == 1
    unsupported = await client.post(
        f"{ROOT}/writing_feedback/{writing.id}/retry", headers=admin_auth_headers
    )
    assert unsupported.status_code == 422


async def test_audio_can_be_cancelled_then_retried_without_restarting_a_current_job(
    client, db_session, admin_auth_headers, monkeypatch
):
    from tests.conftest import MockStorageService

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-only")
    dispatch = Mock(return_value=Mock(id="retry-task"))
    monkeypatch.setattr(run_listening_audio_job_task, "delay", dispatch)
    audio = await add_audio_job(db_session)
    url = f"{ROOT}/listening_audio/{audio.id}"
    response = await client.post(f"{url}/cancel", headers=admin_auth_headers)
    assert response.status_code == 200 and response.json()["status"] == "cancelled"
    assert (
        await listening_service.run_audio_job(db_session, audio.id, MockStorageService())
    ).status == "cancelled"
    dispatch.assert_not_called()

    retry = await client.post(f"{url}/retry", headers=admin_auth_headers)
    assert retry.status_code == 202 and retry.json()["status"] == "queued"
    dispatch.assert_called_once_with(str(audio.id))
    await db_session.refresh(audio)
    assert audio.completed_at is None and audio.celery_task_id == "retry-task"
    assert audio.request_payload["transcript"] == "PRIVATE_SCRIPT"
    assert (await client.post(f"{url}/retry", headers=admin_auth_headers)).status_code == 409
    audio.status = "running"
    audio.started_at = datetime.datetime.now(datetime.UTC)
    await db_session.commit()
    assert (await client.post(f"{url}/cancel", headers=admin_auth_headers)).status_code == 409

    outdated = await add_audio_job(db_session, status="failed", current_version=2)
    assert (
        await client.post(f"{ROOT}/listening_audio/{outdated.id}/retry", headers=admin_auth_headers)
    ).status_code == 409


async def test_question_cancel_is_terminal_and_console_can_redispatch_failed_queue(
    client, db_session, admin_auth_headers, monkeypatch
):
    from app.workers.tasks import run_ai_question_generation_job_task

    question = AIGenerationJob(
        modality="reading", target_cefr="B2", requested_count=1, status="queued"
    )
    db_session.add(question)
    await db_session.commit()
    url = f"{ROOT}/question_generation/{question.id}"
    response = await client.post(f"{url}/cancel", headers=admin_auth_headers)
    assert response.status_code == 200 and response.json()["status"] == "cancelled"
    job = await AIQuestionGenerationService.run_generation_job(db_session, question.id)
    assert AIQuestionGenerationService._serialize_job(job).is_terminal

    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    dispatch = Mock(side_effect=RuntimeError("SECRET_BROKER"))
    monkeypatch.setattr(run_ai_question_generation_job_task, "apply_async", dispatch)
    first = await client.post(f"{url}/retry", headers=admin_auth_headers)
    assert first.status_code == 202 and first.json()["error_message"]
    assert "SECRET_BROKER" not in first.text
    dispatch.side_effect = None
    second = await client.post(f"{url}/retry", headers=admin_auth_headers)
    assert second.status_code == 202 and second.json()["error_message"] is None
    await db_session.refresh(question)
    assert question.celery_task_id == dispatch.call_args.kwargs["task_id"]
    expired_delivery = await AIQuestionGenerationService.run_generation_job(
        db_session, question.id, task_id=dispatch.call_args_list[0].kwargs["task_id"]
    )
    assert expired_delivery.status == "queued"
    assert dispatch.call_count == 2
