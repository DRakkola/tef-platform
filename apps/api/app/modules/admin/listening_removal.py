"""Remove listening drafts from authoring while preserving the immutable bank history."""

import asyncio
import datetime
import uuid
from dataclasses import dataclass

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.core.storage import StorageService
from app.modules.admin.bank_identity import digest
from app.modules.admin.bank_service import BankContentService
from app.modules.admin.enums import AuditAction, ContentStatus, MediaType
from app.modules.admin.listening_models import ListeningAudioJob, ListeningStudio
from app.modules.admin.listening_schemas import (
    LISTENING_REMOVED_AT,
    TranscriptRemovalPreview,
    TranscriptRemovalResult,
)
from app.modules.admin.listening_service import get_listening_stimulus, listening_list_details
from app.modules.admin.models import MediaAsset, QuestionVersion
from app.modules.admin.service import AuditService
from app.modules.assessments.bank_models import (
    QuestionBankAsset,
    QuestionGroupQuestion,
    QuestionGroupStimulus,
)
from app.modules.assessments.bank_schemas import StimulusPatch
from app.modules.assessments.models import (
    AssessmentSectionQuestion,
    AttemptAnswer,
    Question,
    Stimulus,
)
from app.modules.learning.models import Mistake


@dataclass
class RemovalPlan:
    stimulus: Stimulus
    questions: list[Question]
    removable_audio_ids: set[uuid.UUID]
    preview: TranscriptRemovalPreview


async def prepare_removal(db: AsyncSession, stimulus_id: uuid.UUID) -> RemovalPlan:
    stimulus = await get_listening_stimulus(db, stimulus_id)
    questions = list(
        await db.scalars(
            select(Question)
            .where(Question.stimulus_id == stimulus.id)
            .order_by(Question.id)
            .with_for_update()
        )
    )
    jobs = list(
        await db.scalars(
            select(ListeningAudioJob)
            .where(ListeningAudioJob.stimulus_id == stimulus.id)
            .order_by(ListeningAudioJob.id)
        )
    )
    question_ids = [question.id for question in questions]
    reason = None
    if any(job.status in ("queued", "running") for job in jobs):
        reason = "Attendez la fin de la tâche audio ou annulez-la avant de supprimer ce transcript."
    elif any(
        question.is_live_delivered
        or question.status
        not in {
            ContentStatus.DRAFT.value,
            ContentStatus.REJECTED.value,
            ContentStatus.ARCHIVED.value,
        }
        for question in questions
    ) or (
        question_ids
        and await db.scalar(
            select(
                exists().where(AssessmentSectionQuestion.question_id.in_(question_ids))
                | exists().where(AttemptAnswer.question_id.in_(question_ids))
                | exists().where(Mistake.question_id.in_(question_ids))
            )
        )
    ):
        reason = "Ce transcript est lié à des questions utilisées ou en cours de validation."
    if reason is None:
        linked_groups = (
            select(QuestionGroupStimulus.group_id)
            .where(QuestionGroupStimulus.stimulus_id == stimulus_id)
            .union(
                select(QuestionGroupQuestion.group_id).where(
                    QuestionGroupQuestion.question_id.in_(question_ids)
                )
            )
        )
        if await db.scalar(
            select(
                exists().where(
                    QuestionGroupStimulus.group_id.in_(linked_groups),
                    QuestionGroupStimulus.stimulus_id != stimulus_id,
                )
                | exists().where(
                    QuestionGroupQuestion.group_id.in_(linked_groups),
                    QuestionGroupQuestion.question_id.not_in(question_ids),
                )
            )
        ):
            reason = (
                "Ce transcript appartient à un groupe partagé avec d’autres documents ou questions."
            )
    details = await listening_list_details(db, [stimulus])
    attached = details[stimulus.id][1]
    audio_ids = {job.media_asset_id for job in jobs if job.media_asset_id}
    if attached:
        audio_ids.add(attached)
    removable = (
        set(
            await db.scalars(
                select(MediaAsset.id).where(
                    MediaAsset.id.in_(audio_ids),
                    MediaAsset.media_type == MediaType.AUDIO,
                    MediaAsset.is_public.is_(False),
                    ~exists().where(QuestionBankAsset.media_asset_id == MediaAsset.id),
                    ~exists().where(QuestionVersion.media_asset_id == MediaAsset.id),
                    ~exists().where(
                        ListeningAudioJob.media_asset_id == MediaAsset.id,
                        ListeningAudioJob.stimulus_id != stimulus.id,
                    ),
                    ~exists().where(
                        Stimulus.media_asset_id == MediaAsset.id, Stimulus.id != stimulus.id
                    ),
                )
            )
        )
        if audio_ids
        else set()
    )
    studio = await db.get(ListeningStudio, stimulus_id)
    token = digest(
        {
            "stimulus": str(stimulus.id),
            "version": stimulus.version,
            "studio_revision": studio.revision if studio else None,
            "questions": [(str(q.id), q.version, q.status) for q in questions],
            "audio": sorted(str(asset_id) for asset_id in audio_ids),
            "removable_audio": sorted(str(asset_id) for asset_id in removable),
        }
    )
    return RemovalPlan(
        stimulus,
        questions,
        removable,
        TranscriptRemovalPreview(
            token=token,
            linked_question_count=len(questions),
            audio_count=len(audio_ids) or int(bool(stimulus.media_url)),
            retained_audio_count=len(audio_ids - removable)
            or int(bool(stimulus.media_url and not audio_ids)),
            blocked_reason=reason,
        ),
    )


async def remove_transcript(
    db: AsyncSession,
    storage: StorageService,
    stimulus_id: uuid.UUID,
    token: str,
    actor_id: uuid.UUID,
) -> TranscriptRemovalResult:
    plan = await prepare_removal(db, stimulus_id)
    if plan.preview.token != token:
        raise AppException(
            "Le transcript ou ses éléments liés ont changé. Vérifiez de nouveau la suppression.",
            "CONCURRENT_MODIFICATION_CONFLICT",
            409,
        )
    if plan.preview.blocked_reason:
        raise AppException(plan.preview.blocked_reason, "TRANSCRIPT_IN_USE", 409)

    now = datetime.datetime.now(datetime.UTC)
    metadata = {
        **(plan.stimulus.source_metadata or {}),
        LISTENING_REMOVED_AT: now.isoformat(),
    }
    await BankContentService.revise_stimulus(
        db,
        stimulus_id,
        StimulusPatch(expected_version=plan.stimulus.version, source_metadata=metadata),
        actor_id,
    )
    for question in plan.questions:
        question.status = ContentStatus.ARCHIVED.value
        question.updated_by_user_id = actor_id
        question.updated_at = now
        await AuditService.log_event(
            db,
            actor_user_id=actor_id,
            action=AuditAction.ARCHIVE,
            entity_type="question",
            entity_id=question.id,
            payload={"reason": "listening_transcript_removed", "stimulus_id": str(stimulus_id)},
        )
    await AuditService.log_event(
        db,
        actor_user_id=actor_id,
        action=AuditAction.ARCHIVE,
        entity_type="stimulus",
        entity_id=stimulus_id,
        payload={"reason": "listening_transcript_removed", "question_count": len(plan.questions)},
    )
    studio = await db.get(ListeningStudio, stimulus_id)
    if studio:
        from app.modules.admin.studio_engine import object_keys
        from app.modules.admin.studio_service import cleanup, release

        resources = studio.resources
        await db.delete(studio)
    await db.commit()
    if studio:
        await cleanup(storage, object_keys(resources))
        await asyncio.to_thread(
            release, [v["provider"] for v in resources.get("voices", {}).values()]
        )

    # Keep the media record available for retry if object storage rejects the deletion.
    failed = 0
    for media_id in sorted(plan.removable_audio_ids):
        media = await db.scalar(
            select(MediaAsset)
            .where(
                MediaAsset.id == media_id,
                ~exists().where(QuestionBankAsset.media_asset_id == MediaAsset.id),
                ~exists().where(QuestionVersion.media_asset_id == MediaAsset.id),
                ~exists().where(
                    Stimulus.media_asset_id == MediaAsset.id, Stimulus.id != stimulus_id
                ),
                ~exists().where(
                    ListeningAudioJob.media_asset_id == MediaAsset.id,
                    ListeningAudioJob.stimulus_id != stimulus_id,
                ),
            )
            .with_for_update()
        )
        if not media:
            failed += 1
            continue
        try:
            deleted = await asyncio.to_thread(storage.delete_file, media.storage_object_key)
        except Exception:  # noqa: BLE001 -- an unavailable storage backend must leave metadata for retry
            deleted = False
        if deleted:
            await db.delete(media)
        else:
            failed += 1
    await db.commit()
    return TranscriptRemovalResult(
        archived_questions=len(plan.questions), audio_cleanup_failures=failed
    )
