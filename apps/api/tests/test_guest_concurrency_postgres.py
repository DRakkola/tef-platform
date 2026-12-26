"""PostgreSQL-only concurrency and integrity tests for guest diagnostics.

These tests require a real PostgreSQL database and are **skipped** unless
``TEST_POSTGRES_URL`` is set, e.g.::

    set TEST_POSTGRES_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/tef_test
    uv run python -m pytest tests/test_guest_concurrency_postgres.py

They verify behaviour that SQLite cannot: independent connections/transactions,
``SELECT ... FOR UPDATE`` row locks, ``pg_advisory_xact_lock`` serialization, the
partial unique indexes, and ``ON DELETE CASCADE`` foreign keys. The application
schema is created on the target database with ``create_all`` and dropped at the
end of the module; point ``TEST_POSTGRES_URL`` at a throwaway database only.

The hermetic SQLite suite (``test_guest_claim.py`` etc.) remains the default
gate; these tests are the source of truth for the concurrency guarantees.
"""

from __future__ import annotations

import asyncio
import datetime
import os
import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from app.core.database import Base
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
from app.modules.assessments.service import AssessmentService
from app.modules.learning.journey_models import LearningCompletion
from app.modules.learning.models import SkillAssessment
from app.modules.users.models import User

TEST_POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(
    not TEST_POSTGRES_URL,
    reason="TEST_POSTGRES_URL not set; PostgreSQL concurrency tests are opt-in",
)

DIAGNOSTIC_CONFIG = {
    "min_items": 5,
    "max_items": 8,
    "anchor_items": 2,
    "se_stop": 1.5,
}


@pytest.fixture(scope="module", autouse=True)
def _pg_schema() -> None:
    """Create the full schema once for the module, then drop it.

    Synchronous so it owns a private event loop and never collides with the
    per-test loops pytest-asyncio creates for the async fixtures.
    """

    async def _setup() -> None:
        engine = create_async_engine(TEST_POSTGRES_URL, future=True)
        try:
            async with engine.begin() as conn:
                import app.modules.assessments.models
                import app.modules.learning.models
                import app.modules.users.models  # noqa: F401

                await conn.run_sync(Base.metadata.drop_all)
                await conn.run_sync(Base.metadata.create_all)
        finally:
            await engine.dispose()

    async def _teardown() -> None:
        engine = create_async_engine(TEST_POSTGRES_URL, future=True)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
        finally:
            await engine.dispose()

    asyncio.run(_setup())
    yield
    asyncio.run(_teardown())


@pytest.fixture
async def pg_engine():
    engine = create_async_engine(TEST_POSTGRES_URL, future=True)
    yield engine
    await engine.dispose()


@pytest.fixture
def pg_session_factory(pg_engine):
    return async_sessionmaker(bind=pg_engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture(autouse=True)
async def _clean_tables(pg_engine):
    """Delete all rows before each test so runs are independent.

    Rows are removed child-first (``sorted_tables`` reversed) so real foreign
    keys stay satisfied without disabling referential integrity.
    """
    async with pg_engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(table.delete())
    yield


@pytest.fixture
async def pg_session(pg_session_factory) -> AsyncSession:
    async with pg_session_factory() as session:
        yield session


def _new_session(pg_session_factory) -> AsyncSession:
    return pg_session_factory()


async def _seed_diagnostic(db: AsyncSession, *, questions: int = 9) -> Assessment:
    assessment = Assessment(
        title="Diagnostic public — Lecture",
        description="Diagnostic gratuit",
        assessment_type=AssessmentType.READING,
        duration_seconds=900,
        navigation_policy=NavigationPolicy.LINEAR,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
        max_attempts=3,
        pass_percentage=60,
        is_published=True,
        is_diagnostic=True,
        adaptive_config=DIAGNOSTIC_CONFIG,
        version=1,
    )
    db.add(assessment)
    await db.flush()
    for index in range(questions):
        skill = Skill(
            code=f"RSN-{uuid.uuid4().hex[:8]}",
            name="Reading reasoning",
            domain="reasoning",
            category=None,
            is_assessable=True,
            is_active=True,
        )
        db.add(skill)
        question = Question(
            prompt=f"PG diagnostic question {uuid.uuid4().hex[:6]}",
            question_type=QuestionType.SINGLE_CHOICE,
            response_type="single_choice",
            target_cefr="B1",
            difficulty=2 + (index % 4),
            points=1,
            status="published",
            version=1,
        )
        db.add(question)
        await db.flush()
        db.add(QuestionSkillTag(question_id=question.id, skill_id=skill.id, role="primary"))
        db.add_all(
            [
                QuestionOption(
                    question_id=question.id, content="A", order_index=0, is_correct=True
                ),
                QuestionOption(
                    question_id=question.id, content="B", order_index=1, is_correct=False
                ),
            ]
        )
    await db.flush()
    await db.commit()
    await db.refresh(assessment)
    return assessment


async def _seed_guest_session(db: AsyncSession, *, expired_hours_ago: int = 0) -> GuestSession:
    """Create a guest session that is valid for 24h unless aged backwards."""
    now = datetime.datetime.now(datetime.UTC)
    session = GuestSession(
        expires_at=now + datetime.timedelta(hours=24) - datetime.timedelta(hours=expired_hours_ago)
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


async def _seed_user(db: AsyncSession) -> User:
    from app.modules.users.models import UserRole

    user = User(
        email=f"pg-{uuid.uuid4().hex[:8]}@example.com",
        role=UserRole.STUDENT,
        is_active=True,
        is_verified=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _complete_attempt(
    db: AsyncSession, attempt: Attempt, guest_session_id: uuid.UUID
) -> None:
    """Deliver every configured item, answer it, and submit the attempt."""
    from app.modules.assessments.diagnostic_service import should_stop
    from app.modules.assessments.models import AttemptAnswer
    from app.modules.assessments.schemas import AdaptiveDiagnosticConfig

    assessment = await db.get(Assessment, attempt.assessment_id)
    assert assessment is not None
    config = AdaptiveDiagnosticConfig.from_assessment(assessment.adaptive_config)

    # Use the pre-seeded, skill-tagged questions so the learning replay writes
    # real skill snapshots. The distinct question ids are selected in a
    # subquery: ``SELECT DISTINCT questions.*`` is not portable because
    # ``questions.scoring_payload`` is a ``JSON`` column, and PostgreSQL's
    # ``json`` type has no equality operator.
    tagged_ids = (
        (
            await db.execute(
                select(QuestionSkillTag.question_id)
                .join(Question, Question.id == QuestionSkillTag.question_id)
                .distinct()
                .order_by(QuestionSkillTag.question_id)
            )
        )
        .scalars()
        .all()
    )
    if not tagged_ids:
        tagged_ids = list(
            (await db.execute(select(Question.id).order_by(Question.id))).scalars().all()
        )

    questions = (
        (
            await db.execute(
                select(Question)
                .where(Question.id.in_(tagged_ids))
                .options(selectinload(Question.options))
                .order_by(Question.id)
            )
        )
        .scalars()
        .all()
    )

    idx = 0
    while True:
        delivered = (
            (
                await db.execute(
                    select(AttemptDeliveredItem).where(
                        AttemptDeliveredItem.attempt_id == attempt.id
                    )
                )
            )
            .scalars()
            .all()
        )
        if should_stop(
            answered_count=len(delivered),
            standard_error=0.0,
            pool_exhausted=False,
            config=config,
        ):
            break
        if idx >= len(questions):
            break
        question = questions[idx]
        idx += 1
        opts = sorted(question.options, key=lambda o: o.order_index)
        if not opts:
            continue
        db.add(
            AttemptDeliveredItem(
                attempt_id=attempt.id,
                question_id=question.id,
                order_index=len(delivered),
                stage=1,
                delivered_at=datetime.datetime.now(datetime.UTC),
            )
        )
        await db.flush()
        db.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                question_id=question.id,
                selected_option_id=opts[0].id,
                is_correct=bool(opts[0].is_correct),
            )
        )
        await db.flush()

    await db.commit()
    await AssessmentService.submit_attempt(
        db, attempt.id, current_user_id=None, guest_session_id=guest_session_id
    )


# ---------------------------------------------------------------------------
# 1. Two guest starts for the same session, concurrently
# ---------------------------------------------------------------------------


async def test_concurrent_guest_starts_single_active_attempt(
    pg_session: AsyncSession, pg_session_factory
) -> None:
    assessment = await _seed_diagnostic(pg_session)
    guest = await _seed_guest_session(pg_session)

    async def start() -> uuid.UUID:
        db = _new_session(pg_session_factory)
        try:
            attempt = await AssessmentService.create_attempt(
                db, assessment.id, guest_session_id=guest.id
            )
            await db.commit()
            return attempt.id
        finally:
            await db.close()

    first_id, second_id = await asyncio.gather(start(), start())

    active = (
        (
            await pg_session.execute(
                select(Attempt).where(
                    Attempt.guest_session_id == guest.id,
                    Attempt.status.in_((AttemptStatus.CREATED, AttemptStatus.STARTED)),
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(active) == 1, f"expected one active guest attempt, found {len(active)}"
    # Both callers observe the same canonical attempt.
    assert first_id == second_id == active[0].id


# ---------------------------------------------------------------------------
# 2. Two authenticated starts for the same account + assessment, concurrently
# ---------------------------------------------------------------------------


async def test_concurrent_user_starts_single_active_attempt(
    pg_session: AsyncSession, pg_session_factory
) -> None:
    assessment = await _seed_diagnostic(pg_session)
    user = await _seed_user(pg_session)

    async def start() -> uuid.UUID:
        db = _new_session(pg_session_factory)
        try:
            attempt = await AssessmentService.create_attempt(db, assessment.id, user_id=user.id)
            await db.commit()
            return attempt.id
        finally:
            await db.close()

    first_id, second_id = await asyncio.gather(start(), start())

    active = (
        (
            await pg_session.execute(
                select(Attempt).where(
                    Attempt.user_id == user.id,
                    Attempt.status.in_((AttemptStatus.CREATED, AttemptStatus.STARTED)),
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(active) == 1
    assert first_id == second_id == active[0].id


# ---------------------------------------------------------------------------
# 3. Two concurrent claims of the same guest session into one account
# ---------------------------------------------------------------------------


async def test_concurrent_claims_do_not_duplicate_learning(
    pg_session: AsyncSession, pg_session_factory
) -> None:
    assessment = await _seed_diagnostic(pg_session)
    guest = await _seed_guest_session(pg_session)
    user = await _seed_user(pg_session)

    attempt = await AssessmentService.create_attempt(
        pg_session, assessment.id, guest_session_id=guest.id
    )
    await _complete_attempt(pg_session, attempt, guest.id)
    await pg_session.commit()

    async def claim():
        db = _new_session(pg_session_factory)
        try:
            result = await AssessmentService.claim_guest_attempts(
                db, user_id=user.id, guest_session_id=guest.id
            )
            await db.commit()
            return result
        finally:
            await db.close()

    results = await asyncio.gather(claim(), claim(), return_exceptions=True)
    # No claim may raise an unexpected error.
    for result in results:
        assert not isinstance(result, Exception), result

    linked = (
        await pg_session.execute(
            select(Attempt)
            .where(Attempt.id == attempt.id)
            .options(selectinload(Attempt.score))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    assert linked.user_id == user.id
    assert linked.guest_session_id is None

    # Exactly one attempt row remains; learning snapshots are created once per
    # distinct skill regardless of how many claims raced.
    attempt_count = await pg_session.scalar(
        select(func.count(Attempt.id)).where(Attempt.assessment_id == assessment.id)
    )
    assert attempt_count == 1
    completion = (
        await pg_session.scalars(
            select(LearningCompletion).where(LearningCompletion.source_id == attempt.id)
        )
    ).one()
    assert (completion.user_id, completion.source_type) == (user.id, "diagnostic")
    snapshot_rows = (
        await pg_session.execute(
            select(
                SkillAssessment.skill_id,
                SkillAssessment.source_type,
                SkillAssessment.source_id,
            ).where(SkillAssessment.user_id == user.id)
        )
    ).all()
    assert snapshot_rows, "claiming a completed attempt must replay learning snapshots"
    # Every snapshot is anchored on this attempt through the idempotency key.
    assert all(
        row.source_type == "assessment_attempt" and row.source_id == attempt.id
        for row in snapshot_rows
    )
    # One snapshot per distinct skill: a racing claim never duplicates rows.
    assert len({row.skill_id for row in snapshot_rows}) == len(snapshot_rows)


# ---------------------------------------------------------------------------
# 4. Two different guest sessions claiming into an account with an active one
# ---------------------------------------------------------------------------


async def test_concurrent_claims_from_distinct_sessions_preserve_account_active(
    pg_session: AsyncSession, pg_session_factory
) -> None:
    assessment = await _seed_diagnostic(pg_session)
    user = await _seed_user(pg_session)
    account_active = await AssessmentService.create_attempt(
        pg_session, assessment.id, user_id=user.id
    )
    guest_a = await _seed_guest_session(pg_session)
    guest_b = await _seed_guest_session(pg_session)
    await AssessmentService.create_attempt(pg_session, assessment.id, guest_session_id=guest_a.id)
    await AssessmentService.create_attempt(pg_session, assessment.id, guest_session_id=guest_b.id)
    await pg_session.commit()

    async def claim(guest_id: uuid.UUID):
        db = _new_session(pg_session_factory)
        try:
            result = await AssessmentService.claim_guest_attempts(
                db, user_id=user.id, guest_session_id=guest_id
            )
            await db.commit()
            return result
        finally:
            await db.close()

    results = await asyncio.gather(claim(guest_a.id), claim(guest_b.id), return_exceptions=True)
    for result in results:
        assert not isinstance(result, Exception), result
        assert result["outcome"] == "account_active_preserved"

    active = (
        (
            await pg_session.execute(
                select(Attempt).where(
                    Attempt.user_id == user.id,
                    Attempt.status.in_((AttemptStatus.CREATED, AttemptStatus.STARTED)),
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(active) == 1
    assert active[0].id == account_active.id


# ---------------------------------------------------------------------------
# 5. Claim racing completion of the same guest attempt
# ---------------------------------------------------------------------------


async def test_claim_racing_completion_links_scored_attempt_once(
    pg_session: AsyncSession, pg_session_factory
) -> None:
    assessment = await _seed_diagnostic(pg_session)
    guest = await _seed_guest_session(pg_session)
    user = await _seed_user(pg_session)
    attempt = await AssessmentService.create_attempt(
        pg_session, assessment.id, guest_session_id=guest.id
    )
    await _complete_attempt(pg_session, attempt, guest.id)
    await pg_session.commit()

    async def do_claim():
        db = _new_session(pg_session_factory)
        try:
            result = await AssessmentService.claim_guest_attempts(
                db, user_id=user.id, guest_session_id=guest.id
            )
            await db.commit()
            return result
        except Exception as exc:  # noqa: BLE001
            await db.rollback()
            return exc
        finally:
            await db.close()

    async def do_submit():
        db = _new_session(pg_session_factory)
        try:
            await AssessmentService.submit_attempt(
                db, attempt.id, current_user_id=None, guest_session_id=guest.id
            )
            await db.commit()
            return None
        except Exception as exc:  # noqa: BLE001
            await db.rollback()
            return exc
        finally:
            await db.close()

    claim_result, submit_result = await asyncio.gather(do_claim(), do_submit())

    # The claim must always succeed. The concurrent submit may legitimately be
    # rejected once the claim transferred ownership (the attempt is no longer
    # guest-owned), but it must never fail for any other reason.
    assert not isinstance(claim_result, Exception), claim_result
    if isinstance(submit_result, Exception):
        assert getattr(submit_result, "code", None) == "FORBIDDEN_RESOURCE", submit_result

    # ``attempt.score`` is a lazy relationship: eager-load it so the assertion
    # never triggers an implicit async lazy load (MissingGreenlet).
    # ``populate_existing`` refreshes the columns of the object already cached
    # in the session's identity map, which otherwise keeps the pre-claim
    # ownership values.
    linked = (
        await pg_session.execute(
            select(Attempt)
            .where(Attempt.id == attempt.id)
            .options(selectinload(Attempt.score))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    assert linked.user_id == user.id
    assert linked.guest_session_id is None
    assert linked.status == AttemptStatus.SUBMITTED
    assert linked.score is not None
    assert linked.score.percentage >= 0.0
    count = await pg_session.scalar(
        select(func.count(Attempt.id)).where(Attempt.assessment_id == assessment.id)
    )
    assert count == 1


# ---------------------------------------------------------------------------
# 6. Repeated learning replay stays idempotent (per skill)
# ---------------------------------------------------------------------------


async def test_repeated_learning_replay_is_idempotent(pg_session: AsyncSession) -> None:
    assessment = await _seed_diagnostic(pg_session)
    guest = await _seed_guest_session(pg_session)
    user = await _seed_user(pg_session)
    attempt = await AssessmentService.create_attempt(
        pg_session, assessment.id, guest_session_id=guest.id
    )
    await _complete_attempt(pg_session, attempt, guest.id)
    await pg_session.commit()

    await AssessmentService.claim_guest_attempts(
        pg_session, user_id=user.id, guest_session_id=guest.id
    )
    await pg_session.commit()
    snapshot_rows = (
        await pg_session.execute(
            select(
                SkillAssessment.skill_id,
                SkillAssessment.source_type,
                SkillAssessment.source_id,
            ).where(SkillAssessment.user_id == user.id)
        )
    ).all()
    assert snapshot_rows, "claiming a completed attempt must replay learning snapshots"
    assert all(
        row.source_type == "assessment_attempt" and row.source_id == attempt.id
        for row in snapshot_rows
    )
    snapshots = len(snapshot_rows)

    # Replaying for the already-claimed attempt must not add snapshots.
    linked = (
        await pg_session.execute(
            select(Attempt)
            .where(Attempt.id == attempt.id)
            .options(selectinload(Attempt.score))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    await AssessmentService._replay_learning_for_claimed_attempt(
        db=pg_session, attempt=linked, user_id=user.id
    )
    await pg_session.commit()
    assert await pg_session.scalar(select(func.count(SkillAssessment.id))) == snapshots


# ---------------------------------------------------------------------------
# Retention cascade (real FK behaviour)
# ---------------------------------------------------------------------------


async def test_cleanup_cascades_to_unclaimed_attempts_only(
    pg_session: AsyncSession,
) -> None:
    from app.core.config import settings
    from app.workers.tasks import cleanup_expired_guest_sessions_core

    assessment = await _seed_diagnostic(pg_session)

    # Claimed attempt must survive.
    claimed_guest = await _seed_guest_session(pg_session)
    claimed_attempt = await AssessmentService.create_attempt(
        pg_session, assessment.id, guest_session_id=claimed_guest.id
    )
    await _complete_attempt(pg_session, claimed_attempt, claimed_guest.id)
    user = await _seed_user(pg_session)
    await AssessmentService.claim_guest_attempts(
        pg_session, user_id=user.id, guest_session_id=claimed_guest.id
    )
    await pg_session.commit()

    # Long-expired unclaimed session: must be deleted with its attempt.
    old_guest = GuestSession(
        expires_at=datetime.datetime.now(datetime.UTC)
        - datetime.timedelta(days=settings.GUEST_SESSION_RETENTION_DAYS + 5)
    )
    pg_session.add(old_guest)
    await pg_session.flush()
    old_attempt = await AssessmentService.create_attempt(
        pg_session, assessment.id, guest_session_id=old_guest.id
    )
    await pg_session.commit()

    # Valid session: must survive.
    valid_guest = await _seed_guest_session(pg_session)
    valid_attempt = await AssessmentService.create_attempt(
        pg_session, assessment.id, guest_session_id=valid_guest.id
    )
    await pg_session.commit()

    result = await cleanup_expired_guest_sessions_core(pg_session)
    assert result["deleted_sessions_count"] >= 1

    # ON DELETE CASCADE removed the unclaimed attempt and its delivered items.
    assert await pg_session.get(GuestSession, old_guest.id) is None
    assert (
        await pg_session.scalar(select(func.count(Attempt.id)).where(Attempt.id == old_attempt.id))
        == 0
    )
    assert (
        await pg_session.scalar(
            select(func.count(AttemptDeliveredItem.id)).where(
                AttemptDeliveredItem.attempt_id == old_attempt.id
            )
        )
        == 0
    )

    # Claimed attempt and valid session survive.
    survivor = await pg_session.get(Attempt, claimed_attempt.id)
    assert survivor is not None
    assert survivor.user_id == user.id
    assert survivor.score is not None
    assert await pg_session.get(GuestSession, valid_guest.id) is not None
    assert await pg_session.get(Attempt, valid_attempt.id) is not None

    assert (await cleanup_expired_guest_sessions_core(pg_session))["deleted_sessions_count"] == 0


async def test_parallel_assessments_one_remaining_credit(
    pg_session, pg_session_factory, monkeypatch
):
    from app.core.config import settings
    from app.core.exceptions import AppException
    from app.modules.billing.learning_access_models import LearningUsage
    from app.modules.learning.simulations import assessment_quote

    monkeypatch.setattr(settings, "LEARNING_PAID_PACKAGES_ENABLED", False)
    user = await _seed_user(pg_session)
    rows = [
        Assessment(
            title=f"Practice {i}",
            assessment_type=AssessmentType.READING,
            duration_seconds=600,
            is_published=True,
        )
        for i in range(2)
    ]
    pg_session.add_all(rows)
    await pg_session.commit()
    keys = [(await assessment_quote(pg_session, user, row.id))["quote_key"] for row in rows]

    async def start(idx):
        async with pg_session_factory() as db:
            try:
                attempt = await AssessmentService.create_attempt(
                    db, rows[idx].id, user.id, confirmed_quote=keys[idx]
                )
                await db.commit()
                return attempt.id
            except AppException as exc:
                assert exc.code == "SIMULATION_QUOTE_CHANGED"
                return None

    results = await asyncio.gather(start(0), start(1))
    assert results.count(None) == 1
    winner = results.index(next(r for r in results if r))
    assert await start(winner) == results[winner]
    assert await pg_session.scalar(select(func.count(Attempt.id))) == 1
    usage = (await pg_session.scalars(select(LearningUsage))).one()
    assert usage.status == "reserved" and usage.target_id == results[winner] and usage.units == 1


async def test_parallel_session_transition(pg_session, pg_session_factory):
    from app.modules.learning.exam_session import ExamSessionService
    from app.modules.learning.journey_models import SimulationRun

    user = await _seed_user(pg_session)
    now = datetime.datetime.now(datetime.UTC)
    grant = now + datetime.timedelta(hours=2)
    plan = ExamSessionService.plan({"EE"}, [], allowance=30, grant=grant, now=now)
    run = SimulationRun(
        user_id=user.id, request_id=uuid.uuid4(), reservation_deadline=grant, timing_snapshot=plan
    )
    pg_session.add(run)
    await pg_session.commit()

    async def submit(seconds):
        async with pg_session_factory.begin() as db:
            locked = await ExamSessionService.owned(db, user.id, run.id)
            clock = ExamSessionService(locked)
            clock.submit("EE_A", now + datetime.timedelta(seconds=seconds))
            return clock.windows["EE_B"]["deadline"]

    first, second = await asyncio.gather(submit(10), submit(11))
    assert first == second
    await pg_session.refresh(run)
    assert list(run.timing_snapshot["windows"]) == ["EE_A", "EE_B"]
    assert len(run.timing_snapshot["timeline"]) == 3


async def test_session_worker_racing_reconnect(pg_session, pg_session_factory, monkeypatch):
    from app.modules.assessments import timing
    from app.modules.learning.exam_session import ExamSessionService, recover_elapsed
    from app.modules.learning.journey_models import SimulationRun
    from app.modules.learning.simulations import owned_run, view_run

    user = await _seed_user(pg_session)
    start = datetime.datetime.now(datetime.UTC)
    grant = start + datetime.timedelta(hours=2)
    run = SimulationRun(
        user_id=user.id,
        request_id=uuid.uuid4(),
        reservation_deadline=grant,
        timing_snapshot=ExamSessionService.plan({"EE"}, [], allowance=30, grant=grant, now=start),
    )
    pg_session.add(run)
    await pg_session.commit()
    now = start + datetime.timedelta(seconds=1501)
    monkeypatch.setattr(timing, "now_utc", lambda: now)

    async def reconnect():
        async with pg_session_factory.begin() as db:
            return await view_run(db, await owned_run(db, user.id, run.id))

    async with pg_session_factory() as worker:
        _, response = await asyncio.gather(recover_elapsed(worker), reconnect())
        assert await recover_elapsed(worker) == 0
    end = start + datetime.timedelta(seconds=3600)
    assert response["timing"]["deadlines"] == {"EE_B": end}
    await pg_session.refresh(run)
    assert run.next_transition_at == end
    assert run.timing_snapshot["timeline"] == {
        "EE_A:active": start.isoformat(),
        "EE_A:expired": (start + datetime.timedelta(seconds=1500)).isoformat(),
        "EE_B:active": (start + datetime.timedelta(seconds=1500)).isoformat(),
    }
