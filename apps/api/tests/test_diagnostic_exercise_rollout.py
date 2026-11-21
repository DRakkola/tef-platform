"""Atomic V2 activation with source-matched exercise revisions and retained history."""

import copy
import uuid

import pytest
import pytest_asyncio
import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.diagnostic_exercise_rollout import (
    EXTENSION_CODES,
    exercise_content,
    exercise_source,
    freeze_exercise,
    load_manifest,
    migrate_exercises_and_activate,
)
from app.modules.admin.diagnostic_proposals import fingerprint
from app.modules.admin.diagnostic_taxonomy import VERSION_ID, build_diagnostic_catalog
from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.admin.models import AuditEvent, ExerciseVersion, TaxonomyVersion
from app.modules.admin.taxonomy_seeder import TaxonomySeeder
from app.modules.assessments.models import Skill
from app.modules.learning.models import Exercise, ExerciseAttempt, ExerciseSkill
from app.modules.learning.readiness_models import SkillEvidence
from app.modules.learning.schemas import ExerciseAttemptRequest
from app.modules.learning.service import LearningService
from app.modules.users.models import User


@pytest_asyncio.fixture
async def legacy_rollout(db_session, tmp_path):
    db_session.autoflush = False
    await TaxonomySeeder.seed(db_session)
    catalog = build_diagnostic_catalog()
    catalog["skills"] = [s for s in catalog["skills"] if s["code"] not in EXTENSION_CODES]
    for task, codes in catalog["task_type_skills"].items():
        catalog["task_type_skills"][task] = [c for c in codes if c not in EXTENSION_CODES]
    path = tmp_path / "staged.yaml"
    path.write_text(yaml.safe_dump(catalog, allow_unicode=True), encoding="utf-8")
    await TaxonomySeeder.seed(db_session, path, force_archive_others=False)
    admin = User(email="rollout-admin@example.test", role="admin", is_active=True)
    student = User(email="rollout-student@example.test", role="student", is_active=True)
    db_session.add_all([admin, student])
    await db_session.flush()
    old = await db_session.scalar(
        select(Skill).where(
            Skill.code == "grammatical_agreement",
            Skill.taxonomy_version_id != uuid.UUID(VERSION_ID),
        )
    )
    entries = []
    ids = []
    template = load_manifest()[0]["tags"][0]["context"]
    for i, code in enumerate(
        ["grammatical_agreement.noun_adjective", "grammatical_agreement.past_participle_pronominal"]
    ):
        ex = Exercise(
            title=f"Exercise {i}",
            category="grammar",
            prompt=f"Choose the answer for example {i}",
            options_payload=[
                {"id": "one", "content": "Answer", "is_correct": True},
                {"id": "two", "content": "Other", "is_correct": False},
            ],
            points=2,
            is_published=True,
            status="published",
        )
        ex.skills = [ExerciseSkill(skill_id=old.id, role="primary", weight=1)]
        db_session.add(ex)
        await db_session.flush()
        ids.append(ex.id)
        entries.append(
            {
                "id": str(ex.id),
                "source_version": ex.version,
                "source_sha256": fingerprint(exercise_source(ex)),
                "content_sha256": fingerprint(exercise_content(ex)),
                "tags": [
                    {
                        "code": code,
                        "role": "primary",
                        "weight": 1,
                        "context": copy.deepcopy(template),
                    }
                ],
                "review_flags": [],
            }
        )
    entries[0]["tags"][0]["weight"] = 0.8
    entries[0]["tags"].append(
        {
            "code": "grammatical_agreement.subject_verb",
            "role": "secondary",
            "weight": 0.2,
            "context": {**copy.deepcopy(template), "evidence_type": "SUPPORTING"},
        }
    )
    first = await db_session.get(Exercise, ids[0])
    frozen = freeze_exercise(first, first.version, admin.id)
    db_session.add(frozen)
    await db_session.flush()
    attempt = ExerciseAttempt(
        exercise_id=first.id,
        exercise_version_id=frozen.id,
        user_id=student.id,
        is_correct=True,
        points_awarded=2,
    )
    db_session.add(attempt)
    await db_session.commit()
    return {
        "actor": admin.id,
        "student": student.id,
        "ids": ids,
        "entries": entries,
        "old_version": frozen.id,
        "old_attempt": attempt.id,
        "old_skill": old.id,
    }


@pytest.mark.asyncio
async def test_rollout_rehearsal_apply_idempotence_and_frozen_history(db_session, legacy_rollout):
    case = legacy_rollout
    rehearsal = await migrate_exercises_and_activate(
        db_session, case["actor"], manifest=case["entries"]
    )
    assert not rehearsal["committed"] and rehearsal["exercises_migrated"] == 2
    assert (
        await db_session.get(TaxonomyVersion, uuid.UUID(VERSION_ID))
    ).status == TaxonomyLifecycleStatus.DRAFT
    assert (await db_session.get(Exercise, case["ids"][0])).version == 1
    applied = await migrate_exercises_and_activate(
        db_session, case["actor"], manifest=case["entries"], apply=True
    )
    assert applied["committed"] and applied["protected_records_unchanged"]
    assert len(applied["added_skills"]) == 10
    assert (
        await db_session.get(TaxonomyVersion, uuid.UUID(VERSION_ID))
    ).status == TaxonomyLifecycleStatus.ACTIVE
    assert (
        await db_session.scalar(
            select(func.count(TaxonomyVersion.id)).where(
                TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE
            )
        )
        == 1
    )
    ex = await db_session.scalar(
        select(Exercise)
        .where(Exercise.id == case["ids"][0])
        .options(selectinload(Exercise.skills).selectinload(ExerciseSkill.skill))
        .execution_options(populate_existing=True)
    )
    assert ex.version == 2 and ex.is_published and ex.status == "published"
    assert all(t.skill.taxonomy_version_id == uuid.UUID(VERSION_ID) for t in ex.skills)
    assert (await db_session.get(ExerciseAttempt, case["old_attempt"])).exercise_version_id == case[
        "old_version"
    ]
    assert (await db_session.get(ExerciseVersion, case["old_version"])).version == 1
    again = await migrate_exercises_and_activate(
        db_session, case["actor"], manifest=case["entries"], apply=True
    )
    assert again["exercises_migrated"] == 0 and again["already_migrated"] == 2
    assert (
        await db_session.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.action == "migrate_diagnostic_exercise"
            )
        )
        == 2
    )


@pytest.mark.asyncio
async def test_source_drift_prevents_activation_and_rolls_back_catalog_extension(
    db_session, legacy_rollout
):
    case = legacy_rollout
    ex = await db_session.get(Exercise, case["ids"][1])
    ex.prompt = "An author changed this exercise"
    await db_session.commit()
    with pytest.raises(AppException) as error:
        await migrate_exercises_and_activate(
            db_session, case["actor"], manifest=case["entries"], apply=True
        )
    assert error.value.code == "EXERCISE_SOURCE_DRIFT"
    await db_session.rollback()
    assert (
        await db_session.get(TaxonomyVersion, uuid.UUID(VERSION_ID))
    ).status == TaxonomyLifecycleStatus.DRAFT
    assert not await db_session.scalar(
        select(Skill.id).where(
            Skill.taxonomy_version_id == uuid.UUID(VERSION_ID),
            Skill.code == "grammatical_agreement.past_participle_pronominal",
        )
    )
    assert (await db_session.get(Exercise, case["ids"][0])).version == 1


@pytest.mark.asyncio
async def test_post_write_verification_failure_rolls_back_the_entire_switch(
    db_session, legacy_rollout, monkeypatch
):
    from app.modules.admin import diagnostic_exercise_rollout as rollout

    real_snapshot = rollout.rollout_snapshot
    calls = 0

    async def changed_snapshot(*args, **kwargs):
        nonlocal calls
        result = await real_snapshot(*args, **kwargs)
        calls += 1
        if calls == 2:
            result["unexpected_change"] = True
        return result

    monkeypatch.setattr(rollout, "rollout_snapshot", changed_snapshot)
    case = legacy_rollout
    with pytest.raises(AppException) as error:
        await migrate_exercises_and_activate(
            db_session, case["actor"], manifest=case["entries"], apply=True
        )
    assert error.value.code == "DIAGNOSTIC_ROLLOUT_INVARIANT"
    assert (
        await db_session.get(TaxonomyVersion, uuid.UUID(VERSION_ID))
    ).status == TaxonomyLifecycleStatus.DRAFT
    assert (await db_session.get(Exercise, case["ids"][0])).version == 1
    assert (
        await db_session.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.action == "migrate_diagnostic_exercise"
            )
        )
        == 0
    )


@pytest.mark.asyncio
async def test_student_cannot_roll_out_and_diagnostic_repetitions_share_evidence_cluster(
    db_session, legacy_rollout
):
    case = legacy_rollout
    with pytest.raises(AppException) as error:
        await migrate_exercises_and_activate(
            db_session, case["student"], manifest=case["entries"], apply=True
        )
    assert error.value.code == "FORBIDDEN"
    await migrate_exercises_and_activate(
        db_session, case["actor"], manifest=case["entries"], apply=True
    )
    for key in ["diagnostic-first", "diagnostic-repeat"]:
        await LearningService.submit_exercise_attempt(
            db_session,
            case["ids"][0],
            case["student"],
            ExerciseAttemptRequest(selected_option_index=0, idempotency_key=key),
        )
    evidence = list(
        (
            await db_session.scalars(
                select(SkillEvidence).where(SkillEvidence.student_id == case["student"])
            )
        ).all()
    )
    assert len(evidence) == 4
    assert len({e.metadata_payload["document_cluster"] for e in evidence}) == 1
    for item in evidence:
        assert item.taxonomy_version_id == uuid.UUID(VERSION_ID)
        assert item.metadata_payload["weighting_model"] == "question_diagnostic_v1"
        assert item.metadata_payload["exercise_version"] == 2
        assert item.metadata_payload["points_possible"] == 2 * item.weight
        assert item.raw_score == 2 * item.weight
        assert item.normalized_score == 100
    assert (await db_session.get(ExerciseAttempt, case["old_attempt"])).exercise_version_id == case[
        "old_version"
    ]
