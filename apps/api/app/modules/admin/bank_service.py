"""Transactional authoring for rich stimuli and frozen, reusable question groups.

These operations stage metadata only. They do not import files, publish groups or
change the assessment engine's attempt/scoring behavior.
"""

from __future__ import annotations

import copy
import hashlib
import json
import uuid
from typing import Any

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import Text, cast, delete, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.listening_schemas import LISTENING_REMOVED_AT
from app.modules.admin.models import QuestionVersion
from app.modules.assessments.bank_models import (
    QuestionGroup,
    QuestionGroupQuestion,
    QuestionGroupStimulus,
    QuestionGroupVersion,
    StimulusVersion,
)
from app.modules.assessments.bank_schemas import (
    AssetReference,
    PublicGroupOption,
    PublicGroupPreview,
    PublicGroupQuestion,
    PublicGroupStimulus,
    QuestionGroupWrite,
    StimulusBankFields,
    StimulusPatch,
    StimulusSelector,
    StudentPresentation,
)
from app.modules.assessments.models import Question, Stimulus, TaskType
from app.modules.assessments.question_serializer import QuestionSerializer

STIMULUS_FIELDS = (
    "title",
    "modality",
    "content_text",
    "text_format",
    "word_count",
    "register",
    "media_url",
    "source_citation",
    "content_hash",
    "external_id",
    "source_revision",
    "content_type",
    "content_blocks",
    "student_presentation",
    "source_metadata",
    "provenance_payload",
)


def stimulus_snapshot(stimulus: Stimulus) -> dict[str, Any]:
    return copy.deepcopy(
        {
            "id": str(stimulus.id),
            "version": stimulus.version,
            **{field: getattr(stimulus, field) for field in STIMULUS_FIELDS},
        }
    )


def student_stimulus(stimulus: Stimulus | dict[str, Any]) -> dict[str, Any]:
    data = stimulus_snapshot(stimulus) if isinstance(stimulus, Stimulus) else stimulus
    presentation = data.get("student_presentation")
    public = (
        StudentPresentation.model_validate(presentation).model_dump(mode="json")
        if presentation
        else None
    )
    listening = data.get("modality") == "listening" and bool(data.get("content_blocks"))
    audio_assets = [
        block["asset"]
        for block in (data.get("content_blocks") or [])
        if block.get("type") == "audio" and block.get("audience") == "CANDIDATE"
    ]
    return {
        "id": data["id"],
        "version": data.get("version", 1),
        "title": "" if public or listening else data.get("title", ""),
        "modality": data.get("modality", "reading"),
        "content_text": public["markdown"]
        if public
        else None
        if listening
        else data.get("content_text"),
        "content": public["markdown"]
        if public
        else None
        if listening
        else data.get("content_text"),
        "text_format": "markdown" if public else data.get("text_format", "plain"),
        "word_count": None if public else data.get("word_count"),
        "media_url": None if public else data.get("media_url"),
        "source_citation": None if public else data.get("source_citation"),
        "student_presentation": public,
        "audio_assets": audio_assets,
    }


def public_response_config(response_type, config):
    """Explicit candidate-only projection; never forward arbitrary authoring metadata."""
    scalar_keys = {
        "single_choice": (),
        "multiple_choice": ("min_selections", "max_selections"),
        "short_text": ("max_characters",),
        "long_text": (
            "min_words",
            "max_words",
            "minimum_arguments",
            "genre",
            "audience",
            "purpose",
            "requirements",
        ),
        "spoken_response": (
            "preparation_seconds",
            "min_recording_seconds",
            "max_recording_seconds",
            "requirements",
        ),
        "interaction": (
            "channel",
            "learner_role",
            "interlocutor_role",
            "objective",
            "requirements",
            "turn_policy",
        ),
    }
    result = {
        k: copy.deepcopy(config[k])
        for k in scalar_keys.get(response_type, ())
        if k in config
        and (
            config[k] is None
            or isinstance(config[k], (str, int, float, bool))
            or (isinstance(config[k], list) and all(isinstance(v, str) for v in config[k]))
        )
    }

    def items(values):
        from app.modules.admin.bank_import_mapping import public_text

        return [
            {"item_id": v["item_id"], "content": public_text(v.get("blocks", []))} for v in values
        ]

    if response_type == "matching":
        result.update(
            left_items=items(config.get("left_items", [])),
            right_items=items(config.get("right_items", [])),
            allow_target_reuse=config.get("allow_target_reuse", False),
        )
    elif response_type == "ordering":
        result["items"] = items(config.get("items", []))
    elif response_type == "gap_fill":
        from app.modules.admin.bank_import_mapping import public_text

        result["gaps"] = [
            {
                "gap_id": g["gap_id"],
                "input_type": g["input_type"],
                "options": [
                    {"id": o["option_id"], "content": public_text(o.get("blocks", []))}
                    for o in g.get("options", [])
                ],
            }
            for g in config.get("gaps", [])
        ]
    return result


class BankContentService:
    @staticmethod
    async def _audit(db, actor_id, action, entity_type, entity_id, payload):
        from app.modules.admin.service import AuditService

        await AuditService.log_event(
            db=db,
            actor_user_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            payload=payload,
        )

    @staticmethod
    def _hash(data: dict[str, Any]) -> str:
        # Preserve the legacy create-or-reuse identity when no bank fields are supplied.
        if not any(
            data.get(field) is not None
            for field in (
                "external_id",
                "source_revision",
                "content_blocks",
                "student_presentation",
                "source_metadata",
                "provenance_payload",
                "content_type",
            )
        ):
            content = f"{data['title']}:{data['modality']}:{data.get('content_text') or ''}:{data.get('media_url') or ''}"
        else:
            content = json.dumps(
                {k: data.get(k) for k in STIMULUS_FIELDS if k != "content_hash"},
                sort_keys=True,
                ensure_ascii=False,
            )
        return hashlib.sha256(content.encode()).hexdigest()

    @staticmethod
    def _prepare(data: dict[str, Any], *, portable: bool = False) -> dict[str, Any]:
        if not portable and data.get("modality") not in ("reading", "listening"):
            raise AppException(
                "Les documents sont réservés à la CE et la CO.", "INVALID_MODALITY", 422
            )
        try:
            fields = StimulusBankFields.model_validate(
                {k: data.get(k) for k in StimulusBankFields.model_fields}
            )
        except ValidationError as exc:
            raise AppException(
                "Invalid structured stimulus or student presentation", "INVALID_STIMULUS", 422
            ) from exc
        data.update(fields.model_dump(mode="json"))
        if fields.student_presentation:
            if fields.content_blocks is None:
                raise AppException(
                    "Rich presentation requires structured source blocks",
                    "SOURCE_BLOCKS_REQUIRED",
                    422,
                )
            data["content_text"] = fields.student_presentation.markdown
            data["text_format"] = "markdown"
        data["word_count"] = len((data.get("content_text") or "").split())
        data["content_hash"] = BankContentService._hash(data)
        return data

    @staticmethod
    async def freeze_stimulus(
        db: AsyncSession, stimulus: Stimulus, actor_id=None
    ) -> StimulusVersion:
        version = stimulus.version or 1
        existing = await db.scalar(
            select(StimulusVersion).where(
                StimulusVersion.stimulus_id == stimulus.id, StimulusVersion.version == version
            )
        )
        if existing:
            return existing
        snapshot = StimulusVersion(
            stimulus_id=stimulus.id,
            version=version,
            snapshot_payload=stimulus_snapshot(stimulus),
            created_by_user_id=actor_id,
        )
        db.add(snapshot)
        await db.flush()
        return snapshot

    @staticmethod
    async def create_stimulus(
        db: AsyncSession, payload, actor_id=None, *, portable: bool = False
    ) -> Stimulus:
        data = BankContentService._prepare(payload.model_dump(mode="json"), portable=portable)
        existing = await db.scalar(
            select(Stimulus).where(Stimulus.content_hash == data["content_hash"])
        )
        if existing:
            return existing
        if data.get("external_id") and await db.scalar(
            select(Stimulus.id).where(Stimulus.external_id == data["external_id"])
        ):
            raise AppException(
                "Portable stimulus ID already exists; revise it explicitly",
                "EXTERNAL_ID_CONFLICT",
                409,
            )
        stimulus = Stimulus(**{key: data.get(key) for key in STIMULUS_FIELDS if key in data})
        db.add(stimulus)
        await db.flush()
        await BankContentService.freeze_stimulus(db, stimulus, actor_id)
        await BankContentService._audit(
            db, actor_id, "create", "stimulus", stimulus.id, {"version": stimulus.version}
        )
        return stimulus

    @staticmethod
    async def revise_stimulus(
        db: AsyncSession,
        stimulus_id: uuid.UUID,
        payload: StimulusPatch,
        actor_id=None,
        *,
        portable: bool = False,
    ) -> Stimulus:
        stimulus = await db.scalar(
            select(Stimulus)
            .where(Stimulus.id == stimulus_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if not stimulus:
            raise AppException("Stimulus not found", "NOT_FOUND", 404)
        if (stimulus.source_metadata or {}).get(LISTENING_REMOVED_AT):
            raise AppException("Stimulus not found", "NOT_FOUND", 404)
        if stimulus.version != payload.expected_version:
            raise AppException(
                "Stimulus was changed by another editor", "CONCURRENT_MODIFICATION_CONFLICT", 409
            )
        changes = payload.model_dump(mode="json", exclude_unset=True, exclude={"expected_version"})
        for required in ("title", "modality", "text_format"):
            if required in changes and changes[required] is None:
                raise AppException(f"{required} cannot be null", "INVALID_STIMULUS", 422)
        before = stimulus_snapshot(stimulus)
        # Plain-text edits from the existing UI cannot leave an obsolete rich view active.
        if (
            "content_text" in changes
            and changes["content_text"] != stimulus.content_text
            and not ({"content_blocks", "student_presentation"} & changes.keys())
        ):
            changes.update(content_blocks=None, student_presentation=None)
        if "content_blocks" in changes and "student_presentation" not in changes:
            changes["student_presentation"] = None
        data = BankContentService._prepare({**before, **changes}, portable=portable)
        if all(before.get(key) == data.get(key) for key in STIMULUS_FIELDS):
            return stimulus
        conflict = await db.scalar(
            select(Stimulus.id).where(
                Stimulus.content_hash == data["content_hash"], Stimulus.id != stimulus.id
            )
        )
        if conflict:
            raise AppException(
                "This content already exists as another stimulus", "STIMULUS_CONTENT_CONFLICT", 409
            )
        if data.get("external_id"):
            conflict = await db.scalar(
                select(Stimulus.id).where(
                    Stimulus.external_id == data["external_id"], Stimulus.id != stimulus.id
                )
            )
            if conflict:
                raise AppException(
                    "Portable stimulus ID already exists", "EXTERNAL_ID_CONFLICT", 409
                )
        await BankContentService.freeze_stimulus(db, stimulus, actor_id)
        for field in STIMULUS_FIELDS:
            setattr(stimulus, field, data.get(field))
        stimulus.version += 1
        await db.flush()
        await BankContentService.freeze_stimulus(db, stimulus, actor_id)
        await BankContentService._audit(
            db, actor_id, "update", "stimulus", stimulus.id, {"version": stimulus.version}
        )
        return stimulus

    @staticmethod
    async def _question_version(db, member, actor_id, *, stimulus_snapshot_override=None):
        question = await db.scalar(
            select(Question)
            .where(Question.id == member.question_id)
            .with_for_update()
            .options(
                selectinload(Question.options),
                selectinload(Question.skill_tags),
                selectinload(Question.stimulus),
                selectinload(Question.provenance),
                selectinload(Question.section_associations),
            )
            .execution_options(populate_existing=True)
        )
        if not question:
            raise AppException("Group question not found", "QUESTION_NOT_FOUND", 422)
        number = member.version or question.version
        snapshot = await db.scalar(
            select(QuestionVersion).where(
                QuestionVersion.question_id == question.id, QuestionVersion.version == number
            )
        )
        if snapshot:
            if snapshot.snapshot_payload is None:
                raise AppException(
                    "Question version lacks a complete snapshot; create a new draft version",
                    "INCOMPLETE_QUESTION_VERSION",
                    409,
                )
            return snapshot
        if number != question.version:
            raise AppException("Question revision not found", "QUESTION_VERSION_NOT_FOUND", 422)
        data = QuestionSerializer.to_frozen_snapshot(question)
        if stimulus_snapshot_override is not None:
            if stimulus_snapshot_override.get("id") != str(question.stimulus_id):
                raise AppException(
                    "Pinned primary stimulus does not match the question",
                    "GROUP_CONTEXT_MISMATCH",
                    422,
                )
            data["stimulus"] = copy.deepcopy(stimulus_snapshot_override)
        snapshot = QuestionVersion(
            question_id=question.id,
            version=number,
            prompt=question.prompt,
            explanation=question.explanation,
            question_type=data["question_type"],
            difficulty=question.difficulty,
            level=question.level,
            points=question.points,
            options_snapshot=data["options"],
            snapshot_payload=data,
            created_by_user_id=actor_id,
        )
        db.add(snapshot)
        await db.flush()
        return snapshot

    @staticmethod
    def _check_question_context(snapshot, stimuli):
        allowed = {str(s["id"]) for s in stimuli}
        primary = snapshot.get("stimulus")
        if primary and str(primary["id"]) not in allowed:
            raise AppException(
                "Group is missing the question's primary stimulus", "GROUP_CONTEXT_MISMATCH", 422
            )
        by_ref = {}
        for entry in stimuli:
            data = entry["snapshot"]
            by_ref[(entry["id"], entry["version"])] = data
            if data.get("external_id") and data.get("source_revision"):
                by_ref[(data["external_id"], data["source_revision"])] = data
        bank = snapshot.get("bank_payload") or {}
        targets = list(bank.get("targets", []))
        targets.extend(
            o["stimulus_target"] for o in bank.get("options", []) if o.get("stimulus_target")
        )
        for gap in bank.get("response_config", {}).get("gaps", []):
            targets.extend(
                o["stimulus_target"] for o in gap.get("options", []) if o.get("stimulus_target")
            )
        for target in TypeAdapter(list[StimulusSelector]).validate_python(targets):
            data = by_ref.get((target.stimulus.id, target.stimulus.revision))
            if data is None:
                raise AppException(
                    "Question target is outside the group's pinned stimuli",
                    "GROUP_CONTEXT_MISMATCH",
                    422,
                )
            block = next(
                (b for b in (data.get("content_blocks") or []) if b["block_id"] == target.block_id),
                None,
            )
            if block is None or block["audience"] != "CANDIDATE":
                raise AppException(
                    "Question target is missing or private", "GROUP_TARGET_INVALID", 422
                )
            valid = True
            if target.kind == "FIELD":
                valid = block["type"] == "field_group" and any(
                    f["field_id"] == target.field_id for f in block["fields"]
                )
            elif target.kind == "GAP":

                def has_gap(value, gap_id=target.gap_id):
                    if isinstance(value, dict):
                        return (
                            value.get("type") == "gap" and value.get("gap_id") == gap_id
                        ) or any(has_gap(v, gap_id) for v in value.values())
                    return isinstance(value, list) and any(has_gap(v, gap_id) for v in value)

                valid = has_gap(block)
            elif target.kind == "TABLE_CELL":
                valid = block["type"] == "table" and any(
                    r["row_id"] == target.row_id
                    and any(c["column_id"] == target.column_id for c in r["cells"])
                    for r in block["rows"]
                )
            elif target.kind == "AUDIO_INTERVAL":
                valid = block["type"] == "audio"
                segment = block.get("segment")
                if valid and segment:
                    valid = (
                        target.start_ms is not None
                        and target.end_ms is not None
                        and target.start_ms >= segment["start_ms"]
                        and target.end_ms <= segment["end_ms"]
                    )
            elif target.kind == "IMAGE_REGION":
                valid = block["type"] == "image"
            if not valid:
                raise AppException(
                    "Question selector does not match its source block", "GROUP_TARGET_INVALID", 422
                )

    @staticmethod
    async def write_group(
        db: AsyncSession,
        payload: QuestionGroupWrite,
        actor_id=None,
        group_id=None,
        *,
        portable: bool = False,
    ) -> QuestionGroupVersion:
        if not portable and payload.modality not in ("reading", "listening"):
            raise AppException("Seules la CE et la CO sont acceptées.", "INVALID_MODALITY", 422)
        if payload.task_type_id:
            task = await db.get(TaskType, payload.task_type_id)
            if not task or not task.is_active or task.modality != payload.modality:
                raise AppException(
                    "Task type is inactive or incompatible with group modality",
                    "GROUP_TASK_INVALID",
                    422,
                )
        if group_id:
            group = await db.scalar(
                select(QuestionGroup)
                .where(QuestionGroup.id == group_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if not group:
                raise AppException("Question group not found", "NOT_FOUND", 404)
            if group.version != getattr(payload, "expected_version", None):
                raise AppException(
                    "Question group was changed by another editor",
                    "CONCURRENT_MODIFICATION_CONFLICT",
                    409,
                )
            group.version += 1
        else:
            group = QuestionGroup(id=uuid.uuid4(), version=1)
        if payload.external_id:
            conflict = await db.scalar(
                select(QuestionGroup.id).where(
                    QuestionGroup.external_id == payload.external_id, QuestionGroup.id != group.id
                )
            )
            if conflict:
                raise AppException("Portable group ID already exists", "EXTERNAL_ID_CONFLICT", 409)
        for field in (
            "title",
            "external_id",
            "source_revision",
            "instruction",
            "modality",
            "task_type_id",
            "assembly_policy",
            "classification",
            "presentation",
            "source_metadata",
        ):
            setattr(group, field, copy.deepcopy(getattr(payload, field)))
        db.add(group)
        # Resolve and lock identities in a stable order; preserve the requested display order.
        stimulus_versions = {}
        for member in sorted(payload.stimuli, key=lambda s: str(s.stimulus_id)):
            stimulus = await db.scalar(
                select(Stimulus).where(Stimulus.id == member.stimulus_id).with_for_update()
            )
            if not stimulus:
                raise AppException(
                    "Group stimulus is missing or has the wrong modality",
                    "GROUP_STIMULUS_INVALID",
                    422,
                )
            number = member.version or stimulus.version
            version = await db.scalar(
                select(StimulusVersion).where(
                    StimulusVersion.stimulus_id == stimulus.id, StimulusVersion.version == number
                )
            )
            if version is None and number == stimulus.version:
                version = await BankContentService.freeze_stimulus(db, stimulus, actor_id)
            if version is None:
                raise AppException("Stimulus revision not found", "STIMULUS_VERSION_NOT_FOUND", 422)
            if version.snapshot_payload.get("modality") != payload.modality:
                raise AppException(
                    "Pinned stimulus revision has the wrong modality", "GROUP_STIMULUS_INVALID", 422
                )
            stimulus_versions[member.stimulus_id] = version
        question_versions = {}
        for question_member in sorted(payload.questions, key=lambda q: str(q.question_id)):
            question_versions[
                question_member.question_id
            ] = await BankContentService._question_version(db, question_member, actor_id)
        await db.flush()
        await db.execute(
            delete(QuestionGroupStimulus).where(QuestionGroupStimulus.group_id == group.id)
        )
        await db.execute(
            delete(QuestionGroupQuestion).where(QuestionGroupQuestion.group_id == group.id)
        )
        data = {
            "id": str(group.id),
            "version": group.version,
            **payload.model_dump(mode="json", exclude={"stimuli", "questions", "expected_version"}),
        }
        data["stimuli"], data["questions"] = [], []
        for position, member in enumerate(payload.stimuli):
            version = stimulus_versions[member.stimulus_id]
            db.add(
                QuestionGroupStimulus(
                    group_id=group.id,
                    stimulus_id=member.stimulus_id,
                    stimulus_version_id=version.id,
                    position=position,
                    display_label=member.display_label,
                )
            )
            data["stimuli"].append(
                {
                    "id": str(member.stimulus_id),
                    "version": version.version,
                    "display_label": member.display_label,
                    "snapshot": copy.deepcopy(version.snapshot_payload),
                }
            )
        for position, question_member in enumerate(payload.questions):
            version = question_versions[question_member.question_id]
            task_id = version.snapshot_payload.get("task_type_id")
            if task_id:
                task = await db.get(TaskType, uuid.UUID(task_id))
                if (
                    not task
                    or task.modality != payload.modality
                    or (payload.task_type_id and task.id != payload.task_type_id)
                ):
                    raise AppException(
                        "Question task is incompatible with its group", "GROUP_TASK_INVALID", 422
                    )
            BankContentService._check_question_context(version.snapshot_payload, data["stimuli"])
            db.add(
                QuestionGroupQuestion(
                    group_id=group.id,
                    question_id=question_member.question_id,
                    question_version_id=version.id,
                    position=position,
                )
            )
            data["questions"].append(
                {
                    "id": str(question_member.question_id),
                    "version": version.version,
                    "snapshot": copy.deepcopy(version.snapshot_payload),
                }
            )
        if len(json.dumps(data, ensure_ascii=False).encode()) > 4_194_304:
            raise AppException("Frozen group bundle exceeds 4 MiB", "GROUP_TOO_LARGE", 422)
        snapshot = QuestionGroupVersion(
            group_id=group.id,
            version=group.version,
            snapshot_payload=data,
            created_by_user_id=actor_id,
        )
        db.add(snapshot)
        await db.flush()
        await BankContentService._audit(
            db,
            actor_id,
            "update" if group_id else "create",
            "question_group",
            group.id,
            {"version": group.version},
        )
        return snapshot

    @staticmethod
    async def get_group_version(
        db: AsyncSession, group_id: uuid.UUID, version: int | None = None
    ) -> QuestionGroupVersion:
        statement = select(QuestionGroupVersion).where(QuestionGroupVersion.group_id == group_id)
        if version is not None:
            statement = statement.where(QuestionGroupVersion.version == version)
        snapshot = await db.scalar(statement.order_by(QuestionGroupVersion.version.desc()).limit(1))
        if not snapshot:
            raise AppException("Question group revision not found", "NOT_FOUND", 404)
        return snapshot

    @staticmethod
    async def list_groups(
        db: AsyncSession,
        page: int,
        page_size: int,
        *,
        search=None,
        modality=None,
        question_id=None,
        stimulus_id=None,
    ):
        filters = [
            QuestionGroup.modality.in_(("reading", "listening")),
            ~exists().where(
                QuestionGroupStimulus.group_id == QuestionGroup.id,
                Stimulus.id == QuestionGroupStimulus.stimulus_id,
                Stimulus.source_metadata[LISTENING_REMOVED_AT].as_string().is_not(None),
            ),
        ]
        if modality:
            filters.append(QuestionGroup.modality == modality)
        if search:
            filters.append(
                or_(
                    QuestionGroup.title.ilike(f"%{search}%"),
                    cast(QuestionGroupVersion.snapshot_payload, Text).ilike(f"%{search}%"),
                )
            )
        if question_id:
            filters.append(
                select(QuestionGroupQuestion.id)
                .where(
                    QuestionGroupQuestion.group_id == QuestionGroup.id,
                    QuestionGroupQuestion.question_id == question_id,
                )
                .exists()
            )
        if stimulus_id:
            filters.append(
                select(QuestionGroupStimulus.id)
                .where(
                    QuestionGroupStimulus.group_id == QuestionGroup.id,
                    QuestionGroupStimulus.stimulus_id == stimulus_id,
                )
                .exists()
            )
        base = (
            select(QuestionGroupVersion)
            .join(
                QuestionGroup,
                (QuestionGroup.id == QuestionGroupVersion.group_id)
                & (QuestionGroup.version == QuestionGroupVersion.version),
            )
            .where(*filters)
        )
        total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
        rows = (
            (
                await db.execute(
                    base.order_by(QuestionGroup.created_at.desc(), QuestionGroup.id)
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        return rows, total

    @staticmethod
    def preview(version: QuestionGroupVersion) -> PublicGroupPreview:
        snapshot = version.snapshot_payload
        stimuli = []
        for member in snapshot["stimuli"]:
            public = student_stimulus(member["snapshot"])
            stimuli.append(
                PublicGroupStimulus(
                    id=member["id"],
                    version=member["version"],
                    reference=AssetReference(
                        id=member["snapshot"]["external_id"],
                        revision=member["snapshot"]["source_revision"],
                    )
                    if member["snapshot"].get("external_id")
                    and member["snapshot"].get("source_revision")
                    else None,
                    display_label=member.get("display_label"),
                    content_text=public["content_text"],
                    text_format=public["text_format"],
                    student_presentation=public["student_presentation"],
                    audio_assets=public["audio_assets"],
                )
            )
        questions = []
        from app.modules.assessments.candidate_media import candidate_option_images

        for member in snapshot["questions"]:
            data = member["snapshot"]
            source = data.get("bank_payload") or {}
            option_ids = ((data.get("scoring_payload") or {}).get("portable_bank_v2") or {}).get(
                "option_ids", {}
            )
            source_options = {o["option_id"]: o for o in source.get("options", [])}
            images = candidate_option_images(
                data.get("options", []), source, data.get("scoring_payload") or {}
            )
            options = [
                PublicGroupOption.model_validate(
                    {
                        "id": str(o["id"]),
                        "content": o["content"],
                        "order_index": o["order_index"],
                        "image": images.get(str(o["id"])),
                        "stimulus_target": source_options.get(option_ids.get(str(o["id"])), {}).get(
                            "stimulus_target"
                        ),
                    }
                )
                for o in data.get("options", [])
            ]
            questions.append(
                PublicGroupQuestion(
                    id=member["id"],
                    version=member["version"],
                    prompt=data["prompt"],
                    instructions=data.get("instructions"),
                    response_type=data.get("response_type", "single_choice"),
                    options=options,
                    response_config=public_response_config(
                        data.get("response_type"), source.get("response_config") or {}
                    ),
                    targets=(data.get("bank_payload") or {}).get("targets", []),
                )
            )
        result = PublicGroupPreview(
            id=version.group_id,
            version=version.version,
            instruction=snapshot.get("instruction"),
            stimuli=stimuli,
            questions=questions,
        )
        QuestionSerializer.assert_no_student_leak(result.model_dump(mode="json"))
        return result
