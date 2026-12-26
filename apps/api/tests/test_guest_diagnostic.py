"""Tests for the public anonymous adaptive diagnostic flow."""

from __future__ import annotations

import datetime
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.main import app
from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.admin.models import SkillModality, TaxonomyVersion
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
    AttemptScore,
    GuestSession,
    Question,
    QuestionOption,
    QuestionSkillTag,
    Skill,
    Stimulus,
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
    taxonomy = await db_session.scalar(
        select(TaxonomyVersion).where(TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE)
    )
    if taxonomy is None:
        taxonomy = TaxonomyVersion(
            version="test-reading-diagnostic",
            name="Diagnostic test catalog",
            status=TaxonomyLifecycleStatus.ACTIVE,
        )
        db_session.add(taxonomy)
        await db_session.flush()
    skill = Skill(
        taxonomy_version_id=taxonomy.id,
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
    db_session.add(SkillModality(skill_id=skill.id, modality="reading"))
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


async def _answer_until_finished(
    client: AsyncClient, attempt_id: str, *, option_index: int = 0
) -> dict:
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
            json={"selected_option_id": question["options"][option_index]["id"]},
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
    assert body["resume_window_hours"] == 24
    assert body["attempts_remaining"] == 2
    assert body["listening_available"] is False
    assert body["estimated_completion_time_minutes"] == DIAGNOSTIC_CONFIG["max_items"]
    assert body["combined_estimated_minutes"] > body["estimated_completion_time_minutes"]
    assert body["active_attempt_id"] is None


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
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    body = (await _start(client)).json()
    started_at = datetime.datetime.fromisoformat(body["started_at"])
    expires_at = datetime.datetime.fromisoformat(body["expires_at"])
    assert expires_at - started_at == datetime.timedelta(hours=24)
    assert body["remaining_seconds"] > 0


@pytest.mark.asyncio
async def test_validated_diagnostic_answer_is_final_but_retry_is_idempotent(client, db_session):
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    step = await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next", headers=_csrf_headers(client)
    )
    question = step.json()["question"]
    endpoint = f"/api/v1/guest/diagnostic/attempts/{attempt_id}/answers/{question['id']}"
    answer = {"selected_option_id": question["options"][0]["id"]}
    first = await client.put(endpoint, headers=_csrf_headers(client), json=answer)
    retried = await client.put(endpoint, headers=_csrf_headers(client), json=answer)
    assert first.status_code == retried.status_code == 200
    assert first.json()["id"] == retried.json()["id"]
    changed = await client.put(
        endpoint,
        headers=_csrf_headers(client),
        json={"selected_option_id": question["options"][1]["id"]},
    )
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "DIAGNOSTIC_ANSWER_FINAL"
    state = await client.get(f"/api/v1/guest/diagnostic/attempts/{attempt_id}")
    assert state.json()["answered_count"] == 1


@pytest.mark.asyncio
async def test_overview_identifies_only_the_owners_resumable_attempt(client, db_session):
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    started = (await _start(client)).json()
    overview = (await client.get("/api/v1/guest/diagnostic")).json()
    assert overview["active_attempt_id"] == started["id"]
    assert overview["last_result_id"] is None
    async with _second_client() as other:
        public = (await other.get("/api/v1/guest/diagnostic")).json()
        assert public["active_attempt_id"] is None
    resumed = (await _start(client)).json()
    assert resumed["id"] == started["id"]
    assert resumed["expires_at"] == started["expires_at"]


@pytest.mark.asyncio
async def test_publishing_a_new_definition_preserves_the_ongoing_reading_attempt(
    client, db_session
):
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    first = (await _start(client)).json()
    newer = await _seed_diagnostic(db_session)
    overview = (await client.get("/api/v1/guest/diagnostic")).json()
    assert overview["assessment_id"] == str(newer.id)
    assert overview["active_attempt_id"] == first["id"]
    resumed = (await _start(client)).json()
    assert resumed["id"] == first["id"]
    assert resumed["expires_at"] == first["expires_at"]
    assert await db_session.scalar(select(func.count(Attempt.id))) == 1


@pytest.mark.asyncio
async def test_refresh_keeps_the_delivered_question_projection_after_a_bank_edit(
    client, db_session
):
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    endpoint = f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next"
    first = (await client.post(endpoint, headers=_csrf_headers(client))).json()
    question = await db_session.get(Question, uuid.UUID(first["question"]["id"]))
    question.prompt = "An edited question must not replace the delivered one"
    question.difficulty = 5
    await db_session.commit()
    resumed = (await client.post(endpoint, headers=_csrf_headers(client))).json()
    assert resumed["question"] == first["question"]


@pytest.mark.asyncio
async def test_diagnostic_can_be_retaken_immediately_despite_legacy_assessment_quota(
    client, db_session
):
    await _seed_diagnostic(db_session, max_attempts=1)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)
    overview = (await client.get("/api/v1/guest/diagnostic")).json()
    assert overview["last_result_id"] == attempt_id
    assert overview["attempts_remaining"] == 1
    next_attempt = await _start(client)
    assert next_attempt.status_code == 200, next_attempt.text
    assert next_attempt.json()["id"] != attempt_id


@pytest.mark.asyncio
async def test_publishing_another_diagnostic_does_not_reset_the_retry(client, db_session):
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)
    newer = await _seed_diagnostic(db_session)
    overview = (await client.get("/api/v1/guest/diagnostic")).json()
    assert overview["assessment_id"] == str(newer.id)
    assert overview["last_result_id"] == attempt_id
    assert (await _start(client)).status_code == 409


@pytest.mark.asyncio
async def test_incomplete_submission_has_no_level_no_cooldown_and_no_learning(
    client, db_session, test_student
):
    await _seed_diagnostic(db_session)
    auth = {
        "Authorization": f"Bearer {create_access_token(subject=test_student.id, role=test_student.role.value)}"
    }
    started = await _start(client, auth)
    attempt_id = started.json()["id"]
    submitted = await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/submit", headers=auth
    )
    assert submitted.status_code == 200
    assert submitted.json()["completed"] is False
    score = await db_session.scalar(
        select(AttemptScore).where(AttemptScore.attempt_id == uuid.UUID(attempt_id))
    )
    assert score.estimated_level is None
    assert score.is_passed is None
    assert await db_session.scalar(select(func.count(StudentSkill.id))) == 0
    result = await client.get(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/results", headers=auth
    )
    assert result.status_code == 200, result.text
    assert result.json()["diagnostic"]["complete"] is False
    assert result.json()["strengths"] == result.json()["weaknesses"] == []
    assert result.json()["recommended_exercises"] == []
    dashboard = await client.get("/api/v1/students/me/journey", headers=auth)
    assert dashboard.status_code == 200, dashboard.text
    assert dashboard.json()["reading_diagnostic"] is None
    assert (await _start(client, auth)).status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize("shared_skill", [False, True])
async def test_dashboard_uses_evidence_from_the_claimed_reading_report(
    client, db_session, test_student, shared_skill
):
    await _seed_diagnostic(db_session)
    skill = await db_session.scalar(select(Skill).order_by(Skill.id).limit(1))
    if shared_skill:
        await db_session.execute(update(QuestionSkillTag).values(skill_id=skill.id))
        await db_session.commit()
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id, option_index=1)
    auth = {
        "Authorization": f"Bearer {create_access_token(subject=test_student.id, role=test_student.role.value)}"
    }
    before = await client.get("/api/v1/students/me/journey", headers=auth)
    assert before.status_code == 200, before.text
    assert before.json()["reading_diagnostic"] is None
    claim = await client.post("/api/v1/guest/claim", headers=auth)
    assert claim.status_code == 200
    result = await client.get(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/results", headers=auth
    )
    assert result.status_code == 200, result.text
    data = result.json()
    report = data["diagnostic"]
    assert report["complete"] is True
    assert report["scope"] == "reading"
    assert report["unassessed_modalities"] == ["listening", "writing", "speaking"]
    assert report["assessed_skills"]
    after = await client.get("/api/v1/students/me/journey", headers=auth)
    assert after.status_code == 200, after.text
    assert after.json()["reading_diagnostic"] == {
        "attempt_id": attempt_id,
        "estimated_level_label": report["estimated_level_label"],
        "practice_priorities": (
            [{"skill_id": str(skill.id), "skill_name": skill.name}] if shared_skill else []
        ),
    }
    assert all(item["state"] == "not_assessed" for item in after.json()["coverage"][1:])
    if shared_skill:
        assert data["weaknesses"] == [f"{skill.name} (0%)"]
        assert report["assessed_skills"][0]["independent_documents"] >= 2
    else:
        assert all(
            s["question_count"] == 1 and s["evidence_label"] == "À confirmer par la pratique"
            for s in report["assessed_skills"]
        )
        assert data["strengths"] == data["weaknesses"] == []


@pytest.mark.asyncio
async def test_insufficient_bank_prevents_a_diagnostic_start(client, db_session):
    await _seed_diagnostic(db_session, questions=4)
    await _bootstrap(client)
    result = await _start(client)
    assert result.status_code == 409
    assert result.json()["error"]["code"] == "DIAGNOSTIC_BANK_INSUFFICIENT"
    assert await db_session.scalar(select(func.count(Attempt.id))) == 0


@pytest.mark.asyncio
async def test_diagnostic_asset_access_requires_ownership_and_delivery(
    client, db_session, monkeypatch
):
    from app.modules.assessments import guest_router
    from app.modules.assessments.bank_schemas import ResolvedBankAssetList

    await _seed_diagnostic(db_session)
    stimulus = Stimulus(
        title="Document candidat",
        modality="reading",
        content_text="Annonce",
        content_hash=uuid.uuid4().hex,
    )
    db_session.add(stimulus)
    await db_session.flush()
    questions = list((await db_session.scalars(select(Question))).all())
    for index, question in enumerate(questions):
        question.stimulus_id = stimulus.id
        question.difficulty = 2 if index < 2 else 5
    await db_session.commit()
    calls = []

    async def resolve(db, storage, question, page, page_size):
        calls.append(uuid.UUID(question["documents"][0]["id"]))
        return ResolvedBankAssetList(items=[], total=0, page=page, page_size=page_size)

    monkeypatch.setattr(guest_router, "resolve_document_assets", resolve)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    step = await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next", headers=_csrf_headers(client)
    )
    question_id = step.json()["question"]["id"]
    delivered_ids = {q["id"] for q in step.json()["questions"]}
    assert len(delivered_ids) == 1
    endpoint = f"/api/v1/guest/diagnostic/attempts/{attempt_id}/questions/{question_id}/assets"
    allowed = await client.get(endpoint)
    assert allowed.status_code == 200, allowed.text
    assert calls == [stimulus.id]
    other_question = next(q for q in questions if str(q.id) not in delivered_ids)
    missing = await client.get(endpoint.replace(question_id, str(other_question.id)))
    assert missing.status_code == 404
    async with _second_client() as other:
        await _bootstrap(other)
        forbidden = await other.get(endpoint)
        assert forbidden.status_code == 403
    assert calls == [stimulus.id]


@pytest.mark.asyncio
async def test_default_diagnostic_is_seeded_once_only_when_published_content_is_ready(db_session):
    from app.modules.assessments.diagnostic_seed import ensure_reading_diagnostic

    assert await ensure_reading_diagnostic(db_session) is None
    for index in range(12):
        await _make_question(db_session, index)
    first = await ensure_reading_diagnostic(db_session)
    assert first is not None
    assert first.adaptive_config["min_items"] == 10
    assert first.adaptive_config["max_items"] == 15
    assert first.max_attempts is None
    again = await ensure_reading_diagnostic(db_session)
    assert again.id == first.id
    assert await db_session.scalar(select(func.count(Assessment.id))) == 1
    first.is_published = False
    await db_session.flush()
    assert await ensure_reading_diagnostic(db_session) is None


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
async def test_guest_cannot_restart_after_two_completed_attempts(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await _seed_diagnostic(db_session, max_attempts=1)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)

    second = await _start(client)
    await _answer_until_finished(client, second.json()["id"])
    restart = await _start(client)
    assert restart.status_code == 409
    assert restart.json()["error"]["code"] == "DIAGNOSTIC_ATTEMPTS_EXHAUSTED"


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
    assert response.status_code == 200
    assert response.json()["finished"] is True
    assert response.json()["question"] is None
    completion = await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/submit", headers=_csrf_headers(client)
    )
    assert completion.json()["completed"] is False
    score = await db_session.scalar(
        select(AttemptScore).where(AttemptScore.attempt_id == uuid.UUID(attempt_id))
    )
    assert score.estimated_level is None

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


@pytest.mark.asyncio
async def test_student_reselects_combined_format_after_reading_then_exhausts_retry(
    client, db_session, test_student
):
    await _seed_diagnostic(db_session)
    client.headers["Authorization"] = (
        f"Bearer {create_access_token(subject=test_student.id, role=test_student.role.value)}"
    )
    path = "/api/v1/guest/diagnostic"
    first = (await _start(client)).json()["id"]
    await _answer_until_finished(client, first)
    assert (await client.get(path)).json()["attempts_remaining"] == 1

    stimulus = Stimulus(
        title="Annonce",
        modality="listening",
        content_hash=uuid.uuid4().hex,
        content_blocks=[
            {
                "type": "audio",
                "audience": "CANDIDATE",
                "asset": {"id": "missing-recording", "revision": 1},
            }
        ],
    )
    db_session.add(stimulus)
    await db_session.flush()
    listening = []
    for i in range(DIAGNOSTIC_CONFIG["min_items"]):
        question = await _make_question(db_session, i)
        question.stimulus_id = stimulus.id
        question.target_cefr = "C2"
        skill_id = await db_session.scalar(
            select(QuestionSkillTag.skill_id).where(QuestionSkillTag.question_id == question.id)
        )
        db_session.add(SkillModality(skill_id=skill_id, modality="listening"))
        listening.append(question)
    await db_session.commit()
    assert not (await client.get(path)).json()["listening_available"]
    blocked = await client.post(f"{path}/attempts", json={"format": "ce_co"})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "DIAGNOSTIC_LISTENING_UNAVAILABLE"
    stimulus.content_blocks = []
    stimulus.media_url = "https://media.example.test/annonce.mp3"
    listening[0].status = "draft"
    await db_session.commit()
    assert not (await client.get(path)).json()["listening_available"]
    listening[0].status = "published"
    await db_session.commit()
    assert (await client.get(path)).json()["listening_available"]
    second = (await client.post(f"{path}/attempts", json={"format": "ce_co"})).json()["id"]
    assert (await client.post(f"{path}/attempts", json={"format": "ce"})).json()["id"] == second
    assert (await client.get(path)).json()["active_format"] == "ce_co"
    progress = await _answer_until_finished(client, second)
    assert progress["progress"]["answered_count"] == 2 * DIAGNOSTIC_CONFIG["min_items"]
    result = (await client.get(f"{path}/attempts/{second}/results")).json()["diagnostic"]
    assert result["complete"]
    assert result["scope"] == "reading_listening"
    assert result["levels_by_modality"]["listening"] == "C2"
    assert set(result["levels_by_modality"]) == {"reading", "listening"}
    assert result["unassessed_modalities"] == ["writing", "speaking"]
    assert result["attempts_remaining"] == 0
    assert (await client.get(f"{path}/attempts/{first}/results")).json()["diagnostic"][
        "attempts_remaining"
    ] == 0
    assert (await _start(client)).status_code == 409


async def test_diagnostic_entitlement_first_use_and_legacy_retake(client, db_session, test_student):
    from app.modules.billing.learning_access_models import LearningUsage

    client.headers["Authorization"] = (
        f"Bearer {create_access_token(subject=test_student.id, role=test_student.role.value)}"
    )
    await _seed_diagnostic(db_session)
    first = (await _start(client)).json()["id"]
    assert (await _start(client)).json()["id"] == first
    assert not await db_session.scalar(
        select(LearningUsage).where(LearningUsage.user_id == test_student.id)
    )
    await _answer_until_finished(client, first)
    second = (await _start(client)).json()["id"]
    await _answer_until_finished(client, second)
    assert (await _start(client)).status_code == 409
    rows = (
        await db_session.scalars(
            select(LearningUsage).where(LearningUsage.user_id == test_student.id)
        )
    ).all()
    assert len(rows) == 2
    assert {r.feature: str(r.target_id) for r in rows} == {
        "diagnostic_ce_co_baseline": first,
        "diagnostic_legacy_retake": second,
    }
    assert all(r.credits == 0 and r.status == "consumed" for r in rows)
