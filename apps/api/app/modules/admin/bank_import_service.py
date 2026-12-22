"""Atomic CLI import orchestration with immutable identity and compensated asset uploads."""

from __future__ import annotations

import copy
import hashlib
import io
import uuid
from collections import Counter
from typing import Any

from sqlalchemy import delete, select, text, tuple_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import AppException
from app.modules.admin.bank_contract.validator import COLLECTIONS, Issue, key
from app.modules.admin.bank_import_mapping import (
    canonical_envelope,
    group_fields,
    primary_stimulus,
    question_fields,
    snapshot_hash,
    stimulus_fields,
)
from app.modules.admin.bank_package import EXTENSIONS, MODULES, ImportReport, PreparedBank, digest
from app.modules.admin.bank_service import BankContentService, stimulus_snapshot
from app.modules.admin.enums import MediaType, SkillTagRole, TaxonomyLifecycleStatus
from app.modules.admin.models import AuditEvent, MediaAsset, QuestionVersion, TaxonomyVersion
from app.modules.admin.schemas import AdminStimulusCreate
from app.modules.admin.tagging_service import TaggingValidationEngine
from app.modules.assessments.bank_models import (
    QuestionBankAsset,
    QuestionBankRevision,
    QuestionBankSource,
    QuestionGroup,
    QuestionGroupQuestion,
    QuestionGroupStimulus,
    QuestionGroupVersion,
    StimulusVersion,
)
from app.modules.assessments.bank_schemas import (
    GroupQuestionInput,
    GroupStimulusInput,
    QuestionGroupUpdate,
    QuestionGroupWrite,
    StimulusPatch,
)
from app.modules.assessments.models import (
    Question,
    QuestionOption,
    QuestionProvenance,
    QuestionSkillTag,
    Skill,
    Stimulus,
    TaskType,
)
from app.modules.assessments.question_serializer import QuestionSerializer
from app.modules.assessments.tef_sections import infer_tef_section
from app.modules.users.models import User, UserRole

TAXONOMY_ID = uuid.UUID("00000000-0000-4000-a000-000000000001")
WORKING_MODELS: dict[str, Any] = {
    "stimuli": Stimulus,
    "questions": Question,
    "question_groups": QuestionGroup,
}
IMMUTABLE_MODELS: dict[str, type[QuestionBankSource | QuestionBankAsset]] = {
    "sources": QuestionBankSource,
    "assets": QuestionBankAsset,
}


async def _question(db, identity):
    return await db.scalar(
        select(Question)
        .where(Question.id == identity)
        .options(
            selectinload(Question.options),
            selectinload(Question.skill_tags),
            selectinload(Question.stimulus),
            selectinload(Question.provenance),
            selectinload(Question.section_associations),
        )
        .execution_options(populate_existing=True)
    )


async def _group_hash(db, group):
    stimuli = (
        (
            await db.execute(
                select(QuestionGroupStimulus)
                .where(QuestionGroupStimulus.group_id == group.id)
                .order_by(QuestionGroupStimulus.position)
            )
        )
        .scalars()
        .all()
    )
    questions = (
        (
            await db.execute(
                select(QuestionGroupQuestion)
                .where(QuestionGroupQuestion.group_id == group.id)
                .order_by(QuestionGroupQuestion.position)
            )
        )
        .scalars()
        .all()
    )
    return digest(
        {
            **{
                name: getattr(group, name)
                for name in (
                    "title",
                    "instruction",
                    "external_id",
                    "source_revision",
                    "version",
                    "modality",
                    "assembly_policy",
                    "classification",
                    "presentation",
                    "source_metadata",
                )
            },
            "task_type_id": str(group.task_type_id) if group.task_type_id else None,
            "stimuli": [
                (str(s.stimulus_id), str(s.stimulus_version_id), s.position, s.display_label)
                for s in stimuli
            ],
            "questions": [
                (str(q.question_id), str(q.question_version_id), q.position) for q in questions
            ],
        }
    )


async def _runtime_hash(db, collection, entity):
    if collection == "stimuli":
        return digest(stimulus_snapshot(entity))
    if collection == "questions":
        entity = await _question(db, entity.id)
        return snapshot_hash(QuestionSerializer.to_frozen_snapshot(entity))
    return await _group_hash(db, entity)


async def _check_reused_projections(db, prepared, registry, tasks, report):
    models: dict[str, tuple[Any, Any]] = {
        "stimuli": (StimulusVersion, StimulusVersion.stimulus_id),
        "questions": (QuestionVersion, QuestionVersion.question_id),
        "question_groups": (QuestionGroupVersion, QuestionGroupVersion.group_id),
    }
    for collection, (model, identity_column) in models.items():
        existing = [
            registry[(collection, *key(r))]
            for r in prepared.bank[collection]
            if (collection, *key(r)) in registry
        ]
        if not existing:
            continue
        snapshots = {
            (getattr(row, identity_column.key), row.version): row.snapshot_payload
            for row in (
                await db.scalars(
                    select(model).where(
                        tuple_(identity_column, model.version).in_(
                            [(r.target_id, r.target_version) for r in existing]
                        )
                    )
                )
            ).all()
        }
        for row in existing:
            snapshot = snapshots.get((row.target_id, row.target_version))
            if snapshot is None:
                report.add(
                    Issue(
                        "IMPORT_TARGET_MISSING",
                        f"/{collection}",
                        "Registered immutable version is missing",
                    )
                )
                continue
            ref = (row.external_id, row.source_revision)
            if collection == "stimuli":
                matches = snapshot["modality"] == prepared.stimulus_modalities[ref]
            else:
                codes = (
                    prepared.question_tasks if collection == "questions" else prepared.group_tasks
                )
                task = tasks.get(codes[ref])
                matches = snapshot.get("task_type_id") == (str(task.id) if task else None)
            if not matches:
                report.add(
                    Issue(
                        "PROJECTION_MAPPING_CONFLICT",
                        f"/{collection}",
                        f"Requested mapping differs from the registered revision of {row.external_id}; create a new source revision",
                    )
                )


async def _plan(db, prepared: PreparedBank, report: ImportReport, *, lock=False):
    registry = {}
    latest = {}
    deferred_assets = prepared.deferred_assets
    for collection in COLLECTIONS:
        ids = sorted({r["id"] for r in prepared.bank[collection]})
        if not ids:
            continue
        rows = (
            await db.scalars(
                select(QuestionBankRevision)
                .where(
                    QuestionBankRevision.entity_kind == collection,
                    QuestionBankRevision.external_id.in_(ids),
                )
                .order_by(QuestionBankRevision.source_revision)
            )
        ).all()
        for row in rows:
            registry[collection, row.external_id, row.source_revision] = row
            latest[collection, row.external_id] = row
        immutable_model = IMMUTABLE_MODELS.get(collection)
        unregistered = set()
        if immutable_model is not None:
            unregistered = set(
                (
                    await db.execute(
                        select(
                            immutable_model.external_id,
                            immutable_model.source_revision,
                        ).where(immutable_model.external_id.in_(ids))
                    )
                ).all()
            )
        model = WORKING_MODELS.get(collection)
        working = {}
        if model is not None:
            query = select(model).where(model.external_id.in_(ids)).order_by(model.id)
            if lock:
                query = query.with_for_update()
            working = {r.external_id: r for r in (await db.scalars(query)).all()}
        actions: Counter[str] = Counter()
        checked = set()
        for record in sorted(prepared.bank[collection], key=key):
            identity = (collection, record["id"], record["revision"])
            old = registry.get(identity)
            previous = latest.get((collection, record["id"]))
            if old:
                if old.content_hash != digest(canonical_envelope(prepared, record)):
                    report.add(
                        Issue(
                            "REVISION_CONFLICT",
                            f"/{collection}",
                            f"Different content already registered for {record['id']} revision {record['revision']}",
                        )
                    )
                else:
                    actions["reuse"] += 1
                continue
            if collection == "assets" and key(record) in deferred_assets:
                actions["defer"] += 1
                continue
            if key(record) in unregistered:
                report.add(
                    Issue(
                        "UNREGISTERED_REVISION",
                        f"/{collection}",
                        f"An unregistered local revision already uses {record['id']}",
                    )
                )
                continue
            if previous and record["revision"] <= previous.source_revision:
                report.add(
                    Issue(
                        "REVISION_OUT_OF_ORDER",
                        f"/{collection}",
                        f"Unknown older revision for {record['id']}",
                    )
                )
                continue
            entity = working.get(record["id"])
            if model and record["id"] not in checked:
                checked.add(record["id"])
                if previous and (not entity or entity.id != previous.target_id):
                    report.add(
                        Issue(
                            "IMPORT_TARGET_MISSING",
                            f"/{collection}",
                            f"Registered working identity is missing for {record['id']}",
                        )
                    )
                elif entity and not previous:
                    report.add(
                        Issue(
                            "EXTERNAL_ID_CONFLICT",
                            f"/{collection}",
                            f"Unregistered local identity already uses {record['id']}",
                        )
                    )
                elif entity and previous:
                    unsafe = entity.version != previous.target_version
                    if collection == "questions":
                        unsafe |= entity.status != "draft" or entity.is_live_delivered
                    if (
                        unsafe
                        or await _runtime_hash(db, collection, entity) != previous.runtime_hash
                    ):
                        report.add(
                            Issue(
                                "LOCAL_EDIT_CONFLICT",
                                f"/{collection}",
                                f"Import would overwrite local changes to {record['id']}",
                            )
                        )
            actions["revise" if previous else "create"] += 1
        report.actions[collection] = dict(actions)
    skills = {
        s.code: s
        for s in (
            await db.scalars(
                select(Skill).where(
                    Skill.taxonomy_version_id == TAXONOMY_ID,
                    Skill.code.in_(
                        {
                            tag["code"]
                            for q in prepared.bank["questions"]
                            for tag in q["metadata"]["skill_tags"]
                        }
                    ),
                )
            )
        ).all()
    }
    tasks = {
        t.code: t
        for t in (
            await db.scalars(
                select(TaskType).where(
                    TaskType.code.in_({t for t in prepared.group_tasks.values() if t}),
                )
            )
        ).all()
    }
    taxonomy = await db.get(TaxonomyVersion, TAXONOMY_ID)
    if prepared.bank["questions"] and (
        not taxonomy
        or (
            taxonomy.status
            not in (TaxonomyLifecycleStatus.ACTIVE, TaxonomyLifecycleStatus.ARCHIVED)
            and not (
                prepared.pending_audio_assets
                and taxonomy.status == TaxonomyLifecycleStatus.DEPRECATED
            )
        )
    ):
        report.add(
            Issue(
                "TAXONOMY_UNAVAILABLE",
                "/questions",
                "Canonical taxonomy v1 must exist as an active or archived source catalog",
            )
        )
    if (
        prepared.bank["questions"]
        and taxonomy
        and taxonomy.status
        in (TaxonomyLifecycleStatus.ARCHIVED, TaxonomyLifecycleStatus.DEPRECATED)
    ):
        report.add(
            Issue(
                "ARCHIVED_SOURCE_TAXONOMY",
                "/questions",
                "Legacy source tags are staged on drafts; review and retag against the active release before publication",
                "WARNING",
                "READINESS",
            )
        )
    for q in prepared.bank["questions"]:
        for tag in q["metadata"]["skill_tags"]:
            skill = skills.get(tag["code"])
            if not skill or not skill.is_active or not skill.is_assessable:
                report.add(
                    Issue(
                        "SKILL_UNAVAILABLE",
                        "/questions",
                        f"Active canonical skill {tag['code']} was not found",
                    )
                )
    for code in {t for t in prepared.group_tasks.values() if t}:
        if code not in tasks or not tasks[code].is_active:
            report.add(
                Issue(
                    "TASK_UNAVAILABLE",
                    "/question_groups",
                    f"Active canonical task {code} was not found",
                )
            )
    for group in prepared.bank["question_groups"]:
        task = tasks.get(prepared.group_tasks[key(group)])
        if task and task.modality != MODULES[group["classification"]["module_code"]]:
            report.add(
                Issue(
                    "TASK_MODALITY",
                    "/question_groups",
                    "Database task modality differs from the portable module",
                )
            )
    if not report.errors:
        await _check_reused_projections(db, prepared, registry, tasks, report)
    if not report.errors:
        for q in prepared.bank["questions"]:
            weights = q["metadata"]["additional_metadata"].get("skill_weights", {})
            task = tasks.get(prepared.question_tasks[key(q)])
            _, problems = await TaggingValidationEngine.audit_skill_tags(
                db,
                [
                    {
                        "skill_id": skills[tag["code"]].id,
                        "weight": weights.get(tag["code"], 1.0),
                        "role": tag["role"].lower(),
                    }
                    for tag in q["metadata"]["skill_tags"]
                ],
                task_type_id=task.id if task else None,
            )
            for problem in problems:
                report.add(
                    Issue(
                        "DATABASE_TAGGING_CONFLICT", "/questions", f"{q['id']}: {problem['code']}"
                    )
                )
    report.database_checked = True
    report.valid = report.errors == 0
    return registry, skills, tasks


async def database_dry_run(session_factory, prepared: PreparedBank) -> ImportReport:
    report = prepared.report.model_copy(deep=True)
    report.mode = "database-dry-run"
    if not report.valid:
        return report
    try:
        async with session_factory() as db, db.begin():
            if db.bind.dialect.name == "postgresql":
                await db.execute(text("SET TRANSACTION READ ONLY"))
            await _plan(db, prepared, report)
            await db.rollback()
    except SQLAlchemyError:
        report.add(
            Issue(
                "DATABASE_UNAVAILABLE",
                "/",
                "Database check failed; verify connection and migrations through 0049",
            )
        )
    return report


async def commit_import(
    session_factory, prepared: PreparedBank, storage, actor_id: uuid.UUID
) -> ImportReport:
    report = prepared.report.model_copy(deep=True)
    report.mode = "commit"
    if not report.valid:
        return report
    if digest(prepared.bank) != report.fingerprint:
        report.add(Issue("PACKAGE_CHANGED", "/", "Prepared package changed after validation"))
        return report
    uploaded: list[str] = []
    audit_id = None
    commit_started = False
    try:
        async with session_factory() as db, db.begin():
            if db.bind.dialect.name == "postgresql":
                await db.execute(text("SELECT pg_advisory_xact_lock(735164098224)"))
            actor = await db.get(User, actor_id)
            if not actor or actor.role != UserRole.ADMIN or not actor.is_active:
                raise AppException("Import requires an active administrator", "FORBIDDEN", 403)
            registry, skills, tasks = await _plan(db, prepared, report, lock=True)
            if report.errors:
                return report
            await _write(db, prepared, registry, skills, tasks, storage, uploaded, actor_id)
            from app.modules.admin.service import AuditService

            audit = await AuditService.log_event(
                db,
                actor_user_id=actor_id,
                action="import",
                entity_type="question_bank",
                entity_id=None,
                payload={
                    "fingerprint": report.fingerprint,
                    "export": {
                        k: prepared.bank[k]
                        for k in (
                            "export_id",
                            "exported_at",
                            "export_purpose",
                            "schema_version",
                            "catalog_version",
                        )
                    },
                    "counts": report.counts,
                    "actions": report.actions,
                },
            )
            audit_id = audit.id
            commit_started = True
        report.committed = True
        report.transaction_outcome = "committed"
    except Exception as exc:  # noqa: BLE001 -- compensate storage for any failed transaction/commit
        if commit_started:
            try:
                async with session_factory() as check_db:
                    if await check_db.get(AuditEvent, audit_id):
                        report.committed = True
                        report.transaction_outcome = "committed"
                        report.add(
                            Issue(
                                "COMMIT_ACKNOWLEDGEMENT_LOST",
                                "/",
                                "Commit was verified through its durable audit event",
                                "WARNING",
                            )
                        )
                        return report
            except SQLAlchemyError:
                report.transaction_outcome = "unknown"
                report.cleanup_failed_keys.extend(uploaded)
                report.add(
                    Issue(
                        "COMMIT_OUTCOME_UNKNOWN",
                        "/",
                        "Could not verify commit outcome; uploaded objects were retained for reconciliation",
                    )
                )
                return report
        report.transaction_outcome = "rolled-back"
        code = exc.code if isinstance(exc, AppException) else "IMPORT_FAILED"
        report.add(
            Issue(code, "/", "Import transaction rolled back; no database changes were committed")
        )
        for object_key in uploaded:
            try:
                async with session_factory() as check_db:
                    if await check_db.scalar(
                        select(MediaAsset.id).where(MediaAsset.storage_object_key == object_key)
                    ):
                        report.cleanup_failed_keys.append(object_key)
                        continue
                if not storage.delete_file(object_key):
                    report.cleanup_failed_keys.append(object_key)
            except Exception:  # noqa: BLE001 -- report cleanup failures without losing rollback evidence
                report.cleanup_failed_keys.append(object_key)
    return report


async def _write(db, prepared, registry, skills, tasks, storage, uploaded, actor_id):
    deferred_assets = prepared.deferred_assets
    for collection in ("sources", "assets", "rubrics", "stimuli", "questions", "question_groups"):
        for record in sorted(prepared.bank[collection], key=key):
            if collection == "assets" and key(record) in deferred_assets:
                # Keep the draft references until real media is provided.
                continue
            identity = (collection, *key(record))
            if identity in registry:
                if collection == "assets":
                    mapping = await db.get(QuestionBankAsset, registry[identity].target_id)
                    media = await db.get(MediaAsset, mapping.media_asset_id) if mapping else None
                    if not media or media.is_public or media.checksum != record["sha256"]:
                        raise AppException(
                            "Registered asset is missing or inconsistent",
                            "ASSET_STORAGE_CONFLICT",
                            409,
                        )
                    try:
                        stored_bytes = storage.download_file(media.storage_object_key)
                    except Exception as exc:
                        raise AppException(
                            "Registered asset is unavailable in private storage",
                            "ASSET_UNAVAILABLE",
                            409,
                        ) from exc
                    if hashlib.sha256(stored_bytes).hexdigest() != record["sha256"]:
                        raise AppException(
                            "Registered asset bytes differ from their revision",
                            "ASSET_STORAGE_CONFLICT",
                            409,
                        )
                continue
            wrapper = canonical_envelope(prepared, record)
            target_id, target_version, runtime_hash = uuid.uuid4(), None, None
            if collection == "sources":
                source_row = QuestionBankSource(
                    external_id=record["id"],
                    source_revision=record["revision"],
                    title=record["title"],
                    snapshot_payload=copy.deepcopy(record),
                    created_by_user_id=actor_id,
                )
                db.add(source_row)
                await db.flush()
                target_id = source_row.id
            elif collection == "assets":
                content = prepared.assets[key(record)]
                if hashlib.sha256(content).hexdigest() != record["sha256"]:
                    raise AppException("Asset changed after validation", "PACKAGE_CHANGED", 422)
                object_key = storage.upload_file(
                    io.BytesIO(content),
                    record["media_type"],
                    folder="question-bank",
                    file_extension=EXTENSIONS[record["media_type"]],
                )
                uploaded.append(object_key)
                asset = MediaAsset(
                    title=record["id"],
                    filename=f"{uuid.uuid4().hex}.{EXTENSIONS[record['media_type']]}",
                    content_type=record["media_type"],
                    file_size=len(content),
                    checksum=record["sha256"],
                    storage_object_key=object_key,
                    bucket=settings.STORAGE_BUCKET_NAME,
                    media_type=MediaType.AUDIO if record["kind"] == "AUDIO" else MediaType.IMAGE,
                    duration_seconds=record["duration_ms"] / 1000
                    if record["duration_ms"]
                    else None,
                    is_public=False,
                    uploaded_by_user_id=actor_id,
                )
                db.add(asset)
                await db.flush()
                asset_binding = QuestionBankAsset(
                    external_id=record["id"],
                    source_revision=record["revision"],
                    media_asset_id=asset.id,
                )
                db.add(asset_binding)
                await db.flush()
                target_id = asset_binding.id
            elif collection == "stimuli":
                entity = await db.scalar(
                    select(Stimulus).where(Stimulus.external_id == record["id"])
                )
                fields = stimulus_fields(prepared, record)
                if entity:
                    entity = await BankContentService.revise_stimulus(
                        db,
                        entity.id,
                        StimulusPatch(
                            expected_version=entity.version,
                            **{k: v for k, v in fields.items() if k != "media_url"},
                        ),
                        actor_id,
                        portable=True,
                    )
                else:
                    entity = await BankContentService.create_stimulus(
                        db, AdminStimulusCreate(**fields), actor_id, portable=True
                    )
                target_id, target_version = entity.id, entity.version
                runtime_hash = await _runtime_hash(db, collection, entity)
            elif collection == "questions":
                entity = await db.scalar(
                    select(Question).where(Question.external_id == record["id"])
                )
                if entity:
                    entity.version += 1
                    await db.execute(
                        delete(QuestionOption).where(QuestionOption.question_id == entity.id)
                    )
                    await db.execute(
                        delete(QuestionSkillTag).where(QuestionSkillTag.question_id == entity.id)
                    )
                    await db.execute(
                        delete(QuestionProvenance).where(
                            QuestionProvenance.question_id == entity.id
                        )
                    )
                else:
                    entity = Question(id=target_id, version=1)
                    db.add(entity)
                fields, options = question_fields(record, entity.id)
                for name, value in fields.items():
                    setattr(entity, name, value)
                context = primary_stimulus(prepared, record)
                entity.stimulus_id = registry[("stimuli", *context)].target_id if context else None
                task = tasks.get(prepared.question_tasks[key(record)])
                entity.task_type_id = task.id if task else None
                entity.tef_section = infer_tef_section(task.code if task else None, record)
                entity.created_by_user_id = entity.created_by_user_id or actor_id
                entity.updated_by_user_id = actor_id
                await db.flush()
                for option in options:
                    db.add(QuestionOption(**option))
                weights = record["metadata"]["additional_metadata"].get("skill_weights", {})
                for tag in record["metadata"]["skill_tags"]:
                    db.add(
                        QuestionSkillTag(
                            question_id=entity.id,
                            skill_id=skills[tag["code"]].id,
                            role=SkillTagRole(tag["role"].lower()),
                            weight=weights.get(tag["code"], 1.0),
                        )
                    )
                generator = record["provenance"]["generator"] or {}
                db.add(
                    QuestionProvenance(
                        question_id=entity.id,
                        author_type="imported",
                        source_type="portable_bank_v2",
                        source_reference=record["id"],
                        generator_model=generator.get("model"),
                        generator_prompt_version=generator.get("prompt_version"),
                        generator_parameters=generator.get("parameters"),
                        taxonomy_version_id=TAXONOMY_ID,
                        created_by_user_id=actor_id,
                    )
                )
                await db.flush()
                pinned_stimulus = None
                if context:
                    pinned = registry[("stimuli", *context)]
                    pinned_stimulus = await db.scalar(
                        select(StimulusVersion).where(
                            StimulusVersion.stimulus_id == pinned.target_id,
                            StimulusVersion.version == pinned.target_version,
                        )
                    )
                version = await BankContentService._question_version(
                    db,
                    GroupQuestionInput(question_id=entity.id),
                    actor_id,
                    stimulus_snapshot_override=pinned_stimulus.snapshot_payload
                    if pinned_stimulus
                    else None,
                )
                target_id, target_version = entity.id, entity.version
                runtime_hash = snapshot_hash(version.snapshot_payload)
            elif collection == "question_groups":
                fields = group_fields(prepared, record)
                task = tasks.get(prepared.group_tasks[key(record)])
                fields["task_type_id"] = task.id if task else None
                fields["stimuli"] = [
                    GroupStimulusInput(
                        stimulus_id=registry[("stimuli", *key(entry["stimulus"]))].target_id,
                        version=registry[("stimuli", *key(entry["stimulus"]))].target_version,
                        display_label=entry["display_label"],
                    )
                    for entry in record["stimuli"]
                ]
                fields["questions"] = [
                    GroupQuestionInput(
                        question_id=registry[("questions", *key(ref))].target_id,
                        version=registry[("questions", *key(ref))].target_version,
                    )
                    for ref in record["questions"]
                ]
                entity = await db.scalar(
                    select(QuestionGroup).where(QuestionGroup.external_id == record["id"])
                )
                payload = (
                    QuestionGroupUpdate(expected_version=entity.version, **fields)
                    if entity
                    else QuestionGroupWrite(**fields)
                )
                frozen = await BankContentService.write_group(
                    db, payload, actor_id, group_id=entity.id if entity else None, portable=True
                )
                entity = await db.get(QuestionGroup, frozen.group_id)
                target_id, target_version = entity.id, entity.version
                runtime_hash = await _group_hash(db, entity)
            entry = QuestionBankRevision(
                entity_kind=collection,
                external_id=record["id"],
                source_revision=record["revision"],
                content_hash=digest(wrapper),
                canonical_payload=wrapper,
                target_id=target_id,
                target_version=target_version,
                runtime_hash=runtime_hash,
                created_by_user_id=actor_id,
            )
            # Rubrics are authoring snapshots in the registry, not a new evaluation engine.
            if collection == "rubrics":
                entry.target_id = entry.id = target_id
            db.add(entry)
            await db.flush()
            registry[identity] = entry
