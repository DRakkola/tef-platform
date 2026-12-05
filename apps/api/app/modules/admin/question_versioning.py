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
) -> QuestionVersion:
    """Write a working snapshot after the caller locks the question and checks for pins."""
    if version is None:
        version = QuestionVersion(
            question_id=question.id, version=question.version, created_by_user_id=actor_id
        )
        db.add(version)
    data = QuestionSerializer.to_frozen_snapshot(question, changelog=changelog)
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
