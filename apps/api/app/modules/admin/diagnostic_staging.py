"""Stage the new catalog without changing active releases or learning records."""

from __future__ import annotations

import hashlib
import json
import tempfile
import uuid
from pathlib import Path

import yaml
from sqlalchemy import select, tuple_

from app.core.exceptions import AppException
from app.modules.admin.diagnostic_taxonomy import VERSION_ID, build_diagnostic_catalog
from app.modules.admin.enums import TaxonomyLifecycleStatus
from app.modules.admin.models import (
    SkillLevelDescriptor,
    SkillModality,
    SkillRelation,
    TaskTypeSkill,
    TaxonomyVersion,
)
from app.modules.admin.service import AuditService
from app.modules.admin.taxonomy_seeder import TaxonomySeeder
from app.modules.assessments.models import Skill, TaskType


async def _digest(db, table, predicate=None, *, exclude_columns=None):
    # Keyset pages work through Supabase transaction pooling; server cursors do not.
    keys = list(table.primary_key.columns)
    columns = [column for column in table.c if column.name not in (exclude_columns or set())]
    statement = select(*columns).order_by(*keys).limit(200)
    if predicate is not None:
        statement = statement.where(predicate)
    digest = hashlib.sha256()
    count = 0
    last = None
    while True:
        page = statement.where(tuple_(*keys) > last) if last is not None else statement
        rows = (await db.execute(page)).mappings().all()
        for row in rows:
            digest.update(
                json.dumps(
                    dict(row), sort_keys=True, ensure_ascii=False, default=str, allow_nan=False
                ).encode("utf-8")
            )
            digest.update(b"\n")
            count += 1
        if len(rows) < 200:
            break
        last = tuple(rows[-1][column.name] for column in keys)
    return {"count": count, "sha256": digest.hexdigest()}


async def protected_snapshot(db, old_version_ids):
    from app.core.database import Base

    tables = Base.metadata.tables
    old_skills = select(Skill.id).where(Skill.taxonomy_version_id.in_(old_version_ids))
    protected = {}
    for name in (
        "questions",
        "question_options",
        "stimuli",
        "stimulus_versions",
        "question_skill_tags",
        "question_versions",
        "question_groups",
        "question_group_versions",
        "question_group_questions",
        "question_group_stimuli",
        "question_bank_revisions",
        "student_skills",
        "skill_assessments",
        "skill_evidences",
        "attempts",
        "attempt_answers",
        "attempt_scores",
        "readiness_profiles",
        "readiness_snapshots",
    ):
        if name in tables:
            protected[name] = await _digest(db, tables[name])
    for table, predicate in (
        (TaxonomyVersion.__table__, TaxonomyVersion.id.in_(old_version_ids)),
        (Skill.__table__, Skill.taxonomy_version_id.in_(old_version_ids)),
        (TaskType.__table__, None),
        (SkillModality.__table__, SkillModality.skill_id.in_(old_skills)),
        (TaskTypeSkill.__table__, TaskTypeSkill.skill_id.in_(old_skills)),
        (SkillLevelDescriptor.__table__, SkillLevelDescriptor.skill_id.in_(old_skills)),
        (
            SkillRelation.__table__,
            SkillRelation.from_skill_id.in_(old_skills) | SkillRelation.to_skill_id.in_(old_skills),
        ),
    ):
        protected[table.name] = await _digest(db, table, predicate)
    return protected


async def existing_draft_matches(db, release, catalog):
    skills = list(
        (await db.scalars(select(Skill).where(Skill.taxonomy_version_id == release.id))).all()
    )
    by_id = {s.id: s.code for s in skills}
    ids = list(by_id)
    modalities = {code: set() for code in by_id.values()}
    for sid, modality in (
        await db.execute(
            select(SkillModality.skill_id, SkillModality.modality).where(
                SkillModality.skill_id.in_(ids)
            )
        )
    ).all():
        modalities[by_id[sid]].add(modality)
    actual = {
        s.code: (
            s.name,
            getattr(s.dimension, "value", str(s.dimension)),
            s.domain,
            s.description,
            by_id.get(s.parent_id),
            s.is_assessable,
            s.order_index,
            s.is_active,
            frozenset(modalities[s.code]),
        )
        for s in skills
    }
    expected = {
        s["code"]: (
            s["name"],
            s["dimension"],
            s["domain"],
            s.get("description"),
            s.get("parent_code"),
            s.get("assessable", True),
            s.get("order_index", 0),
            True,
            frozenset(s.get("applicable_modalities", [])),
        )
        for s in catalog["skills"]
    }
    return (
        actual == expected
        and release.version == catalog["taxonomy_version"]["version"]
        and release.name == catalog["taxonomy_version"]["name"]
        and release.description == catalog["taxonomy_version"]["description"]
    )


async def stage_diagnostic_catalog(db, *, apply=False):
    catalog = build_diagnostic_catalog()
    versions = list((await db.scalars(select(TaxonomyVersion).order_by(TaxonomyVersion.id))).all())
    active = [v for v in versions if v.status == TaxonomyLifecycleStatus.ACTIVE]
    if len(active) != 1:
        raise AppException(
            "Stage against exactly one existing active taxonomy release",
            "TAXONOMY_STAGE_STATE",
            409,
        )
    target = next(
        (
            v
            for v in versions
            if v.id == uuid.UUID(VERSION_ID) or v.version == catalog["taxonomy_version"]["version"]
        ),
        None,
    )
    if target and (str(target.id) != VERSION_ID or target.status != TaxonomyLifecycleStatus.DRAFT):
        raise AppException(
            "Staging never renames, replaces or downgrades an existing release",
            "TAXONOMY_STAGE_STATE",
            409,
        )
    if target and not await existing_draft_matches(db, target, catalog):
        raise AppException(
            "The existing draft has editorial changes; preserve them and review it manually",
            "TAXONOMY_DRAFT_EDITED",
            409,
        )
    codes = set((await db.scalars(select(TaskType.code))).all())
    if any(t["code"] not in codes for t in catalog["task_types"]):
        raise AppException(
            "Stage existing canonical task types before this diagnostic catalog",
            "TASKS_NOT_AVAILABLE",
            409,
        )
    old_version_ids = [v.id for v in versions]
    active_ids = [v.id for v in active]
    before = await protected_snapshot(db, old_version_ids)
    report = {
        "mode": "apply" if apply else "dry-run",
        "target_version": catalog["taxonomy_version"]["version"],
        "target_version_id": VERSION_ID,
        "target_status": "draft",
        "active_version": active[0].version,
        "action": "reuse" if target else "create",
        "skills": len(catalog["skills"]),
        "assessable_skills": sum(s["assessable"] for s in catalog["skills"]),
        "before": before,
        "committed": False,
    }
    if apply and not target:
        # The normal seeder owns the transaction and preserves active task metadata for drafts.
        with tempfile.TemporaryDirectory(prefix="tef-diagnostic-stage-") as directory:
            path = Path(directory) / "catalog.yaml"
            path.write_text(
                yaml.safe_dump(catalog, allow_unicode=True, sort_keys=False), encoding="utf-8"
            )
            await TaxonomySeeder.seed(db, path, force_archive_others=False, commit=False)
        await AuditService.log_event(
            db,
            None,
            "create",
            "taxonomy_version",
            uuid.UUID(VERSION_ID),
            {
                "source": "diagnostic_catalog_staging",
                "status": "draft",
                "skills": report["skills"],
                "assessable_skills": report["assessable_skills"],
            },
        )
    after = await protected_snapshot(db, old_version_ids)
    report["after"] = after
    report["protected_records_unchanged"] = before == after
    current = list(
        (
            await db.scalars(
                select(TaxonomyVersion).where(
                    TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE
                )
            )
        ).all()
    )
    report["active_release_unchanged"] = [v.id for v in current] == active_ids
    report["verified"] = (
        report["protected_records_unchanged"] and report["active_release_unchanged"]
    )
    if apply:
        draft = await db.get(TaxonomyVersion, uuid.UUID(VERSION_ID))
        report["draft_verified"] = bool(
            draft
            and draft.status == TaxonomyLifecycleStatus.DRAFT
            and await existing_draft_matches(db, draft, catalog)
        )
        report["verified"] = report["verified"] and report["draft_verified"]
    if apply and not target:
        if report["verified"]:
            await db.commit()
            report["committed"] = True
        else:
            await db.rollback()
    return report
