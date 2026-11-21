"""Shared entry and retake policy for the preliminary reading diagnostic."""

import datetime
import uuid
from typing import TypedDict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.assessments.enums import AssessmentType, AttemptStatus
from app.modules.assessments.models import Assessment, Attempt, AttemptScore

RESUME_HOURS = 24
RETAKE_DAYS = 7


async def lock_diagnostic_publication(db: AsyncSession) -> None:
    """Serialize seed and admin publication decisions for the public reading entry."""
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy import func

        await db.execute(select(func.pg_advisory_xact_lock(0x54454644494147)))


class DiagnosticEntryState(TypedDict):
    active_attempt_id: uuid.UUID | None
    last_result_id: uuid.UUID | None
    retake_available_at: datetime.datetime | None


def as_utc(value: datetime.datetime) -> datetime.datetime:
    return value.replace(tzinfo=datetime.UTC) if value.tzinfo is None else value


async def entry_state(
    db: AsyncSession,
    *,
    assessment_id: uuid.UUID,
    user_id: uuid.UUID | None,
    guest_session_id: uuid.UUID | None,
) -> DiagnosticEntryState:
    """Find the owner's resumable attempt and latest usable reading result.

    Retakes are limited across published reading diagnostics, including when a
    newer assessment replaces the previous one. Incomplete work never consumes
    the cooldown.
    """
    state: DiagnosticEntryState = {
        "active_attempt_id": None,
        "last_result_id": None,
        "retake_available_at": None,
    }
    if user_id is None and guest_session_id is None:
        return state
    owner = Attempt.user_id == user_id if user_id else Attempt.guest_session_id == guest_session_id
    now = datetime.datetime.now(datetime.UTC)
    active = await db.scalar(
        select(Attempt.id)
        .join(Assessment, Assessment.id == Attempt.assessment_id)
        .where(
            owner,
            Assessment.is_diagnostic.is_(True),
            Assessment.assessment_type == AssessmentType.READING,
            Attempt.status == AttemptStatus.STARTED,
            Attempt.expires_at > now,
        )
        .order_by((Attempt.assessment_id == assessment_id).desc(), Attempt.started_at.desc())
        .limit(1)
    )
    state["active_attempt_id"] = active
    latest = await db.scalar(
        select(Attempt)
        .join(Assessment, Assessment.id == Attempt.assessment_id)
        .join(AttemptScore, AttemptScore.attempt_id == Attempt.id)
        .where(
            owner,
            Assessment.is_diagnostic.is_(True),
            Assessment.assessment_type == AssessmentType.READING,
            Attempt.status == AttemptStatus.SUBMITTED,
            AttemptScore.estimated_level.is_not(None),
        )
        .options(selectinload(Attempt.score))
        .order_by(Attempt.submitted_at.desc())
        .limit(1)
    )
    if latest is not None and latest.submitted_at is not None:
        state["last_result_id"] = latest.id
        available = as_utc(latest.submitted_at) + datetime.timedelta(days=RETAKE_DAYS)
        if available > now:
            state["retake_available_at"] = available
    return state
