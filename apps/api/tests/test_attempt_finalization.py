"""Verify transaction boundaries with a fresh session after each request."""

import asyncio
import datetime as dt

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.modules.assessments.enums import AssessmentType, AttemptStatus
from app.modules.assessments.models import Assessment, Attempt, AttemptScore
from app.modules.assessments.seed import seed_demo_assessments
from app.modules.assessments.service import AssessmentService
from app.modules.learning.evidence_models import EvidenceEvent
from app.modules.learning.journey_models import LearningCompletion
from app.modules.learning.journey_service import JourneyService
from app.modules.learning.models import SkillAssessment


@pytest.mark.parametrize(
    "entry", ["submit_attempt", "get_attempt", "get_attempt_state", "get_attempt_results"]
)
async def test_atomic_finalization(db_session, test_student, monkeypatch, entry):
    await seed_demo_assessments(db_session)
    assessment_id = await db_session.scalar(
        select(Assessment.id).where(Assessment.assessment_type == AssessmentType.READING)
    )
    uid = test_student.id
    attempt = await AssessmentService.create_attempt(db_session, assessment_id, uid)
    expired = entry != "submit_attempt"
    if expired:
        attempt.expires_at = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=1)
    aid = attempt.id
    await db_session.commit()
    sessions = async_sessionmaker(db_session.bind, expire_on_commit=False)
    finalize = getattr(AssessmentService, entry)
    complete = JourneyService.complete

    async def fail_after_insert(*args, **kwargs):
        await complete(*args, **kwargs)
        raise RuntimeError("completion fault")

    scores = select(AttemptScore.id).where(AttemptScore.attempt_id == aid)
    completions = select(LearningCompletion).where(LearningCompletion.source_id == aid)
    snapshots = select(SkillAssessment.id).where(SkillAssessment.source_id == aid)
    with monkeypatch.context() as patch:
        patch.setattr(JourneyService, "complete", fail_after_insert)
        with pytest.raises(RuntimeError, match="completion fault"):
            async with sessions.begin() as db:
                await finalize(db, aid, uid)

    async with sessions() as db:
        assert (await db.get(Attempt, aid)).status == AttemptStatus.STARTED
        assert await db.scalar(scores) is None
        assert await db.scalar(completions) is None
        assert await db.scalar(snapshots) is None

    async with sessions.begin() as db:
        # A previous lookup in this request may already own the identity-map entry.
        cached = await db.get(Attempt, aid)
        assert cached.status == AttemptStatus.STARTED
        result = await finalize(db, aid, uid)
        if entry == "get_attempt":
            assert result.answers == []

    async def retry():
        async with sessions.begin() as db:
            _, score = await AssessmentService.submit_attempt(db, aid, uid)
            return score.id

    retries = await asyncio.gather(retry(), retry())
    async with sessions() as db:
        expected = AttemptStatus.EXPIRED if expired else AttemptStatus.SUBMITTED
        assert (await db.get(Attempt, aid)).status == expected
        assert retries == [(await db.scalars(scores)).one()] * 2
        event = (await db.scalars(completions)).one()
        assert (event.user_id, event.source_type) == (uid, "assessment")
        assert await db.scalar(snapshots) is not None
        # Legacy delivery has no verified exposure, so never fabricate a G1 event.
        assert (
            await db.scalar(
                select(EvidenceEvent.id).where(EvidenceEvent.activity_attempt_id == aid)
            )
            is None
        )
