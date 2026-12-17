"""Production feedback, durable cookie sessions and immutable writing instructions."""

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.core.security import hash_token
from app.core.storage import get_storage
from app.main import app
from app.modules.auth.models import AuthRefreshSession
from app.modules.billing.credits_service import CreditsService
from app.modules.billing.enums import CreditGrantType
from app.modules.billing.learning_access import LearningAccess
from app.modules.learning.journey_models import ProductionFeedbackJob
from app.modules.learning.production_feedback import FeedbackService
from app.modules.writing.enums import CorrectionProviderType
from app.modules.writing.models import WritingSubmission, WritingTask
from app.modules.writing.providers.base import CorrectionResult
from tests.test_assessment_management import auth


@pytest.mark.asyncio
async def test_provider_exchange_uses_httponly_cookies_and_postgres_refresh_rotation(
    client, db_session, test_student
):
    exchanged = await client.post("/api/v1/auth/session", headers=auth(test_student))
    assert exchanged.status_code == 200, exchanged.text
    assert "access_token" not in exchanged.json() and exchanged.json()["id"] == str(test_student.id)
    cookies = exchanged.headers.get_list("set-cookie")
    assert any("refresh_token=" in cookie and "HttpOnly" in cookie for cookie in cookies)
    opaque = client.cookies.get("refresh_token")
    record = await db_session.scalar(
        select(AuthRefreshSession).where(AuthRefreshSession.token_hash == hash_token(opaque))
    )
    assert record and record.token_hash != opaque
    assert (await client.post("/api/v1/auth/refresh")).status_code == 403
    refreshed = await client.post(
        "/api/v1/auth/refresh", headers={"X-CSRF-Token": client.cookies.get("csrf_token")}
    )
    assert refreshed.status_code == 200, refreshed.text
    assert client.cookies.get("refresh_token") != opaque
    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": opaque})
    assert replay.status_code == 401
    assert await db_session.scalar(select(func.count()).select_from(AuthRefreshSession)) == 2


async def submitted(client, db, user):
    task = WritingTask(
        title="Rédaction",
        prompt="Présentez votre projet.",
        stimulus_text="Consigne initiale",
        min_words=1,
        max_words=100,
        duration_minutes=15,
        target_level="B1",
        is_published=True,
    )
    db.add(task)
    await db.commit()
    headers = auth(user)
    opened = await client.post(f"/api/v1/writing/tasks/{task.id}/attempts", headers=headers)
    assert opened.status_code == 201, opened.text
    attempt = opened.json()
    assert attempt["task"]["stimulus_text"] == "Consigne initiale"
    saved = await client.put(
        f"/api/v1/writing/attempts/{attempt['id']}/draft",
        headers=headers,
        json={"content": "Bonjour, voici mon projet de voyage.", "revision_number": 1},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["current_revision"] == 1
    task.prompt = "Nouveau sujet"
    task.stimulus_text = "Nouvelle consigne"
    task.version += 1
    await db.commit()
    restored = (
        await client.get(f"/api/v1/writing/attempts/{attempt['id']}", headers=headers)
    ).json()
    assert restored["task"]["prompt"] == "Présentez votre projet."
    result = await client.post(f"/api/v1/writing/attempts/{attempt['id']}/submit", headers=headers)
    assert result.status_code == 200, result.text
    return result.json(), headers


@pytest.mark.asyncio
async def test_writing_feedback_is_queued_owned_and_retried_without_double_usage(
    client, db_session, test_student, test_teacher, monkeypatch
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-configured-provider")
    submission, headers = await submitted(client, db_session, test_student)
    endpoint = f"/api/v1/writing/submissions/{submission['id']}/automated-feedback"
    denied = await client.post(endpoint, headers=auth(test_teacher), json={"confirmed": False})
    assert denied.status_code == 403
    response = await client.post(endpoint, headers=headers, json={"confirmed": False})
    assert response.status_code == 202, response.text
    repeated = await client.post(endpoint, headers=headers, json={"confirmed": False})
    assert repeated.json()["id"] == response.json()["id"]
    job = await db_session.get(ProductionFeedbackJob, uuid.UUID(response.json()["id"]))
    provider = SimpleNamespace(
        evaluate=AsyncMock(
            return_value=CorrectionResult(
                provider=CorrectionProviderType.AI,
                score=70,
                estimated_level="B1",
                comments="Retour de test",
                strengths=["Organisation claire"],
                weaknesses=["Précision à travailler"],
                recommendations=["Nouvelle production"],
                grammar=70,
                coherence=70,
                vocabulary=70,
                task_completion=70,
                syntax=70,
                spelling=70,
                register=70,
            )
        )
    )
    storage = app.dependency_overrides[get_storage]()
    await FeedbackService.process(db_session, job, storage, provider=provider)
    assert job.status == "completed" and job.result_id
    assert provider.evaluate.await_count == 1
    assert provider.evaluate.call_args.kwargs["task"].prompt == "Présentez votre projet."
    assert (await LearningAccess.decision(db_session, test_student, "ai_writing"))["remaining"] == 0
    assert (await client.post(endpoint, headers=headers, json={"confirmed": False})).json()[
        "status"
    ] == "completed"


@pytest.mark.asyncio
async def test_failed_job_restores_trial_and_keeps_submission_text(
    client, db_session, test_student, monkeypatch
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-configured-provider")
    submission, headers = await submitted(client, db_session, test_student)
    endpoint = f"/api/v1/writing/submissions/{submission['id']}/automated-feedback"
    requested = await client.post(endpoint, headers=headers, json={"confirmed": False})
    job = await db_session.get(ProductionFeedbackJob, uuid.UUID(requested.json()["id"]))
    await FeedbackService.fail(db_session, job)
    await FeedbackService.fail(db_session, job)
    assert (await LearningAccess.decision(db_session, test_student, "ai_writing"))["remaining"] == 1
    stored = await db_session.get(WritingSubmission, uuid.UUID(submission["id"]))
    assert (
        "Bonjour"
        in app.dependency_overrides[get_storage]().download_file(stored.storage_object_key).decode()
    )
    retry = await client.post(endpoint, headers=headers, json={"confirmed": False})
    assert retry.status_code == 202 and retry.json()["id"] == requested.json()["id"]


@pytest.mark.asyncio
async def test_speaking_worker_survives_core_session_refresh_and_consumes_reservation_once(
    client, db_session, test_student, monkeypatch
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-configured-provider")
    headers = auth(test_student)
    created = await client.post(
        "/api/v1/speaking/sessions",
        headers=headers,
        json={
            "session_type": "ai",
            "request_key": "worker-session",
            "topic": "Voyage",
            "level": "B2",
        },
    )
    assert created.status_code == 201, created.text
    session_id = created.json()["id"]
    await client.post(f"/api/v1/speaking/sessions/{session_id}/start", headers=headers)
    completed = await client.post(
        f"/api/v1/speaking/sessions/{session_id}/complete", headers=headers
    )
    assert completed.status_code == 200, completed.text
    job_response = await client.get(
        f"/api/v1/speaking/sessions/{session_id}/automated-feedback", headers=headers
    )
    access = await client.get(
        f"/api/v1/speaking/sessions/{session_id}/automated-feedback/access", headers=headers
    )
    assert access.status_code == 200
    assert access.json()["covered_by_session"]
    assert access.json()["credit_cost"] == 0
    job_id = uuid.UUID(job_response.json()["id"])
    # New sessions bill elapsed minutes. Recreate the legacy reservation
    # explicitly to exercise the worker's backward-compatible settlement.
    usage = await LearningAccess.consume(
        db_session, test_student, "ai_speaking", "legacy-worker-session", reserve=True
    )
    usage.target_id = uuid.UUID(session_id)
    await db_session.commit()
    assert usage.status == "reserved"
    result_id = uuid.uuid4()

    async def evaluated(db, exam_id):
        # The existing exam evaluator expires its SQLAlchemy identity map.
        db.expire_all()
        return {"status": "success", "evaluation_id": str(result_id)}

    monkeypatch.setattr("app.workers.tasks.evaluate_speaking_exam_core", evaluated)
    job = await db_session.get(ProductionFeedbackJob, job_id)
    await FeedbackService.process(db_session, job, app.dependency_overrides[get_storage]())
    assert job.status == "completed" and job.result_id == result_id
    await db_session.refresh(test_student)
    await db_session.refresh(usage)
    assert usage.status == "consumed"
    assert (await LearningAccess.decision(db_session, test_student, "ai_speaking"))[
        "remaining"
    ] == 0
    repeated = await client.post(
        f"/api/v1/speaking/sessions/{session_id}/automated-feedback",
        headers=headers,
        json={"confirmed": False},
    )
    assert repeated.status_code == 202 and repeated.json()["id"] == str(job_id)


@pytest.mark.asyncio
async def test_live_practice_and_feedback_leave_the_wallet_untouched(
    client, db_session, test_student, test_admin, monkeypatch
):
    monkeypatch.setattr(settings, "LEARNING_PAID_PACKAGES_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-configured-provider")
    headers = auth(test_student)
    await LearningAccess.consume(db_session, test_student, "ai_speaking", "included-evaluation")
    await CreditsService.grant_credits(db_session, test_student.id, 10, CreditGrantType.PURCHASE)
    await db_session.commit()

    practice = await client.get("/api/v1/students/me/access/ai_oral_practice", headers=headers)
    assert practice.json()["included_limit"] == 180
    assert practice.json()["wallet_credit_cost"] == practice.json()["credit_balance"] == 0
    evaluation = await client.get("/api/v1/students/me/access/ai_speaking", headers=headers)
    assert evaluation.json()["wallet_credit_cost"] == evaluation.json()["credit_cost"] == 2

    created = await client.post(
        "/api/v1/speaking/sessions",
        headers=headers,
        json={"session_type": "ai", "request_key": "live-practice", "topic": "Voyage"},
    )
    assert created.status_code == 201, created.text
    session_id = uuid.UUID(created.json()["id"])
    reserved = await LearningAccess.reserve_oral_connection(
        db_session, test_student, session_id, "metered-connection", 200
    )
    assert reserved == 180
    await LearningAccess.settle_oral_connection(
        db_session, test_student.id, "metered-connection", elapsed_seconds=180
    )
    session = f"/api/v1/speaking/sessions/{session_id}"
    completed = await client.post(f"{session}/complete", headers=headers)
    assert completed.status_code == 200, completed.text
    feedback = f"{session}/automated-feedback"
    assert (await client.get(f"{feedback}/access", headers=auth(test_admin))).status_code == 404
    covered = await client.get(f"{feedback}/access", headers=headers)
    assert covered.status_code == 200
    assert covered.json()["covered_by_session"] and covered.json()["allowed"]
    assert covered.json()["credit_cost"] == 0
    assert not covered.json()["requires_confirmation"]
    requested = await client.post(feedback, headers=headers, json={"confirmed": False})
    assert requested.status_code == 202, requested.text
    exhausted = await client.get("/api/v1/students/me/access/ai_oral_practice", headers=headers)
    assert exhausted.json()["remaining"] == 0
    assert not exhausted.json()["allowed"]
    denied = await client.post(
        "/api/v1/speaking/sessions",
        headers=headers,
        json={
            "session_type": "ai",
            "request_key": "expired-quota",
            "topic": "Voyage",
            "confirm_credit_spend": True,
        },
    )
    assert denied.status_code == 402
    assert await CreditsService.get_balance(db_session, test_student.id) == 10
