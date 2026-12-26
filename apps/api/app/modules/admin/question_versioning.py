"""Determine which question revisions have become durable references."""

import uuid

from sqlalchemy import Select, false, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admin.enums import ContentStatus
from app.modules.admin.models import AssessmentVersion, QuestionVersion
from app.modules.assessments.bank_models import QuestionBankRevision, QuestionGroupQuestion
from app.modules.assessments.models import (
    Assessment,
    AssessmentSection,
    AssessmentSectionQuestion,
    AttemptAnswer,
    AttemptDeliveredItem,
    Question,
)
from app.modules.assessments.published_metadata import (
    MODALITIES,
    SNAPSHOT_SCHEMA,
    metadata_error,
    validate_published_question_metadata,
)
from app.modules.assessments.question_serializer import QuestionSerializer

EDITABLE_DRAFT_STATUSES = (ContentStatus.DRAFT.value, ContentStatus.REJECTED.value)


async def current_snapshot(db: AsyncSession, question: Question) -> QuestionVersion | None:
    return await db.scalar(
        select(QuestionVersion).where(
            QuestionVersion.question_id == question.id,
            QuestionVersion.version == question.version,
        )
    )


def unversioned_assignments(question_id: uuid.UUID) -> Select[tuple[uuid.UUID]]:
    historical_assessment = select(AssessmentVersion.id).where(
        AssessmentVersion.assessment_id == Assessment.id
    )
    return (
        select(AssessmentSectionQuestion.id)
        .join(AssessmentSection)
        .join(Assessment)
        .where(
            AssessmentSectionQuestion.question_id == question_id,
            AssessmentSectionQuestion.question_version_id.is_(None),
            or_(Assessment.is_published.is_(True), historical_assessment.exists()),
        )
    )


async def revision_is_pinned(
    db: AsyncSession, question: Question, version: QuestionVersion | None
) -> bool:
    if (
        version
        and (version.snapshot_payload or {}).get("snapshot_schema_version") == SNAPSHOT_SCHEMA
    ):
        return True
    version_id = version.id if version else None
    assignment = select(AssessmentSectionQuestion.id).where(
        AssessmentSectionQuestion.question_id == question.id,
        AssessmentSectionQuestion.question_version_id == version_id if version_id else false(),
    )
    legacy_delivery = question.status == ContentStatus.PUBLISHED.value or question.version == 1
    answer = select(AttemptAnswer.id).where(
        AttemptAnswer.question_id == question.id,
        or_(
            AttemptAnswer.question_version_id == version_id if version_id else false(),
            AttemptAnswer.question_version_id.is_(None) if legacy_delivery else false(),
        ),
    )
    delivered_version = AttemptDeliveredItem.selection_meta["question_version_id"].as_string()
    delivery = select(AttemptDeliveredItem.id).where(
        AttemptDeliveredItem.question_id == question.id,
        or_(
            delivered_version == str(version_id) if version_id else false(),
            delivered_version.is_(None) if legacy_delivery else false(),
        ),
    )
    group = select(QuestionGroupQuestion.id).where(
        QuestionGroupQuestion.question_id == question.id,
        QuestionGroupQuestion.question_version_id == version_id,
    )
    source = select(QuestionBankRevision.id).where(
        QuestionBankRevision.entity_kind == "questions",
        QuestionBankRevision.target_id == question.id,
        QuestionBankRevision.target_version == question.version,
    )
    return bool(
        await db.scalar(
            select(
                or_(
                    assignment.exists(),
                    unversioned_assignments(question.id).exists(),
                    answer.exists(),
                    delivery.exists(),
                    group.exists(),
                    source.exists(),
                )
            )
        )
    )


async def can_edit_question(db: AsyncSession, question: Question) -> bool:
    if question.status in EDITABLE_DRAFT_STATUSES:
        return not question.is_live_delivered
    return question.status == ContentStatus.PUBLISHED.value and not await revision_is_pinned(
        db, question, await current_snapshot(db, question)
    )


def write_snapshot(
    db: AsyncSession,
    question: Question,
    version: QuestionVersion | None,
    actor_id: uuid.UUID | None,
    changelog: str | None = None,
    *,
    data: dict | None = None,
) -> QuestionVersion:
    """Write a working snapshot after the caller locks the question and checks for pins."""
    if version is None:
        version = QuestionVersion(
            question_id=question.id, version=question.version, created_by_user_id=actor_id
        )
        db.add(version)
    data = data or QuestionSerializer.to_frozen_snapshot(question, changelog=changelog)
    version.prompt = question.prompt
    version.explanation = question.explanation
    version.question_type = data["question_type"]
    version.difficulty = question.difficulty
    version.level = question.level
    version.points = question.points
    version.options_snapshot = data["options"]
    version.snapshot_payload = data
    version.changelog = changelog
    return version


async def publication_snapshot(
    db: AsyncSession,
    question: Question,
    actor_id: uuid.UUID | None,
    changelog: str | None = None,
    *,
    inline: bool = False,
) -> dict:
    """Resolve immutable identities before changing publication status.

    Pre-section bank records and untagged, untargeted flexible test items stay
    on the legacy serializer. Neither is a versioned evidence input.
    """
    from copy import deepcopy

    from app.modules.admin.bank_service import BankContentService
    from app.modules.admin.diagnostic_tagging import is_diagnostic
    from app.modules.admin.enums import TaxonomyLifecycleStatus
    from app.modules.admin.models import SkillModality, TaxonomyVersion
    from app.modules.admin.tagging_service import TaggingValidationEngine
    from app.modules.assessments.models import Skill, Stimulus, TaskType

    data = deepcopy(QuestionSerializer.to_frozen_snapshot(question, changelog=changelog))
    if not question.tef_section or (
        inline and not question.skill_tags and not question.target_cefr
    ):
        return data

    # Validate author input before resolution and any dependency writes.
    data.pop("snapshot_schema_version", None)
    data["response_type"] = question.response_type
    validate_published_question_metadata(data)
    section = question.tef_section[:2]
    modality = MODALITIES[section]
    task = (
        await db.get(TaskType, question.task_type_id, populate_existing=True)
        if question.task_type_id
        else None
    )
    if question.task_type_id and (not task or not task.is_active or task.modality != modality):
        raise metadata_error(["task_type_id: expected an active task matching tef_section"])

    tags = question.skill_tags
    ids = [tag.skill_id for tag in tags]
    skills = {
        skill.id: skill
        for skill in await db.scalars(
            select(Skill)
            .where(Skill.id.in_(ids))
            .order_by(Skill.id)
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
    }
    release_ids = {s.taxonomy_version_id for s in skills.values()}
    if len(release_ids) != 1 or None in release_ids:
        raise metadata_error(["skill_tags: select at least one skill from one taxonomy release"])
    release_id = release_ids.pop()
    status = await db.scalar(
        select(TaxonomyVersion.status)
        .where(TaxonomyVersion.id == release_id)
        .with_for_update(read=True)
    )
    if status != TaxonomyLifecycleStatus.ACTIVE:
        raise metadata_error(["skill_tags: taxonomy release must be active"])
    modalities: dict[uuid.UUID, set[str]] = {}
    for sid, name in await db.execute(
        select(SkillModality.skill_id, SkillModality.modality).where(
            SkillModality.skill_id.in_(ids)
        )
    ):
        modalities.setdefault(sid, set()).add(name)
    for index, tag in enumerate(tags):
        skill = skills.get(tag.skill_id)
        if not skill or not skill.is_active or not skill.is_assessable:
            raise metadata_error(
                [f"skill_tags.{index}.skill_id: select an active assessable skill"]
            )
        allowed = modalities.get(skill.id)
        if not allowed and skill.domain in {"reading", "listening", "writing", "speaking"}:
            allowed = {skill.domain}
        if allowed and modality not in allowed:
            raise metadata_error([f"skill_tags.{index}.skill_id: incompatible with {modality}"])
        if is_diagnostic(tag) and (tag.context or {}).get("basis") != "REVIEWED":
            raise metadata_error([f"skill_tags.{index}.context.basis: editorial review required"])
        data["skill_tags"][index].update(
            skill_code=skill.code, skill_name=skill.name, taxonomy_version_id=str(release_id)
        )

    data.update(
        snapshot_schema_version=SNAPSHOT_SCHEMA,
        section=section,
        modality=modality,
        task_code=task.code if task else None,
        taxonomy_version_id=str(release_id),
        stimulus_id=str(question.stimulus_id) if question.stimulus_id else None,
        stimulus_version_id=None,
    )
    _, issues = await TaggingValidationEngine.audit_skill_tags(db, tags, question.task_type_id)
    if issues:
        raise metadata_error([f"skill_tags: {issue['message']}" for issue in issues])

    if question.stimulus_id:
        stimulus = await db.scalar(
            select(Stimulus)
            .where(Stimulus.id == question.stimulus_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if not stimulus or stimulus.modality != modality:
            raise metadata_error(["stimulus_id: stimulus must match the question modality"])
        pinned = await BankContentService.freeze_stimulus(db, stimulus, actor_id)
        data.update(stimulus_version_id=str(pinned.id), stimulus=deepcopy(pinned.snapshot_payload))
    validate_published_question_metadata(data)
    return data


async def publish_revision(
    db: AsyncSession, question: Question, actor_id: uuid.UUID | None, changelog: str | None = None
) -> QuestionVersion:
    """Freeze one revision, branching if an earlier draft was already assigned."""
    version = await current_snapshot(db, question)
    if version and question.status == "published":
        return version
    data = await publication_snapshot(db, question, actor_id, changelog)
    if version and await revision_is_pinned(db, question, version):
        question.version += 1
        version = None
    data.update(status="published", version=question.version)
    question.status = "published"
    question.updated_by_user_id = actor_id
    return write_snapshot(db, question, version, actor_id, changelog, data=data)
