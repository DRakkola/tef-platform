"""Tests for linking a public guest diagnostic attempt to an authenticated account."""

from __future__ import annotations

import datetime
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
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
    AttemptDeliveredItem,
    GuestSession,
    Question,
    QuestionOption,
    QuestionSkillTag,
    Skill,
)
from app.modules.learning.journey_models import LearningCompletion
from app.modules.learning.models import SkillAssessment, StudentSkill
from app.modules.learning.readiness_models import SkillEvidence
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
        prompt=f"Claim diagnostic question {uuid.uuid4().hex[:6]}",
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
    max_attempts: int = 3,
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


async def _submit(client: AsyncClient, attempt_id: str, headers: dict[str, str] | None = None):
    request_headers = {**_csrf_headers(client), **(headers or {})}
    return await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/submit", headers=request_headers
    )


def _bearer(user: User) -> dict[str, str]:
    token = create_access_token(subject=user.id, role=user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def _claim(
    client: AsyncClient,
    user: User | None = None,
    *,
    headers: dict[str, str] | None = None,
    csrf: bool = True,
):
    request_headers = dict(headers or {})
    if user is not None:
        request_headers.update(_bearer(user))
    elif csrf:
        request_headers.update(_csrf_headers(client))
    return await client.post("/api/v1/guest/claim", headers=request_headers)


def _second_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


# ---------------------------------------------------------------------------
# Endpoint and ownership
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_guest_claims_its_completed_attempt(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)

    response = await _claim(client, test_student)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["claimed"] is True
    assert body["has_results"] is True
    assert body["outcome"] == "transferred_completed"

    attempt = await db_session.get(Attempt, uuid.UUID(attempt_id))
    assert attempt is not None
    await db_session.refresh(attempt)
    assert attempt.user_id == test_student.id
    assert attempt.guest_session_id is None


@pytest.mark.asyncio
async def test_unauthenticated_claim_is_rejected(client: AsyncClient, test_student: User) -> None:
    await _bootstrap(client)
    response = await client.post("/api/v1/guest/claim", headers=_csrf_headers(client))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.asyncio
async def test_claim_without_guest_session_is_a_graceful_noop(
    client: AsyncClient, test_student: User
) -> None:
    response = await _claim(client, test_student)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["claimed"] is False
    assert body["outcome"] == "no_guest_session"


@pytest.mark.asyncio
async def test_claim_with_expired_guest_session_clears_cookie(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _bootstrap(client)
    guest_id = uuid.UUID(client.cookies.get("guest_session"))
    guest = await db_session.get(GuestSession, guest_id)
    assert guest is not None
    guest.expires_at = datetime.datetime.now(datetime.UTC) - datetime.timedelta(minutes=1)
    await db_session.commit()

    response = await _claim(client, test_student)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["claimed"] is False
    assert body["outcome"] == "guest_session_expired"


@pytest.mark.asyncio
async def test_attempt_of_another_guest_session_is_not_claimed(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)

    async with _second_client() as intruder:
        await _bootstrap(intruder)
        response = await _claim(intruder, test_student)
        assert response.status_code == 200, response.text
        assert response.json()["claimed"] is False
        assert response.json()["outcome"] == "no_attempt"

    attempt = await db_session.get(Attempt, uuid.UUID(attempt_id))
    assert attempt is not None
    await db_session.refresh(attempt)
    assert attempt.user_id is None
    assert attempt.guest_session_id is not None


@pytest.mark.asyncio
async def test_browser_cannot_claim_by_supplying_an_attempt_id(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]

    async with _second_client() as intruder:
        await _bootstrap(intruder)
        # Provide the victim's attempt id in the body/query; the server must
        # ignore it and resolve ownership from the intruder's own cookie.
        await _claim(
            intruder,
            test_student,
            headers={"X-Attempt-Id": attempt_id},
        )
        attempt = await db_session.get(Attempt, uuid.UUID(attempt_id))
        assert attempt is not None
        await db_session.refresh(attempt)
        assert attempt.user_id is None


@pytest.mark.asyncio
async def test_repeated_claim_is_idempotent(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)

    completions = select(LearningCompletion).where(
        LearningCompletion.source_id == uuid.UUID(attempt_id)
    )
    assert await db_session.scalar(completions) is None
    first = await _claim(client, test_student)
    assert first.status_code == 200
    assert first.json()["claimed"] is True

    second = await _claim(client, test_student)
    assert second.status_code == 200
    # Guest cookie was cleared, so a retry finds no guest session and is a no-op.
    assert second.json()["claimed"] is False
    completion = (await db_session.scalars(completions)).one()
    assert (completion.user_id, completion.source_type) == (test_student.id, "diagnostic")

    total = await db_session.scalar(select(func.count(Attempt.id)))
    assert total == 1
    skill_rows = await db_session.scalar(select(func.count(SkillAssessment.id)))
    assert skill_rows and skill_rows > 0
    # One snapshot per distinct skill; replaying must not add more.
    snapshots_before = skill_rows
    from app.modules.assessments.service import AssessmentService

    attempt = await db_session.get(Attempt, uuid.UUID(attempt_id))
    assert attempt is not None
    await db_session.refresh(attempt)
    await AssessmentService._replay_learning_for_claimed_attempt(
        db=db_session, attempt=attempt, user_id=test_student.id
    )
    assert await db_session.scalar(select(func.count(SkillAssessment.id))) == snapshots_before
    await db_session.refresh(attempt)
    assert attempt.user_id == test_student.id


@pytest.mark.asyncio
async def test_ordinary_authenticated_flow_is_unaffected(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    token = create_access_token(subject=test_student.id, role=test_student.role.value)
    headers = {"Authorization": f"Bearer {token}"}
    start = await client.post("/api/v1/guest/diagnostic/attempts", headers=headers)
    assert start.status_code == 200, start.text
    attempt = await db_session.get(Attempt, uuid.UUID(start.json()["id"]))
    assert attempt is not None
    assert attempt.user_id == test_student.id
    assert attempt.guest_session_id is None


# ---------------------------------------------------------------------------
# Attempt-state reconciliation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_in_progress_guest_attempt_is_transferred_and_resumable(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next",
        headers=_csrf_headers(client),
    )

    response = await _claim(client, test_student)
    assert response.status_code == 200
    body = response.json()
    assert body["claimed"] is True
    assert body["outcome"] == "transferred_active"
    assert body["resumable"] is True

    attempt = await db_session.get(Attempt, uuid.UUID(attempt_id))
    assert attempt is not None
    await db_session.refresh(attempt)
    assert attempt.user_id == test_student.id
    assert attempt.guest_session_id is None
    assert attempt.status == AttemptStatus.STARTED

    # The account can resume via the authenticated results/state surface.
    resumed = await client.get(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}",
        headers=_bearer(test_student),
    )
    assert resumed.status_code == 200, resumed.text


@pytest.mark.asyncio
async def test_completed_guest_attempt_score_is_preserved(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)

    attempt = await db_session.get(Attempt, uuid.UUID(attempt_id))
    assert attempt is not None
    await db_session.refresh(attempt)
    from app.modules.assessments.models import AttemptScore

    score = await db_session.scalar(
        select(AttemptScore).where(AttemptScore.attempt_id == attempt.id)
    )
    assert score is not None
    original_percentage = score.percentage
    original_points = score.total_points

    await _claim(client, test_student)

    await db_session.refresh(attempt)
    score_after = await db_session.scalar(
        select(AttemptScore).where(AttemptScore.attempt_id == attempt.id)
    )
    assert score_after is not None
    assert score_after.percentage == original_percentage
    assert score_after.total_points == original_points


@pytest.mark.asyncio
async def test_account_completed_diagnostic_is_preserved(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)

    # Account-owned completed diagnostic first.
    token = create_access_token(subject=test_student.id, role=test_student.role.value)
    auth = {"Authorization": f"Bearer {token}"}
    account_attempt_id = (
        await client.post("/api/v1/guest/diagnostic/attempts", headers=auth)
    ).json()["id"]
    for _ in range(20):
        step = await client.post(
            f"/api/v1/guest/diagnostic/attempts/{account_attempt_id}/next", headers=auth
        )
        payload = step.json()
        if payload["finished"]:
            break
        question = payload["question"]
        await client.put(
            f"/api/v1/guest/diagnostic/attempts/{account_attempt_id}/answers/{question['id']}",
            headers=auth,
            json={"selected_option_id": question["options"][1]["id"]},
        )

    # A separate guest completes their own diagnostic.
    learning_before = await db_session.scalar(select(func.count(SkillAssessment.id)))
    async with _second_client() as guest:
        await _bootstrap(guest)
        guest_attempt_id = (await _start(guest)).json()["id"]
        await _answer_until_finished(guest, guest_attempt_id)
        guest_cookie = guest.cookies.get("guest_session")

        response = await guest.post(
            "/api/v1/guest/claim",
            headers={
                **_bearer(test_student),
                "Cookie": f"guest_session={guest_cookie}",
            },
        )
        assert response.status_code == 200, response.text
        assert response.json()["outcome"] == "account_completed_preserved"
        assert response.json()["attempt_id"] == account_attempt_id

    account_attempt = await db_session.get(Attempt, uuid.UUID(account_attempt_id))
    guest_attempt = await db_session.get(Attempt, uuid.UUID(guest_attempt_id))
    assert account_attempt is not None and guest_attempt is not None
    await db_session.refresh(account_attempt)
    await db_session.refresh(guest_attempt)
    # Canonical account diagnostic unchanged, still account-owned and completed.
    assert account_attempt.user_id == test_student.id
    assert account_attempt.status == AttemptStatus.SUBMITTED
    # Guest attempt linked into history without replacing the canonical result.
    assert guest_attempt.user_id == test_student.id
    assert guest_attempt.status == AttemptStatus.ABANDONED
    assert await db_session.scalar(select(func.count(SkillAssessment.id))) == learning_before
    preserved = await client.get(
        f"/api/v1/guest/diagnostic/attempts/{guest_attempt_id}/results", headers=auth
    )
    assert preserved.status_code == 200, preserved.text
    assert preserved.json()["attempt_id"] == account_attempt_id


@pytest.mark.asyncio
async def test_active_account_attempt_and_active_guest_attempt_are_reconciled(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)

    token = create_access_token(subject=test_student.id, role=test_student.role.value)
    auth = {"Authorization": f"Bearer {token}"}
    account_attempt_id = (
        await client.post("/api/v1/guest/diagnostic/attempts", headers=auth)
    ).json()["id"]

    await _bootstrap(client)
    guest_attempt_id = (await _start(client)).json()["id"]
    await client.post(
        f"/api/v1/guest/diagnostic/attempts/{guest_attempt_id}/next",
        headers=_csrf_headers(client),
    )

    response = await _claim(client, test_student)
    assert response.status_code == 200, response.text
    assert response.json()["outcome"] == "account_active_preserved"

    active = (
        await db_session.scalars(
            select(Attempt).where(
                Attempt.assessment_id
                == (await db_session.get(Attempt, uuid.UUID(account_attempt_id))).assessment_id,
                Attempt.status.in_((AttemptStatus.CREATED, AttemptStatus.STARTED)),
            )
        )
    ).all()
    assert len(active) == 1

    account_attempt = await db_session.get(Attempt, uuid.UUID(account_attempt_id))
    guest_attempt = await db_session.get(Attempt, uuid.UUID(guest_attempt_id))
    assert account_attempt is not None and guest_attempt is not None
    await db_session.refresh(account_attempt)
    await db_session.refresh(guest_attempt)
    assert account_attempt.status in (AttemptStatus.CREATED, AttemptStatus.STARTED)
    assert guest_attempt.status == AttemptStatus.ABANDONED


@pytest.mark.asyncio
async def test_expired_guest_attempt_is_graded_on_claim_not_treated_as_result(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    next_response = await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next",
        headers=_csrf_headers(client),
    )
    assert next_response.status_code == 200, next_response.text
    question = next_response.json()["question"]
    answer = await client.put(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/answers/{question['id']}",
        headers=_csrf_headers(client),
        json={"selected_option_id": question["options"][0]["id"]},
    )
    assert answer.status_code == 200, answer.text
    attempt = await db_session.get(Attempt, uuid.UUID(attempt_id))
    assert attempt is not None
    attempt.expires_at = datetime.datetime.now(datetime.UTC) - datetime.timedelta(seconds=5)
    await db_session.commit()

    response = await _claim(client, test_student)
    assert response.status_code == 200, response.text
    body = response.json()
    # The expired attempt carries answers and is linked as terminal history, not
    # silently dropped and not presented as a fresh scored diagnostic.
    assert body["claimed"] is True
    assert body["resumable"] is False

    await db_session.refresh(attempt)
    assert attempt.user_id == test_student.id
    assert attempt.status == AttemptStatus.EXPIRED


@pytest.mark.asyncio
async def test_claim_preserves_answers_and_delivered_items(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)

    attempt = await db_session.get(Attempt, uuid.UUID(attempt_id))
    assert attempt is not None
    answers_before = await db_session.scalar(
        select(func.count(func.distinct(AttemptDeliveredItem.question_id))).where(
            AttemptDeliveredItem.attempt_id == attempt.id
        )
    )
    await _claim(client, test_student)
    answers_after = await db_session.scalar(
        select(func.count(func.distinct(AttemptDeliveredItem.question_id))).where(
            AttemptDeliveredItem.attempt_id == attempt.id
        )
    )
    assert answers_before == answers_after
    assert answers_after and answers_after > 0


# ---------------------------------------------------------------------------
# Learning replay
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_claimed_completed_diagnostic_creates_learning_records(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    from app.modules.admin.bank_service import BankContentService
    from app.modules.assessments.bank_schemas import GroupQuestionInput
    from app.modules.assessments.models import AttemptAnswer

    for item in (await db_session.scalars(select(Question))).all():
        await BankContentService._question_version(
            db_session, GroupQuestionInput(question_id=item.id), None
        )
    await db_session.commit()
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)

    assert await db_session.scalar(select(func.count(SkillAssessment.id))) == 0

    # Real HTTP requests use a fresh session: do not rely on the submit request's identity map.
    for answer in (await db_session.scalars(select(AttemptAnswer))).all():
        db_session.expire(answer, ["question_version"])
    claimed = await _claim(client, test_student)
    assert claimed.status_code == 200, claimed.text

    # Claim appends evidence immediately; the durable projection worker updates mastery.
    assert await db_session.scalar(select(func.count(StudentSkill.id))) == 0
    from app.modules.learning.journey_projection import project_student

    await project_student(db_session, test_student.id)

    skills = await db_session.scalar(select(func.count(StudentSkill.id)))
    snapshots = await db_session.scalar(select(func.count(SkillAssessment.id)))
    evidence = await db_session.scalar(select(func.count(SkillEvidence.id)))
    assert skills and skills > 0
    assert snapshots and snapshots > 0
    assert evidence and evidence > 0


@pytest.mark.asyncio
async def test_repeated_claim_does_not_duplicate_learning_records(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)
    attempt = await db_session.get(Attempt, uuid.UUID(attempt_id))
    assert attempt is not None

    await _claim(client, test_student)
    snapshots = await db_session.scalar(select(func.count(SkillAssessment.id)))

    # Replay again directly through the service to simulate a retried claim.
    from app.modules.assessments.service import AssessmentService

    await db_session.refresh(attempt)
    await AssessmentService._replay_learning_for_claimed_attempt(
        db=db_session, attempt=attempt, user_id=test_student.id
    )
    snapshots_after = await db_session.scalar(select(func.count(SkillAssessment.id)))
    assert snapshots == snapshots_after


@pytest.mark.asyncio
async def test_in_progress_attempt_does_not_generate_completion_learning(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await client.post(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next",
        headers=_csrf_headers(client),
    )

    await _claim(client, test_student)

    snapshots = await db_session.scalar(select(func.count(SkillAssessment.id)))
    assert snapshots == 0


@pytest.mark.asyncio
async def test_authenticated_submission_still_triggers_learning(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    token = create_access_token(subject=test_student.id, role=test_student.role.value)
    auth = {"Authorization": f"Bearer {token}"}
    attempt_id = (await client.post("/api/v1/guest/diagnostic/attempts", headers=auth)).json()["id"]
    for _ in range(20):
        step = await client.post(
            f"/api/v1/guest/diagnostic/attempts/{attempt_id}/next", headers=auth
        )
        payload = step.json()
        if payload["finished"]:
            break
        question = payload["question"]
        await client.put(
            f"/api/v1/guest/diagnostic/attempts/{attempt_id}/answers/{question['id']}",
            headers=auth,
            json={"selected_option_id": question["options"][0]["id"]},
        )

    snapshots = await db_session.scalar(select(func.count(SkillAssessment.id)))
    assert snapshots and snapshots > 0


# ---------------------------------------------------------------------------
# Concurrency and security
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_repeated_claims_do_not_duplicate_processing(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    # NOTE: the test harness overrides get_db with a single shared AsyncSession,
    # so true parallel requests cannot be exercised here (one AsyncSession cannot
    # be used concurrently). Real concurrency safety relies on the guest-session
    # row lock (`with_for_update()`) plus the learning idempotency anchor, which
    # are validated against Postgres. Here we assert retried claims are no-ops.
    from app.modules.assessments.service import AssessmentService

    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)
    guest_cookie = client.cookies.get("guest_session")

    async def _do_claim() -> int:
        async with _second_client() as c:
            response = await c.post(
                "/api/v1/guest/claim",
                headers={
                    **_bearer(test_student),
                    "Cookie": f"guest_session={guest_cookie}",
                },
            )
            return response.status_code

    first = await _do_claim()
    assert first == 200

    attempt = await db_session.get(Attempt, uuid.UUID(attempt_id))
    assert attempt is not None
    await db_session.refresh(attempt)
    assert attempt.user_id == test_student.id
    assert attempt.guest_session_id is None

    snapshots = await db_session.scalar(select(func.count(SkillAssessment.id)))
    assert snapshots and snapshots > 0
    evidence = await db_session.scalar(select(func.count(SkillEvidence.id)))
    assert evidence and evidence > 0

    # A retried claim (and a direct replay) must add no new learning rows.
    second = await _do_claim()
    assert second == 200
    await AssessmentService._replay_learning_for_claimed_attempt(
        db=db_session, attempt=attempt, user_id=test_student.id
    )
    assert await db_session.scalar(select(func.count(SkillAssessment.id))) == snapshots
    assert await db_session.scalar(select(func.count(SkillEvidence.id))) == evidence


@pytest.mark.asyncio
async def test_claim_respects_csrf_for_cookie_auth(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)

    # Cookie-auth (no Bearer) without a CSRF header must be rejected.
    response = await client.post("/api/v1/guest/claim")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_TOKEN_MISSING"

    # With the CSRF header it proceeds (login flow uses cookies + CSRF).
    response = await client.post("/api/v1/guest/claim", headers=_csrf_headers(client))
    # No valid account cookie is present, so authentication fails before claim.
    assert response.status_code in (401, 403)


@pytest.mark.asyncio
async def test_claim_with_bearer_does_not_require_csrf(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)

    response = await _claim(client, test_student, csrf=False)
    assert response.status_code == 200, response.text
    assert response.json()["claimed"] is True


@pytest.mark.asyncio
async def test_claimed_attempt_is_reachable_after_cookie_cleared(
    client: AsyncClient, db_session: AsyncSession, test_student: User
) -> None:
    await _seed_diagnostic(db_session)
    await _bootstrap(client)
    attempt_id = (await _start(client)).json()["id"]
    await _answer_until_finished(client, attempt_id)

    response = await _claim(client, test_student)
    assert response.status_code == 200
    assert response.json()["guest_session_cleared"] is True

    results = await client.get(
        f"/api/v1/guest/diagnostic/attempts/{attempt_id}/results",
        headers=_bearer(test_student),
    )
    assert results.status_code == 200, results.text
    assert results.json()["user_id"] == str(test_student.id)
