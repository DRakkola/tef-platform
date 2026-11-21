"""Source-checked legacy exercise retagging and atomic diagnostic release activation."""

from __future__ import annotations

import datetime
import json
import tempfile
import uuid
from pathlib import Path

import yaml
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.diagnostic_confirmation import normalized_tags
from app.modules.admin.diagnostic_proposals import fingerprint
from app.modules.admin.diagnostic_staging import _digest, existing_draft_matches, protected_snapshot
from app.modules.admin.diagnostic_taxonomy import VERSION_ID, build_diagnostic_catalog
from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.admin.models import AuditEvent, ExerciseVersion, TaxonomyVersion
from app.modules.admin.service import AuditService
from app.modules.admin.tagging_service import TaggingValidationEngine
from app.modules.admin.taxonomy_schemas import TaxonomyVersionUpdate
from app.modules.admin.taxonomy_seeder import TaxonomySeeder
from app.modules.admin.taxonomy_service import TaxonomyService
from app.modules.assessments.models import Skill
from app.modules.learning.models import Exercise, ExerciseSkill
from app.modules.users.models import User, UserRole

EXTENSION_CODES = frozenset(
    {
        "grammatical_agreement.past_participle_pronominal",
        "grammatical_agreement.past_participle_infinitive",
        "articles_and_determiners.indefinite_quantifier",
        "pronoun_usage.combined_object_order",
        "preposition_usage.adjective_government",
        "negation_structures.expletive_ne",
        "sentence_structure.absolute_participial",
        "relative_clauses.compound_relative",
        "conditional_structures.mixed_time",
        "conditional_structures.inverted_hypothesis",
    }
)


def load_manifest():
    return json.loads(
        (Path(__file__).parent / "seed/legacy_exercise_v2_targets.json").read_text(encoding="utf-8")
    )


def exercise_content(exercise):
    fields = (
        "title",
        "instructions",
        "category",
        "domain",
        "level",
        "difficulty",
        "question_type",
        "response_type",
        "passage_text",
        "media_url",
        "prompt",
        "explanation",
        "points",
        "options_payload",
        "is_published",
        "status",
        "task_type_id",
    )
    return {
        name: getattr(value, "value", str(value) if isinstance(value, uuid.UUID) else value)
        for name in fields
        for value in [getattr(exercise, name)]
    }


def exercise_source(exercise):
    return {
        "content": exercise_content(exercise),
        "version": exercise.version,
        "tags": normalized_tags(exercise.skills),
    }


def freeze_exercise(exercise, version, actor_id):
    fields = (
        "title",
        "instructions",
        "category",
        "domain",
        "level",
        "difficulty",
        "prompt",
        "explanation",
        "points",
        "options_payload",
        "response_type",
        "passage_text",
        "media_url",
    )
    content = exercise_content(exercise)
    return ExerciseVersion(
        exercise_id=exercise.id,
        version=version,
        created_by_user_id=actor_id,
        **{key: content[key] for key in fields},
    )


async def rollout_snapshot(db, old_ids, exercise_ids, version_ids):
    protected = await protected_snapshot(db, old_ids)
    protected.pop("taxonomy_versions", None)
    protected["release_metadata"] = await _digest(
        db,
        TaxonomyVersion.__table__,
        exclude_columns={"status", "activated_at", "archived_at", "updated_at"},
    )
    protected["exercise_content"] = await _digest(
        db, Exercise.__table__, exclude_columns={"version", "updated_at", "updated_by_user_id"}
    )
    protected["existing_exercise_versions"] = await _digest(
        db, ExerciseVersion.__table__, ExerciseVersion.id.in_(version_ids)
    )
    protected["other_exercise_tags"] = await _digest(
        db, ExerciseSkill.__table__, ExerciseSkill.exercise_id.not_in(exercise_ids)
    )
    from app.core.database import Base

    for name in ("exercise_attempts", "exercise_attempt_answers", "mistakes"):
        if name in Base.metadata.tables:
            protected[name] = await _digest(db, Base.metadata.tables[name])
    return protected


async def extend_diagnostic_catalog(db):
    catalog = build_diagnostic_catalog()
    release = await db.scalar(
        select(TaxonomyVersion).where(TaxonomyVersion.id == uuid.UUID(VERSION_ID)).with_for_update()
    )
    if not release:
        raise AppException(
            "Stage the diagnostic catalog first", "DIAGNOSTIC_RELEASE_UNAVAILABLE", 409
        )
    if await existing_draft_matches(db, release, catalog):
        return release, []
    base = {**catalog, "skills": [s for s in catalog["skills"] if s["code"] not in EXTENSION_CODES]}
    if release.status != TaxonomyLifecycleStatus.DRAFT or not await existing_draft_matches(
        db, release, base
    ):
        raise AppException(
            "The diagnostic catalog has unexpected editorial changes", "TAXONOMY_DRAFT_EDITED", 409
        )
    # The canonical seeder preserves active V1 task metadata while extending a draft.
    with tempfile.TemporaryDirectory(prefix="tef-v2-exercise-extension-") as directory:
        path = Path(directory) / "catalog.yaml"
        path.write_text(yaml.safe_dump(catalog, allow_unicode=True), encoding="utf-8")
        await TaxonomySeeder.seed(db, path, force_archive_others=False, commit=False)
        await db.flush()
    if not await existing_draft_matches(db, release, catalog):
        raise AppException(
            "The extended catalog does not match its standard", "TAXONOMY_EXTENSION_FAILED", 409
        )
    return release, sorted(EXTENSION_CODES)


async def migrate_exercises_and_activate(
    db, actor_id, *, apply=False, manifest=None, progress=None
):
    actor = await db.get(User, actor_id)
    if not actor or not actor.is_active or actor.role != UserRole.ADMIN:
        raise AppException("An active administrator is required", "FORBIDDEN", 403)
    entries = load_manifest() if manifest is None else manifest
    ids = [uuid.UUID(entry["id"]) for entry in entries]
    if not ids or len(set(ids)) != len(ids):
        raise AppException(
            "The rollout manifest must contain distinct exercises", "INVALID_MANIFEST", 422
        )
    # Serialize release transitions before taking content locks.
    releases = list(
        (
            await db.scalars(select(TaxonomyVersion).order_by(TaxonomyVersion.id).with_for_update())
        ).all()
    )
    old_ids = [v.id for v in releases if str(v.id) != VERSION_ID]
    exercises = list(
        (
            await db.scalars(
                select(Exercise)
                .where(Exercise.id.in_(ids))
                .order_by(Exercise.id)
                .with_for_update(of=Exercise)
                .execution_options(populate_existing=True)
                .options(selectinload(Exercise.skills))
            )
        ).all()
    )
    by_id = {str(e.id): e for e in exercises}
    if len(by_id) != len(ids):
        raise AppException("A manifest exercise is missing", "EXERCISE_SOURCE_DRIFT", 409)
    version_ids = list((await db.scalars(select(ExerciseVersion.id))).all())
    before = await rollout_snapshot(db, old_ids, ids, version_ids)
    release, added = await extend_diagnostic_catalog(db)
    skills = {
        s.code: s
        for s in (
            await db.scalars(select(Skill).where(Skill.taxonomy_version_id == release.id))
        ).all()
    }
    plans = []
    already = []
    for index, entry in enumerate(entries):
        ex = by_id[entry["id"]]
        desired = [
            {
                "skill_id": skills[t["code"]].id,
                "role": t["role"],
                "weight": t["weight"],
                "context": t["context"],
            }
            for t in entry["tags"]
        ]
        content_matches = fingerprint(exercise_content(ex)) == entry["content_sha256"]
        if (
            content_matches
            and ex.version == entry["source_version"] + 1
            and normalized_tags(ex.skills) == normalized_tags(desired)
        ):
            already.append(str(ex.id))
            continue
        if not content_matches or fingerprint(exercise_source(ex)) != entry["source_sha256"]:
            raise AppException(
                f"Exercise {ex.id} changed after review; no rollout was applied",
                "EXERCISE_SOURCE_DRIFT",
                409,
            )
        await TaggingValidationEngine.validate_skill_tags(db, desired, ex.task_type_id)
        plans.append((ex, entry, desired))
        if progress and (index + 1) % 20 == 0:
            progress({"checked_exercises": index + 1, "total": len(entries)})
    frozen = set(
        (await db.execute(select(ExerciseVersion.exercise_id, ExerciseVersion.version))).all()
    )
    new_tags = []
    audit_rows = []
    now = datetime.datetime.now(datetime.UTC)
    for ex, entry, desired in plans:
        previous_tags = [
            {
                "skill_id": str(t.skill_id),
                "subskill_id": str(t.subskill_id) if t.subskill_id else None,
                "role": getattr(t.role, "value", t.role),
                "weight": t.weight,
                "context": t.context,
            }
            for t in ex.skills
        ]
        old_version = ex.version
        if (ex.id, old_version) not in frozen:
            db.add(freeze_exercise(ex, old_version, actor_id))
        ex.version += 1
        if (ex.id, ex.version) in frozen:
            raise AppException(
                "The next exercise version is already frozen", "EXERCISE_VERSION_CONFLICT", 409
            )
        db.add(freeze_exercise(ex, ex.version, actor_id))
        ex.updated_at = now
        ex.updated_by_user_id = actor_id
        new_tags.extend(
            {"id": uuid.uuid4(), "exercise_id": ex.id, "subskill_id": None, **tag}
            for tag in desired
        )
        audit_rows.append(
            {
                "id": uuid.uuid4(),
                "actor_user_id": actor_id,
                "action": "migrate_diagnostic_exercise",
                "entity_type": "exercise",
                "entity_id": ex.id,
                "payload": {
                    "source_sha256": entry["source_sha256"],
                    "from_version": old_version,
                    "to_version": ex.version,
                    "previous_tags": previous_tags,
                    "targets": [{**tag, "skill_id": str(tag["skill_id"])} for tag in desired],
                    "review_flags": entry["review_flags"],
                    "method": "user_requested_content_mapping",
                    "independent_item_review": False,
                },
            }
        )
    if plans:
        await db.execute(
            delete(ExerciseSkill).where(
                ExerciseSkill.exercise_id.in_([ex.id for ex, _, _ in plans])
            )
        )
        await db.execute(insert(ExerciseSkill), new_tags)
        await db.execute(insert(AuditEvent), audit_rows)
    await TaxonomyService.update_version(
        db,
        release.id,
        TaxonomyVersionUpdate(status=TaxonomyLifecycleStatus.ACTIVE),
        actor_id=actor_id,
    )
    await db.flush()
    after = await rollout_snapshot(db, old_ids, ids, version_ids)
    if before != after:
        await db.rollback()
        raise AppException(
            "Protected content or history changed; rollout rolled back",
            "DIAGNOSTIC_ROLLOUT_INVARIANT",
            409,
        )
    stored = (
        await db.execute(
            select(
                ExerciseSkill.exercise_id,
                ExerciseSkill.skill_id,
                ExerciseSkill.role,
                ExerciseSkill.weight,
                ExerciseSkill.context,
            ).where(ExerciseSkill.exercise_id.in_(ids))
        )
    ).all()
    grouped = {}
    for row in stored:
        grouped.setdefault(str(row.exercise_id), []).append(dict(row._mapping))
    if any(
        normalized_tags(grouped.get(entry["id"], []))
        != normalized_tags([{"skill_id": skills[t["code"]].id, **t} for t in entry["tags"]])
        for entry in entries
    ):
        await db.rollback()
        raise AppException(
            "Stored targets do not match the rollout manifest", "DIAGNOSTIC_ROLLOUT_INVARIANT", 409
        )
    active_ids = list(
        (
            await db.scalars(
                select(TaxonomyVersion.id).where(
                    TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE
                )
            )
        ).all()
    )
    if active_ids != [release.id]:
        raise AppException(
            "The rollout must leave exactly one active release", "DIAGNOSTIC_ROLLOUT_INVARIANT", 409
        )
    report = {
        "mode": "apply" if apply else "rehearsal",
        "exercises_migrated": len(plans),
        "already_migrated": len(already),
        "targets": sum(len(e["tags"]) for e in entries),
        "added_skills": added,
        "active_release": release.version,
        "previous_releases": [{"version": v.version, "status": v.status.value} for v in releases],
        "protected_records_unchanged": True,
        "before": before,
        "after": after,
        "review_flags": [
            {"id": e["id"], "flags": e["review_flags"]} for e in entries if e["review_flags"]
        ],
        "committed": False,
    }
    await AuditService.log_event(
        db,
        actor_id,
        "activate_diagnostic_exercises",
        "taxonomy_version",
        release.id,
        {
            k: report[k]
            for k in (
                "exercises_migrated",
                "targets",
                "added_skills",
                "protected_records_unchanged",
            )
        },
    )
    if apply:
        await db.commit()
        report["committed"] = True
    else:
        await db.rollback()
    return report
