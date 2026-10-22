"""Tests for the public anonymous adaptive diagnostic flow."""

from __future__ import annotations

import datetime
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.main import app
from app.modules.assessments.enums import (
    AssessmentType,
    AttemptStatus,
    NavigationPolicy,
    QuestionType,
    ScoringPolicy,
)
from app.modules.assessments.models import (
    Assessment,
    Attempt,
    GuestSession,
    Question,
    QuestionOption,
    QuestionSkillTag,
    Skill,
)
from app.modules.learning.models import Mistake, StudentSkill
from app.modules.users.models import User

DIAGNOSTIC_CONFIG = {
    "min_items": 5,
    "max_items": 8,
    "anchor_items": 2,
    "se_stop": 1.5,
}


async def _make_question(db_session: AsyncSession, index: int) -> Question:
    skill = Skill(
        code=f"RSN-{uuid.uuid4().hex[:8]}",
        name="Reading reasoning",
        domain="reasoning",
        category=None,
        is_assessable=True,
        is_active=True,
    )
    db_session.add(skill)
    question = Question(
        prompt=f"Public diagnostic question {uuid.uuid4().hex[:6]}",
        question_type=QuestionType.SINGLE_CHOICE,
        response_type="single_choice",
        target_cefr="A2" if index < 3 else "B1" if index < 6 else "B2",
        difficulty=2 + (index % 4),
        points=1,
        status="published",
        version=1,
    )
    db_session.add(question)
    await db_session.flush()
    db_session.add(QuestionSkillTag(question_id=question.id, skill_id=skill.id, role="primary"))
    db_session.add_all(
        [
            QuestionOption(question_id=question.id, content="A", order_index=0, is_correct=True),
            QuestionOption(question_id=question.id, content="B", order_index=1, is_correct=False),
        ]
    )
    await db_session.flush()
    return question


async def _seed_diagnostic(
    db_session: AsyncSession,
    *,
    max_attempts: int = 1,
    published: bool = True,
    questions: int = 9,
) -> Assessment:
    assessment = Assessment(
        title="Diagnostic public — Lecture",
        description="Diagnostic gratuit",
        assessment_type=AssessmentType.READING,
        duration_seconds=900,
        navigation_policy=NavigationPolicy.LINEAR,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        max_attempts=max_attempts,
        pass_percentage=60,
        is_published=published,
        is_diagnostic=True,
        adaptive_config=DIAGNOSTIC_CONFIG,
        version=1,
    )
    db_session.add(assessment)
    await db_session.flush()
    for index in range(questions):
        await _make_question(db_session, index)
    await db_session.commit()
    await db_session.refresh(assessment)
    return assessment


def _csrf_headers(client: AsyncClient, value: str | None = None) -> dict[str, str]:
    token = value if value is not None else client.cookies.get("csrf_token")
    return {"X-CSRF-Token": token} if token else {}


async def _bootstrap(client: AsyncClient) -> dict:
    response = await client.post("/api/v1/guest/session")
    assert response.status_code in (200, 201), response.text
    return response.json()


async def _start(client: AsyncClient, headers: dict[str, str] | None = None):
    request_headers = {**_csrf_headers(client), **(headers or {})}
    return await client.post("/api/v1/guest/diagnostic/attempts", headers=request_headers)


async def _answer_until_finished(client: AsyncClient, attempt_id: str) -> dict:
    last_question_id: str | None = None
    for _ in range(20):
        response = await client.post(
            f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next",
            headers=_csrf_headers(client),
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        if payload["finished"]:
            return payload
        question = payload["question"]
        assert question["id"] != last_question_id
        last_question_id = question["id"]
        answer = await client.put(
            f"/api/v1/guest/diagnostic/attempts/{attempt_id}/answers/{question['id']}",
            headers=_csrf_headers(client),
            json={"selected_option_id": question["options"][0]["id"]},
        )
        assert answer.status_code == 200, answer.text
    pytest.fail("diagnostic did not finish within the safety bound")


def _second_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


# ---------------------------------------------------------------------------
# Session bootstrap
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_bootstrap_issues_httponly_guest_cookie_and_readable_csrf(
    client: AsyncClient,
) -> None:
    response = await client.post("/api/v1/guest/session")
    assert response.status_code == 201, response.text
    set_cookies = response.headers.get_list("set-cookie")
    guest_cookie = next(c for c in set_cookies if c.startswith("guest_session="))
    csrf_cookie = next(c for c in set_cookies if c.startswith("csrf_token="))
    assert "HttpOnly" in guest_cookie
    assert "HttpOnly" not in csrf_cookie
    assert "Path=/" in guest_cookie
    body = response.json()
    assert "expires_at" in body


@pytest.mark.asyncio
async def test_bootstrap_is_idempotent_for_a_valid_session(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _bootstrap(client)
    first_id = client.cookies.get("guest_session")

    second = await client.post("/api/v1/guest/session")
    assert second.status_code == 200, second.text
    assert client.cookies.get("guest_session") == first_id
    total = await db_session.scalar(select(func.count(GuestSession.id)))
    assert total == 1


@pytest.mark.asyncio
async def test_bootstrap_replaces_an_expired_session(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _bootstrap(client)
    old_id = uuid.UUID(client.cookies.get("guest_session"))
    guest = await db_session.get(GuestSession, old_id)
    assert guest is not None
    guest.expires_at = datetime.datetime.now(datetime.UTC) - datetime.timedelta(minutes=1)
    await db_session.commit()

    renewed = await client.post("/api/v1/guest/session")
    assert renewed.status_code == 201, renewed.text
    assert client.cookies.get("guest_session") != str(old_id)


@pytest.mark.asyncio
async def test_bootstrap_replaces_a_forged_cookie(client: AsyncClient) -> None:
    forged = str(uuid.uuid4())
    client.cookies.set("guest_session", forged)
    response = await client.post("/api/v1/guest/session")
    assert response.status_code == 201, response.text
    issued = next(
        cookie
        for cookie in response.headers.get_list("set-cookie")
        if cookie.startswith("guest_session=")
    )
    assert forged not in issued


@pytest.mark.asyncio
async def test_bootstrap_expiry_matches_configured_ttl(client: AsyncClient) -> None:
    body = await _bootstrap(client)
    expires_at = datetime.datetime.fromisoformat(body["expires_at"])
    now = datetime.datetime.now(datetime.UTC)
    assert now < expires_at <= now + datetime.timedelta(hours=25)


# ---------------------------------------------------------------------------
# Public overview
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_overview_exposes_published_diagnostic_without_session(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    assessment = await _seed_diagnostic(db_session)
    response = await client.get("/api/v1/guest/diagnostic")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["assessment_id"] == str(assessment.id)
    assert body["title"] == assessment.title
    assert body["min_items"] == DIAGNOSTIC_CONFIG["min_items"]
    assert body["max_items"] == DIAGNOSTIC_CONFIG["max_items"]


@pytest.mark.asyncio
async def test_overview_returns_404_without_a_published_diagnostic(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session, published=False)
    response = await client.get("/api/v1/guest/diagnostic")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DIAGNOSTIC_NOT_AVAILABLE"


# ---------------------------------------------------------------------------
# Session enforcement
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_start_requires_a_guest_session(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    response = await client.post("/api/v1/guest/diagnostic/attempts")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "GUEST_SESSION_REQUIRED"


@pytest.mark.asyncio
async def test_start_rejects_an_unknown_guest_session(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    client.cookies.set("guest_session", str(uuid.uuid4()))
    client.cookies.set("csrf_token", "test-csrf")
    response = await _start(client, {"X-CSRF-Token": "test-csrf"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "GUEST_SESSION_INVALID"


@pytest.mark.asyncio
async def test_start_rejects_an_expired_guest_session(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    guest = GuestSession(
        expires_at=datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=1)
    )
    db_session.add(guest)
    await db_session.commit()
    await db_session.refresh(guest)
    client.cookies.set("guest_session", str(guest.id))
    client.cookies.set("csrf_token", "test-csrf")
    response = await _start(client, {"X-CSRF-Token": "test-csrf"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "GUEST_SESSION_EXPIRED"


# ---------------------------------------------------------------------------
# Attempt lifecycle
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_start_creates_guest_owned_attempt(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    response = await _start(client)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "started"
    assert body["user_id"] is None

    attempt = await db_session.get(Attempt, uuid.UUID(body["id"]))
    assert attempt is not None
    assert attempt.user_id is None
    assert str(attempt.guest_session_id) == client.cookies.get("guest_session")


@pytest.mark.asyncio
async def test_start_resumes_the_single_inflight_attempt(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    first = await _start(client)
    second = await _start(client)
    assert first.status_code == second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    total = await db_session.scalar(select(func.count(Attempt.id)))
    assert total == 1


@pytest.mark.asyncio
async def test_start_uses_server_side_expiry(client: AsyncClient, db_session: AsyncSession) -> None:
    assessment = await _seed_diagnostic(db_session)
    await _bootstrap(client)
    body = (await _start(client)).json()
    started_at = datetime.datetime.fromisoformat(body["started_at"])
    expires_at = datetime.datetime.fromisoformat(body["expires_at"])
    assert expires_at - started_at == datetime.timedelta(seconds=assessment.duration_seconds)
    assert body["remaining_seconds"] > 0


@pytest.mark.asyncio
async def test_next_delivers_first_anchor_and_is_refresh_safe(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]

    first = await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next",
        headers=_csrf_headers(client),
    )
    assert first.status_code == 200, first.text
    payload = first.json()
    assert payload["finished"] is False
    assert payload["order_index"] == 0
    assert payload["progress"]["min_items"] == DIAGNOSTIC_CONFIG["min_items"]

    again = await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next",
        headers=_csrf_headers(client),
    )
    assert again.json()["question"]["id"] == payload["question"]["id"]


@pytest.mark.asyncio
async def test_answer_is_saved_without_leaking_correctness(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    question = (
        await client.post(
            f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next",
            headers=_csrf_headers(client),
        )
    ).json()["question"]

    answer = await client.put(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/answers/{question['id']}",
        headers=_csrf_headers(client),
        json={"selected_option_id": question["options"][0]["id"]},
    )
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert "is_correct" not in body
    assert "explanation" not in body

    state = await client.get(f"/api/v1/guest/diagnostic/attempts/{attempt_id}")
    assert state.status_code == 200
    assert state.json()["answered_count"] == 1
    assert str(question["id"]) in state.json()["answers"]


@pytest.mark.asyncio
async def test_answer_rejects_a_question_outside_the_delivery_log(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    response = await client.put(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/answers/{uuid.uuid4()}",
        headers=_csrf_headers(client),
        json={"selected_option_id": None},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_QUESTION"


@pytest.mark.asyncio
async def test_full_flow_finishes_locked_and_scores_server_side(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]

    finished = await _answer_until_finished(client, attempt_id)
    assert finished["finished"] is True
    assert finished["question"] is None

    submit = await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/submit",
        headers=_csrf_headers(client),
    )
    assert submit.status_code == 200, submit.text
    body = submit.json()
    assert body["completed"] is True
    assert body["results_locked"] is True
    assert body["results_require_account"] is True
    assert "score" not in body

    results = await client.get(f"/api/v1/guest/diagnostic/attempts/{attempt_id}/results")
    assert results.status_code == 403
    assert results.json()["error"]["code"] == "RESULTS_REQUIRE_ACCOUNT"

    attempt = await db_session.get(Attempt, uuid.UUID(attempt_id))
    assert attempt is not None
    assert attempt.status == AttemptStatus.SUBMITTED
    assert attempt.user_id is None

    from app.modules.assessments.models import AttemptScore

    score = await db_session.scalar(
        select(AttemptScore).where(AttemptScore.attempt_id == attempt.id)
    )
    assert score is not None
    assert score.estimated_level in {"A2", "B1", "B2"}


@pytest.mark.asyncio
async def test_guest_submit_is_idempotent(client: AsyncClient, db_session: AsyncSession) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)

    first = await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/submit",
        headers=_csrf_headers(client),
    )
    second = await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/submit",
        headers=_csrf_headers(client),
    )
    assert first.status_code == second.status_code == 200
    assert first.json()["status"] == second.json()["status"] == "submitted"
    assert second.json()["completed"] is True


@pytest.mark.asyncio
async def test_guest_cannot_restart_after_submission(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session, max_attempts=1)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)

    restart = await _start(client)
    assert restart.status_code == 400
    assert restart.json()["error"]["code"] == "MAX_ATTEMPTS_REACHED"


@pytest.mark.asyncio
async def test_guest_cannot_answer_after_submission(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)

    attempt = await db_session.get(Attempt, uuid.UUID(attempt_id))
    assert attempt is not None
    from app.modules.assessments.models import AttemptDeliveredItem

    delivered = await db_session.scalar(
        select(AttemptDeliveredItem).where(AttemptDeliveredItem.attempt_id == attempt.id)
    )
    assert delivered is not None
    response = await client.put(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/answers/{delivered.question_id}",
        headers=_csrf_headers(client),
        json={"selected_option_id": None},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "ATTEMPT_ALREADY_SUBMITTED"


@pytest.mark.asyncio
async def test_expired_guest_attempt_cannot_advance(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    attempt = await db_session.get(Attempt, uuid.UUID(attempt_id))
    assert attempt is not None
    attempt.expires_at = datetime.datetime.now(datetime.UTC) - datetime.timedelta(seconds=5)
    await db_session.commit()

    response = await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next",
        headers=_csrf_headers(client),
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "ATTEMPT_EXPIRED"

    subsequent = await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next",
        headers=_csrf_headers(client),
    )
    assert subsequent.status_code == 200
    assert subsequent.json()["finished"] is True


@pytest.mark.asyncio
async def test_guest_submission_creates_no_learning_rows(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)

    mistakes = await db_session.scalar(select(func.count(Mistake.id)))
    skills = await db_session.scalar(select(func.count(StudentSkill.id)))
    assert mistakes == 0
    assert skills == 0


# ---------------------------------------------------------------------------
# Ownership and CSRF
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_another_guest_cannot_answer_or_read_state(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    question = (
        await client.post(
            f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next",
            headers=_csrf_headers(client),
        )
    ).json()["question"]

    async with _second_client() as intruder:
        await _bootstrap(intruder)
        state = await intruder.get(f"/api/v1/guest/diagnostic/attempts/{attempt_id}")
        assert state.status_code == 403
        assert state.json()["error"]["code"] == "FORBIDDEN_RESOURCE"

        answer = await intruder.put(
            f"/api/v1/guest/diagnostic/attempts/{attempt_id}/answers/{question['id']}",
            headers=_csrf_headers(intruder),
            json={"selected_option_id": question["options"][0]["id"]},
        )
        assert answer.status_code == 403

        submit = await intruder.post(
            f"/api/v1/guest/diagnostic/attempts/{attempt_id}/submit",
            headers=_csrf_headers(intruder),
        )
        assert submit.status_code == 403

        results = await intruder.get(f"/api/v1/guest/diagnostic/attempts/{attempt_id}/results")
        assert results.status_code == 403


@pytest.mark.asyncio
async def test_guest_mutations_require_csrf(client: AsyncClient, db_session: AsyncSession) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]

    response = await client.post(f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_TOKEN_MISSING"


@pytest.mark.asyncio
async def test_guest_mutations_reject_a_mismatched_csrf_token(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]

    response = await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next",
        headers={"X-CSRF-Token": "forged-token"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_VALIDATION_FAILED"


@pytest.mark.asyncio
async def test_bearer_authenticated_start_is_user_owned_and_csrf_free(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    token = create_access_token(subject=test_student.id, role=test_student.role.value)
    response = await client.post(
        "/api/v1/guest/diagnostic/attempts",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200, response.text
    attempt = await db_session.get(Attempt, uuid.UUID(response.json()["id"]))
    assert attempt is not None
    assert attempt.user_id == test_student.id
    assert attempt.guest_session_id is None


@pytest.mark.asyncio
async def test_authenticated_user_can_unlock_results_for_user_owned_attempt(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    token = create_access_token(subject=test_student.id, role=test_student.role.value)
    headers = {"Authorization": f"Bearer {token}"}
    attempt_id = (await client.post("/api/v1/guest/diagnostic/attempts", headers=headers)).json()[
        "id"
    ]

    for _ in range(20):
        step = await client.post(
            f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next", headers=headers
        )
        assert step.status_code == 200, step.text
        payload = step.json()
        if payload["finished"]:
            break
        question = payload["question"]
        await client.put(
            f"/api/v1/guest/diagnostic/attempts/{attempt_id}/answers/{question['id']}",
            headers=headers,
            json={"selected_option_id": question["options"][0]["id"]},
        )
    else:
        pytest.fail("diagnostic did not finish")

    results = await client.get(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/results", headers=headers
    )
    assert results.status_code == 200, results.text
    body = results.json()
    assert body["score"]["estimated_level"] in {"A2", "B1", "B2"}
    assert body["user_id"] == str(test_student.id)
