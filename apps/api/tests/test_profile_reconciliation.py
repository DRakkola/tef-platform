"""Backfill and independently verify legacy history on the isolated test database."""

import datetime as dt
import uuid
from collections import Counter

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.cli import learning_profile as cli
from app.modules.assessments.models import Skill
from app.modules.learning.models import SkillEvidence
from app.modules.learning.profile_models import Observation, ProfileSnapshot
from tests.test_learning_journey import exercises


@pytest.mark.asyncio
async def test_backfill_and_reconcile_incomplete_history(db_session, test_student, monkeypatch):
    monkeypatch.setattr(
        cli, "async_session_factory", async_sessionmaker(db_session.bind, expire_on_commit=False)
    )
    uid = test_student.id
    db = db_session
    await exercises(db, 1)
    skill = await db.scalar(select(Skill).where(Skill.name == "Lecture ciblée"))
    at = dt.datetime.now(dt.UTC) - dt.timedelta(days=110)
    for kind in ["assessment_item", "exercise", "assessment"]:
        db.add(
            SkillEvidence(
                student_id=uid,
                skill_id=skill.id,
                source_type=kind,
                source_id=uuid.uuid4(),
                raw_score=1,
                normalized_score=100,
                observed_at=at,
                metadata_payload={"modality": "reading", "question_id": "same", "level": "B2"},
            )
        )
    await db.commit()
    audit = await cli.run(student=uid)
    assert audit["non_comparable"] == 2 and audit["repeat_material"] == 1
    before = await cli.run(student=uid, verify=True)
    assert before["missing"] == 2 and before["missing_snapshot"] == 1
    assert cli.verification_failed(before)
    for _ in range(2):
        await cli.run(apply=True, student=uid)
        verified = await cli.run(student=uid, verify=True)
        assert verified["matched"] == 2
        assert not cli.verification_failed(verified)
    snapshot = await db.get(ProfileSnapshot, uid)
    assert snapshot.skills == {"reading": [], "listening": [], "writing": [], "speaking": []}
    first, second = list(await db.scalars(select(Observation)))
    assert not first.data["independent"] and not second.data["independent"]
    assert first.observed_at.replace(tzinfo=dt.UTC) == at
    first.data = {**first.data, "score": 0}
    second.id = uuid.uuid4()
    snapshot.skills = {"reading": [{"mastery": 100}]}
    await db.commit()
    for _ in range(2):
        counts = await cli.run(student=uid, verify=True)
        assert counts["missing"] == counts["unexpected"] == counts["mismatched"] == 1
        assert counts["stale_snapshot"] == 1
        assert cli.verification_failed(counts)
    assert list(await db.scalars(select(SkillEvidence.normalized_score))) == [100, 100, 100]


@pytest.mark.asyncio
async def test_verification_fails_closed():
    assert cli.verification_failed(Counter())
    assert cli.verification_failed(Counter(students=1, pending=1))
    assert cli.verification_failed(Counter(students=1, duplicate=1))
    with pytest.raises(ValueError, match="read-only"):
        await cli.run(apply=True, verify=True)


@pytest.mark.asyncio
async def test_accuracy_repair_requires_matching_denominator_and_missing_count(
    db_session, test_student
):
    from app.modules.learning.models import StudentSkill

    db = db_session
    await exercises(db, 1)
    skill = await db.scalar(select(Skill).where(Skill.name == "Lecture ciblée"))
    uid = test_student.id
    row = StudentSkill(user_id=uid, skill_id=skill.id, attempts_count=2, successful_attempts=0)
    db.add(row)
    for _ in range(2):
        db.add(
            SkillEvidence(
                student_id=uid,
                skill_id=skill.id,
                source_type="exercise",
                source_id=uuid.uuid4(),
                raw_score=1,
                normalized_score=100,
                observed_at=dt.datetime.now(dt.UTC),
                metadata_payload={"question_id": "repeat"},
            )
        )
    await db.flush()
    assert (await cli.repair_accuracy(db, uid, apply=True))["incompatible"] == 1
    assert row.successful_attempts == 0
    row.attempts_count = 1
    await db.flush()
    assert (await cli.repair_accuracy(db, uid, apply=False))["missing_counts"] == 1
    assert row.successful_attempts == 0
    assert (await cli.repair_accuracy(db, uid, apply=True))["successes"] == 1
    assert row.successful_attempts == 1
    await db.flush()
    assert (await cli.repair_accuracy(db, uid, apply=True))["unchanged"] == 1
    assert row.attempts_count == 1 and row.successful_attempts == 1
    assert list(await db.scalars(select(SkillEvidence.normalized_score))) == [100, 100]
