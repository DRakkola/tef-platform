"""Guest-session schema foundation (Phase 1): ownership, FK, and uniqueness invariants.

Covers:
A. Migration 0047 lineage (revision, down_revision, upgrade/downgrade callables)
B. GuestSession persistence (UUID id, timestamps, expires_at)
C. Attempt ownership invariant: authenticated user XOR guest session
   (ck_attempts_single_owner rejects neither-identity and conflicting-identity)
D. Guest FK integrity and expires_at NOT NULL
E. Partial unique indexes: one CREATED/STARTED attempt per owner + assessment,
   across user-owned and guest-owned attempts, without cross-owner blocking
F. Unrelated uniques preserved (attempt_answers, attempt_delivered_items, attempt_scores)
"""

import hashlib
import importlib.util
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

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
    AttemptAnswer,
    AttemptDeliveredItem,
    AttemptScore,
    GuestSession,
    Question,
    Stimulus,
    TaskType,
)
from app.modules.users.models import User, UserRole

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_GUEST_TTL = timedelta(days=7)


def _now() -> datetime:
    return datetime.now(UTC)


def _guest_session() -> GuestSession:
    return GuestSession(expires_at=_now() + _GUEST_TTL)


def _assessment(title: str) -> Assessment:
    return Assessment(
        title=title,
        assessment_type=AssessmentType.READING,
        duration_seconds=3600,
        navigation_policy=NavigationPolicy.FREE,
        scoring_policy=ScoringPolicy.STANDARD_POINTS,
    )


def _attempt(
    assessment_id: uuid.UUID,
    *,
    user_id: uuid.UUID | None = None,
    guest_session_id: uuid.UUID | None = None,
    status: AttemptStatus = AttemptStatus.STARTED,
) -> Attempt:
    started = _now()
    return Attempt(
        assessment_id=assessment_id,
        user_id=user_id,
        guest_session_id=guest_session_id,
        status=status,
        started_at=started,
        expires_at=started + timedelta(minutes=60),
    )


async def _question(db_session: AsyncSession) -> Question:
    """Minimal question row for FK-dependent child tables."""
    prompt_text = "Quelle est la capitale de la France ?"
    content_hash = hashlib.sha256(b"guest-schema-stimulus").hexdigest()
    stimulus = Stimulus(
        title="Document de test",
        modality="reading",
        content_text="Texte de test pour les contraintes de schéma.",
        text_format="plain",
        word_count=6,
        register="courant",
        content_hash=content_hash,
    )
    db_session.add(stimulus)
    await db_session.flush()

    task_type = TaskType(
        modality="reading",
        code="guest_schema_task",
        name="Tâche de test",
        description="Tâche utilisée par les tests de schéma",
        is_active=True,
    )
    db_session.add(task_type)
    await db_session.flush()

    item_hash = hashlib.sha256(" ".join(prompt_text.lower().split()).encode()).hexdigest()
    question = Question(
        stimulus_id=stimulus.id,
        task_type_id=task_type.id,
        prompt=prompt_text,
        question_type=QuestionType.SINGLE_CHOICE,
        level="A2",
        target_cefr="A2",
        difficulty=2,
        difficulty_rating=2,
        points=1,
        is_live_delivered=False,
        item_hash=item_hash,
    )
    db_session.add(question)
    await db_session.flush()
    return question


# ---------------------------------------------------------------------------
# A. Migration lineage
# ---------------------------------------------------------------------------


def test_migration_0047_lineage_and_structure() -> None:
    migration_path = (
        Path(__file__).parent.parent / "alembic" / "versions" / "0047_guest_sessions.py"
    )
    assert migration_path.exists(), f"Migration file not found at {migration_path}"

    spec = importlib.util.spec_from_file_location("migration_0047", migration_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.revision == "0047_guest_sessions"
    assert mod.down_revision == "0046_diagnostic_exam"
    assert callable(mod.upgrade)
    assert callable(mod.downgrade)


# ---------------------------------------------------------------------------
# B. GuestSession persistence
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_guest_session_persists_with_expiry_and_timestamps(db_session: AsyncSession) -> None:
    session = _guest_session()
    db_session.add(session)
    await db_session.commit()

    loaded = await db_session.get(GuestSession, session.id)
    assert loaded is not None
    assert loaded.id is not None
    assert loaded.expires_at is not None
    assert loaded.created_at is not None
    assert loaded.updated_at is not None


@pytest.mark.asyncio
async def test_guest_session_requires_expires_at(db_session: AsyncSession) -> None:
    db_session.add(GuestSession(expires_at=None))  # type: ignore[arg-type]
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_guest_session_expires_at_is_indexed() -> None:
    indexes = {idx.name for idx in GuestSession.__table__.indexes}
    assert "ix_guest_sessions_expires_at" in indexes
    assert "ix_guest_sessions_id" in indexes


# ---------------------------------------------------------------------------
# C. Attempt ownership invariant (user XOR guest)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_authenticated_attempt_persists_with_user_and_no_guest(
    db_session: AsyncSession,
    test_student,
) -> None:
    asmt = _assessment("Owner: authenticated user")
    db_session.add(asmt)
    await db_session.flush()

    attempt = _attempt(asmt.id, user_id=test_student.id)
    db_session.add(attempt)
    await db_session.commit()

    loaded = await db_session.get(Attempt, attempt.id)
    assert loaded is not None
    assert loaded.user_id == test_student.id
    assert loaded.guest_session_id is None
    assert loaded.student_id == test_student.id


@pytest.mark.asyncio
async def test_guest_attempt_persists_with_session_and_no_user(db_session: AsyncSession) -> None:
    asmt = _assessment("Owner: guest session")
    guest = _guest_session()
    db_session.add_all([asmt, guest])
    await db_session.flush()

    attempt = _attempt(asmt.id, guest_session_id=guest.id)
    db_session.add(attempt)
    await db_session.commit()

    loaded = await db_session.get(Attempt, attempt.id)
    assert loaded is not None
    assert loaded.guest_session_id == guest.id
    assert loaded.user_id is None
    assert loaded.student_id is None


@pytest.mark.asyncio
async def test_attempt_rejects_missing_owner(
    db_session: AsyncSession,
    test_student,
) -> None:
    asmt = _assessment("Owner: neither")
    db_session.add(asmt)
    await db_session.flush()

    db_session.add(_attempt(asmt.id))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_attempt_rejects_conflicting_owner(
    db_session: AsyncSession,
    test_student,
) -> None:
    asmt = _assessment("Owner: both")
    guest = _guest_session()
    db_session.add_all([asmt, guest])
    await db_session.flush()

    db_session.add(_attempt(asmt.id, user_id=test_student.id, guest_session_id=guest.id))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_guest_session_relationship_round_trips(db_session: AsyncSession) -> None:
    asmt = _assessment("Relationship round trip")
    guest = _guest_session()
    db_session.add_all([asmt, guest])
    await db_session.flush()

    attempt = _attempt(asmt.id, guest_session_id=guest.id)
    db_session.add(attempt)
    await db_session.commit()

    loaded_guest = await db_session.get(GuestSession, guest.id)
    assert loaded_guest is not None

    # Explicit query instead of lazy relationship load (async context).
    owned = (
        (await db_session.execute(select(Attempt).where(Attempt.guest_session_id == guest.id)))
        .scalars()
        .all()
    )
    assert [a.id for a in owned] == [attempt.id]


# ---------------------------------------------------------------------------
# D. FK integrity
# ---------------------------------------------------------------------------


def test_attempt_guest_session_fk_declared_cascade() -> None:
    """FK to guest_sessions is declared with ON DELETE CASCADE (metadata-level)."""
    fks = list(Attempt.__table__.c.guest_session_id.foreign_keys)
    assert len(fks) == 1
    assert fks[0].target_fullname == "guest_sessions.id"
    assert fks[0].ondelete == "CASCADE"


@pytest.mark.asyncio
async def test_attempt_rejects_unknown_guest_session(db_session: AsyncSession) -> None:
    if db_session.get_bind().dialect.name != "postgresql":
        pytest.skip(
            "SQLite test connections do not enable PRAGMA foreign_keys "
            "(it is a no-op inside a transaction); runtime FK enforcement is "
            "asserted via metadata above and exercised on PostgreSQL."
        )

    asmt = _assessment("FK: unknown guest session")
    db_session.add(asmt)
    await db_session.flush()

    db_session.add(_attempt(asmt.id, guest_session_id=uuid.uuid4()))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


# ---------------------------------------------------------------------------
# E. Partial unique indexes (one in-flight attempt per owner + assessment)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_user_active_attempt_unique_per_assessment(
    db_session: AsyncSession,
    test_student,
) -> None:
    asmt = _assessment("Unique: user active")
    db_session.add(asmt)
    await db_session.flush()

    # A finished (SUBMITTED) attempt does not count as active.
    db_session.add(_attempt(asmt.id, user_id=test_student.id, status=AttemptStatus.SUBMITTED))
    await db_session.flush()

    # First active attempt for this user is allowed...
    db_session.add(_attempt(asmt.id, user_id=test_student.id, status=AttemptStatus.STARTED))
    await db_session.flush()

    # ...a second CREATED/STARTED attempt for the same user + assessment is not.
    db_session.add(_attempt(asmt.id, user_id=test_student.id, status=AttemptStatus.CREATED))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_user_active_attempt_allowed_for_other_users_and_assessments(
    db_session: AsyncSession,
    test_student,
) -> None:
    asmt_a = _assessment("Unique: other users")
    asmt_b = _assessment("Unique: other assessments, same user")
    db_session.add_all([asmt_a, asmt_b])
    await db_session.flush()

    other_user = User(
        email=f"other_{uuid.uuid4().hex[:8]}@example.com",
        role=UserRole.STUDENT,
        is_active=True,
        is_verified=True,
    )
    db_session.add(other_user)
    await db_session.flush()

    db_session.add(_attempt(asmt_a.id, user_id=test_student.id))
    # Same user, different assessment: allowed.
    db_session.add(_attempt(asmt_b.id, user_id=test_student.id))
    # Different user, same assessment: allowed.
    db_session.add(_attempt(asmt_a.id, user_id=other_user.id))
    await db_session.commit()


@pytest.mark.asyncio
async def test_guest_active_attempt_unique_per_assessment(db_session: AsyncSession) -> None:
    asmt = _assessment("Unique: guest active")
    guest = _guest_session()
    db_session.add_all([asmt, guest])
    await db_session.flush()

    db_session.add(_attempt(asmt.id, guest_session_id=guest.id, status=AttemptStatus.STARTED))
    await db_session.flush()

    db_session.add(_attempt(asmt.id, guest_session_id=guest.id, status=AttemptStatus.CREATED))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_guest_active_attempt_allowed_for_other_sessions_and_users(
    db_session: AsyncSession,
    test_student,
) -> None:
    asmt = _assessment("Unique: cross-owner independence")
    guest_one = _guest_session()
    guest_two = _guest_session()
    db_session.add_all([asmt, guest_one, guest_two])
    await db_session.flush()

    # Two different guest sessions may each hold an active attempt on the
    # same assessment, and an authenticated user may hold one as well.
    db_session.add(_attempt(asmt.id, guest_session_id=guest_one.id))
    db_session.add(_attempt(asmt.id, guest_session_id=guest_two.id))
    db_session.add(_attempt(asmt.id, user_id=test_student.id))
    await db_session.commit()


@pytest.mark.asyncio
async def test_active_unique_index_definitions_on_metadata() -> None:
    indexes = {idx.name: idx for idx in Attempt.__table__.indexes}
    user_idx = indexes.get("uq_attempts_active_user_assessment")
    guest_idx = indexes.get("uq_attempts_active_guest_assessment")
    assert user_idx is not None and user_idx.unique
    assert guest_idx is not None and guest_idx.unique
    assert [col.name for col in user_idx.columns] == ["user_id", "assessment_id"]
    assert [col.name for col in guest_idx.columns] == ["guest_session_id", "assessment_id"]


# ---------------------------------------------------------------------------
# F. Unrelated uniques preserved
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_attempt_score_unique_per_attempt(db_session: AsyncSession, test_student) -> None:
    asmt = _assessment("Uniques: attempt_scores")
    db_session.add(asmt)
    await db_session.flush()

    attempt = _attempt(asmt.id, user_id=test_student.id)
    db_session.add(attempt)
    await db_session.flush()

    db_session.add(
        AttemptScore(
            attempt_id=attempt.id,
            total_points=10.0,
            max_points=20.0,
            percentage=50.0,
        )
    )
    await db_session.flush()

    db_session.add(
        AttemptScore(
            attempt_id=attempt.id,
            total_points=12.0,
            max_points=20.0,
            percentage=60.0,
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_attempt_answer_unique_per_attempt_question(
    db_session: AsyncSession,
    test_student,
) -> None:
    asmt = _assessment("Uniques: attempt_answers")
    question = await _question(db_session)
    db_session.add(asmt)
    await db_session.flush()

    attempt = _attempt(asmt.id, user_id=test_student.id)
    db_session.add(attempt)
    await db_session.flush()

    db_session.add(AttemptAnswer(attempt_id=attempt.id, question_id=question.id))
    await db_session.flush()

    db_session.add(AttemptAnswer(attempt_id=attempt.id, question_id=question.id))
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_delivered_item_uniques_preserved(
    db_session: AsyncSession,
    test_student,
) -> None:
    asmt = _assessment("Uniques: attempt_delivered_items")
    question = await _question(db_session)
    db_session.add(asmt)
    await db_session.flush()

    attempt = _attempt(asmt.id, user_id=test_student.id)
    db_session.add(attempt)
    await db_session.flush()
    # Capture plain ids: rollback below expires ORM objects, and re-accessing
    # their attributes would trigger an async lazy refresh.
    attempt_id = attempt.id
    question_id = question.id

    db_session.add(
        AttemptDeliveredItem(
            attempt_id=attempt_id,
            question_id=question_id,
            order_index=1,
            stage=1,
            delivered_at=_now(),
        )
    )
    # Commit so the baseline row survives the rollback of each failed attempt below.
    await db_session.commit()

    # Duplicate (attempt_id, order_index).
    db_session.add(
        AttemptDeliveredItem(
            attempt_id=attempt_id,
            question_id=uuid.uuid4(),
            order_index=1,
            stage=1,
            delivered_at=_now(),
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

    # Duplicate (attempt_id, question_id) with a fresh order_index.
    db_session.add(
        AttemptDeliveredItem(
            attempt_id=attempt_id,
            question_id=question_id,
            order_index=2,
            stage=1,
            delivered_at=_now(),
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


# ---------------------------------------------------------------------------
# Model metadata sanity: guest_sessions table registered with expected shape
# ---------------------------------------------------------------------------


def test_guest_sessions_table_registered() -> None:
    from app.core.database import Base

    assert "guest_sessions" in Base.metadata.tables
    table = Base.metadata.tables["guest_sessions"]
    assert "id" in table.columns
    assert "created_at" in table.columns
    assert "updated_at" in table.columns
    assert "expires_at" in table.columns
    assert table.c["expires_at"].nullable is False
