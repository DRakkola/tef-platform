"""Regression tests for guest-session retention cleanup (SQLite-safe subset).

The full cascade behaviour (``ON DELETE CASCADE`` removing dependent attempts
and delivered items) is verified on PostgreSQL in
``test_guest_concurrency_postgres.py``; SQLite test connections do not enable
``PRAGMA foreign_keys``, so these tests assert the portable guarantees:
expired-past-window sessions are removed, still-valid sessions and claimed
attempts are preserved, and reruns are idempotent.
"""

from __future__ import annotations

import datetime
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.modules.assessments.diagnostic_service import should_stop
from app.modules.assessments.enums import AttemptStatus, QuestionType
from app.modules.assessments.models import (
    Assessment,
    Attempt,
    AttemptAnswer,
    AttemptDeliveredItem,
    GuestSession,
    Question,
    QuestionOption,
)
from app.modules.assessments.schemas import AdaptiveDiagnosticConfig
from app.modules.assessments.service import AssessmentService
from app.modules.users.models import User
from app.workers.tasks import cleanup_expired_guest_sessions_core
from tests.test_guest_claim import _seed_diagnostic


async def _deliver_and_submit(
    db: AsyncSession,
    assessment: Assessment,
    attempt: Attempt,
    guest_session_id: uuid.UUID,
) -> None:
    """Insert delivered items and submit so the attempt gets an authoritative score."""
    config = AdaptiveDiagnosticConfig.from_assessment(assessment.adaptive_config)
    offset = 0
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
        question = Question(
            prompt=f"Cleanup question {uuid.uuid4().hex[:6]}",
            question_type=QuestionType.SINGLE_CHOICE,
            response_type="single_choice",
            target_cefr="B1",
            difficulty=2 + (offset % 4),
            points=1,
            status="published",
            version=1,
        )
        db.add(question)
        await db.flush()
        option = QuestionOption(
            question_id=question.id, content="A", order_index=0, is_correct=True
        )
        db.add(option)
        await db.flush()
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
                selected_option_id=option.id,
                answered_at=datetime.datetime.now(datetime.UTC),
            )
        )
        await db.flush()
        offset += 1
    await AssessmentService.submit_attempt(
        db, attempt.id, current_user_id=None, guest_session_id=guest_session_id
    )


async def test_cleanup_removes_only_long_expired_unclaimed(db_session: AsyncSession) -> None:
    assessment = await _seed_diagnostic(db_session)

    old = GuestSession(
        expires_at=datetime.datetime.now(datetime.UTC)
        - datetime.timedelta(days=settings.GUEST_SESSION_RETENTION_DAYS + 5)
    )
    db_session.add(old)
    await db_session.flush()
    await AssessmentService.create_attempt(db_session, assessment.id, guest_session_id=old.id)

    recent = GuestSession(
        expires_at=datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=1)
    )
    db_session.add(recent)
    await db_session.flush()
    await AssessmentService.create_attempt(db_session, assessment.id, guest_session_id=recent.id)

    valid = GuestSession(
        expires_at=datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=1)
    )
    db_session.add(valid)
    await db_session.flush()
    await AssessmentService.create_attempt(db_session, assessment.id, guest_session_id=valid.id)
    await db_session.commit()

    result = await cleanup_expired_guest_sessions_core(db_session)
    assert result["deleted_sessions_count"] == 1

    assert await db_session.get(GuestSession, old.id) is None
    # Expired only one hour ago: inside the retention window, must survive.
    assert await db_session.get(GuestSession, recent.id) is not None
    assert await db_session.get(GuestSession, valid.id) is not None

    again = await cleanup_expired_guest_sessions_core(db_session)
    assert again["deleted_sessions_count"] == 0


async def test_cleanup_never_removes_claimed_attempt(
    db_session: AsyncSession,
    test_student: User,
) -> None:
    assessment = await _seed_diagnostic(db_session)
    guest = GuestSession(
        expires_at=datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=1)
    )
    db_session.add(guest)
    await db_session.flush()
    attempt = await AssessmentService.create_attempt(
        db_session, assessment.id, guest_session_id=guest.id
    )
    await _deliver_and_submit(db_session, assessment, attempt, guest.id)
    await AssessmentService.claim_guest_attempts(
        db_session, user_id=test_student.id, guest_session_id=guest.id
    )
    await db_session.commit()

    # Age the now-unclaimed session far past retention and clean up.
    await db_session.refresh(guest)
    guest.expires_at = datetime.datetime.now(datetime.UTC) - datetime.timedelta(
        days=settings.GUEST_SESSION_RETENTION_DAYS + 5
    )
    await db_session.commit()

    await cleanup_expired_guest_sessions_core(db_session)

    survivor = await db_session.scalar(
        select(Attempt).where(Attempt.id == attempt.id).options(selectinload(Attempt.score))
    )
    assert survivor is not None
    assert survivor.user_id == test_student.id
    assert survivor.guest_session_id is None
    assert survivor.status == AttemptStatus.SUBMITTED
    assert survivor.score is not None


async def test_cleanup_is_bounded_by_batch_size(db_session: AsyncSession) -> None:
    """A large number of expired sessions is deleted across bounded batches."""
    assessment = await _seed_diagnostic(db_session)
    original = settings.GUEST_SESSION_CLEANUP_BATCH_SIZE
    settings.GUEST_SESSION_CLEANUP_BATCH_SIZE = 2
    try:
        for _ in range(5):
            expired = GuestSession(
                expires_at=datetime.datetime.now(datetime.UTC)
                - datetime.timedelta(days=settings.GUEST_SESSION_RETENTION_DAYS + 5)
            )
            db_session.add(expired)
            await db_session.flush()
            await AssessmentService.create_attempt(
                db_session, assessment.id, guest_session_id=expired.id
            )
        await db_session.commit()

        result = await cleanup_expired_guest_sessions_core(db_session)
        assert result["deleted_sessions_count"] == 5
        assert result["batches"] == 3
    finally:
        settings.GUEST_SESSION_CLEANUP_BATCH_SIZE = original
