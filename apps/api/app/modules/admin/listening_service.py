"""Versioned private transcripts and durable background speech generation."""

import asyncio
import copy
import datetime
import hashlib
import io
import uuid

import structlog
from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppException
from app.modules.admin.bank_identity import digest
from app.modules.admin.bank_service import BankContentService
from app.modules.admin.enums import MediaType
from app.modules.admin.listening_models import ListeningAudioJob
from app.modules.admin.listening_provider import synthesize_speech
from app.modules.admin.listening_schemas import AudioGenerationRequest, TranscriptWrite
from app.modules.admin.models import MediaAsset
from app.modules.assessments.bank_models import (
    QuestionBankAsset,
    QuestionBankRevision,
    QuestionGroup,
    QuestionGroupStimulus,
    QuestionGroupVersion,
)
from app.modules.assessments.bank_schemas import (
    GroupQuestionInput,
    GroupStimulusInput,
    QuestionGroupUpdate,
    QuestionGroupWrite,
    RichBlock,
    StimulusPatch,
)
from app.modules.assessments.models import Question, Stimulus

logger = structlog.get_logger("tef-api.listening")


def transcript_text(stimulus: Stimulus) -> tuple[str, bool]:
    blocks = stimulus.content_blocks or []
    private = [
        b
        for b in blocks
        if b.get("audience") == "REVIEW_ONLY" and b.get("type") in {"dialogue", "paragraph"}
    ]
    if not blocks:
        return stimulus.content_text or "", True
    if len(private) != 1:
        return "", False
    block = private[0]
    if block["type"] == "dialogue":
        turns = block.get("turns", [])
        return "\n".join(t["text"] for t in turns), len(turns) == 1
    return "".join(r.get("text", "") for r in block.get("runs", [])), True


async def get_listening_stimulus(db: AsyncSession, stimulus_id: uuid.UUID) -> Stimulus:
    row = await db.scalar(
        select(Stimulus)
        .where(Stimulus.id == stimulus_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not row:
        raise AppException("Document introuvable.", "NOT_FOUND", 404)
    if row.modality != "listening":
        raise AppException("Ce document n'est pas un support d'écoute.", "INVALID_MODALITY", 422)
    return row


def check_version(row: Stimulus, expected: int) -> None:
    if row.version != expected:
        raise AppException(
            "Le document a changé. Rechargez sa version actuelle.",
            "CONCURRENT_MODIFICATION_CONFLICT",
            409,
        )


def require_single_narrator(row: Stimulus) -> str:
    text, supported = transcript_text(row)
    if not supported:
        raise AppException(
            "Cet éditeur prend en charge un transcript à un narrateur. Conservez les tours de dialogue dans l'éditeur de document.",
            "MULTI_SPEAKER_TRANSCRIPT",
            422,
        )
    return text


async def save_transcript(
    db: AsyncSession, stimulus_id: uuid.UUID, payload: TranscriptWrite, actor_id: uuid.UUID
) -> Stimulus:
    row = await get_listening_stimulus(db, stimulus_id)
    check_version(row, payload.expected_version)
    old = require_single_narrator(row)
    if not payload.transcript.strip():
        raise AppException("Renseignez le transcript.", "EMPTY_TRANSCRIPT", 422)
    if old == payload.transcript:
        return row
    blocks = copy.deepcopy(row.content_blocks or [])
    original = next(
        (
            b
            for b in blocks
            if b.get("audience") == "REVIEW_ONLY" and b.get("type") in {"dialogue", "paragraph"}
        ),
        None,
    )
    # A changed script invalidates audio only on the new document revision.
    blocks = [b for b in blocks if b is not original and b.get("type") != "audio"]
    block_id = original["block_id"] if original else "LISTENING_TRANSCRIPT"
    blocks.append(
        {
            "block_id": block_id,
            "type": "dialogue",
            "audience": "REVIEW_ONLY",
            "turns": [
                {
                    "turn_id": "NARRATOR",
                    "speaker": "Narrateur",
                    "text": payload.transcript,
                    "start_ms": None,
                    "end_ms": None,
                }
            ],
            "audio_asset": None,
        }
    )
    metadata = copy.deepcopy(row.source_metadata or {})
    metadata.pop("listening_audio", None)
    metadata["transcript_edit"] = {
        "actor_id": str(actor_id),
        "edited_at": datetime.datetime.now(datetime.UTC).isoformat(),
        "review_status": "PENDING",
    }
    return await BankContentService.revise_stimulus(
        db,
        row.id,
        StimulusPatch(
            expected_version=row.version,
            content_type="AUDIO",
            content_text=None,
            content_blocks=TypeAdapter(list[RichBlock]).validate_python(blocks),
            student_presentation=None,
            source_metadata=metadata,
        ),
        actor_id,
    )


async def expire_stale_job(db: AsyncSession, job: ListeningAudioJob) -> None:
    if job.status not in {"queued", "running"}:
        return
    start = (job.started_at or job.created_at).replace(tzinfo=datetime.UTC)
    if datetime.datetime.now(datetime.UTC) - start > datetime.timedelta(minutes=15):
        job.status = "failed"
        job.error_message = "La génération a expiré. Vous pouvez la relancer."
        job.completed_at = datetime.datetime.now(datetime.UTC)
        await db.flush()


async def queue_audio(
    db: AsyncSession, stimulus_id: uuid.UUID, payload: AudioGenerationRequest, actor_id: uuid.UUID
) -> tuple[ListeningAudioJob, bool]:
    row = await get_listening_stimulus(db, stimulus_id)
    check_version(row, payload.expected_version)
    text = require_single_narrator(row)
    if not text.strip() or len(text) > 12_000:
        raise AppException(
            "Enregistrez un transcript entre 1 et 12 000 caractères.", "INVALID_TRANSCRIPT", 422
        )
    if not settings.GEMINI_API_KEY:
        raise AppException(
            "La génération audio n'est pas configurée sur le serveur.", "TTS_UNAVAILABLE", 503
        )
    active = await db.scalar(
        select(ListeningAudioJob)
        .where(
            ListeningAudioJob.stimulus_id == row.id,
            ListeningAudioJob.status.in_(["queued", "running"]),
        )
        .order_by(ListeningAudioJob.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    if active:
        await expire_stale_job(db, active)
        if active.status != "failed":
            return active, False
    job = ListeningAudioJob(
        stimulus_id=row.id,
        stimulus_version=row.version,
        status="queued",
        created_by_user_id=actor_id,
        request_payload={
            "transcript": text,
            "voice": payload.voice,
            "style": payload.style,
            "model": settings.GEMINI_TTS_MODEL,
        },
    )
    db.add(job)
    await db.flush()
    return job, True


async def get_audio_job(db: AsyncSession, job_id: uuid.UUID) -> ListeningAudioJob:
    row = await db.scalar(
        select(ListeningAudioJob)
        .where(ListeningAudioJob.id == job_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not row:
        raise AppException("Génération introuvable.", "NOT_FOUND", 404)
    await expire_stale_job(db, row)
    return row


async def run_audio_job(db: AsyncSession, job_id: uuid.UUID, storage) -> ListeningAudioJob:
    job = await db.scalar(
        select(ListeningAudioJob).where(ListeningAudioJob.id == job_id).with_for_update()
    )
    if not job:
        raise AppException("Génération introuvable.", "NOT_FOUND", 404)
    if job.status != "queued":
        return job
    job.status = "running"
    job.started_at = datetime.datetime.now(datetime.UTC)
    request = copy.deepcopy(job.request_payload)
    await db.commit()
    uploaded_key = None
    try:
        content, duration = await asyncio.to_thread(synthesize_speech, request)
        await db.refresh(job, with_for_update=True)
        if job.status != "running":
            return job
        uploaded_key = await asyncio.to_thread(
            storage.upload_file, io.BytesIO(content), "audio/wav", "listening", ".wav"
        )
        media = MediaAsset(
            title=f"Écoute — {job.id}",
            filename=f"{uuid.uuid4()}.wav",
            content_type="audio/wav",
            file_size=len(content),
            storage_object_key=uploaded_key,
            bucket="tef-private",
            checksum=hashlib.sha256(content).hexdigest(),
            duration_seconds=duration,
            media_type=MediaType.AUDIO,
            is_public=False,
            uploaded_by_user_id=job.created_by_user_id,
        )
        db.add(media)
        await db.flush()
        job.media_asset_id = media.id
        job.status = "succeeded"
        job.completed_at = datetime.datetime.now(datetime.UTC)
        await db.flush()
        if not job.created_by_user_id:
            raise AppException(
                "Le compte ayant demandé la génération est indisponible.",
                "AUDIO_ACTOR_UNAVAILABLE",
                409,
            )
        document = await attach_audio(
            db, job.stimulus_id, job.id, job.stimulus_version, job.created_by_user_id
        )
        await sync_draft_questions(db, document, job.created_by_user_id)
        await db.commit()
    except Exception as exc:  # noqa: BLE001 -- provider errors must not leak keys or scripts
        # Provider/network exceptions can contain credentials or the submitted
        # script. Persist only an actionable, sanitized terminal error.
        await db.rollback()
        await db.refresh(job)
        if job.status != "succeeded":
            if uploaded_key:
                # Check durable state after rollback before compensating an
                # upload. Never delete an object after a lost commit ACK.
                persisted = await db.scalar(
                    select(MediaAsset.id)
                    .where(MediaAsset.storage_object_key == uploaded_key)
                    .limit(1)
                )
                if not persisted:
                    try:
                        await asyncio.to_thread(storage.delete_file, uploaded_key)
                    except Exception:  # noqa: BLE001 -- retain only a safe identifier
                        logger.warning("listening_upload_cleanup_failed", job_id=str(job_id))
            job.status = "failed"
            job.error_message = (
                "Le transcript a changé pendant la génération. L'ancien audio n'a pas été rattaché ; relancez la génération."
                if isinstance(exc, AppException)
                and exc.code in {"AUDIO_TRANSCRIPT_CHANGED", "CONCURRENT_MODIFICATION_CONFLICT"}
                else "La génération audio a échoué. Vérifiez la disponibilité et le quota Gemini, puis réessayez."
            )
            job.completed_at = datetime.datetime.now(datetime.UTC)
            await db.commit()
    return job


async def sync_draft_questions(db: AsyncSession, document: Stimulus, actor_id: uuid.UUID) -> None:
    """Move linked authoring drafts to the new audio; never rewrite frozen versions."""
    questions = list(
        (
            await db.scalars(
                select(Question)
                .where(
                    Question.stimulus_id == document.id,
                    Question.status == "draft",
                    Question.is_live_delivered.is_(False),
                )
                .order_by(Question.id)
                .with_for_update()
            )
        ).all()
    )
    revisions = {}
    for question in questions:
        question.version += 1
        question.updated_by_user_id = actor_id
        revisions[question.id] = question.version
    await db.flush()
    for question in questions:
        await BankContentService._question_version(
            db, GroupQuestionInput(question_id=question.id), actor_id
        )
    groups = list(
        (
            await db.scalars(
                select(QuestionGroup)
                .join(
                    QuestionGroupStimulus,
                    QuestionGroupStimulus.group_id == QuestionGroup.id,
                )
                .where(QuestionGroupStimulus.stimulus_id == document.id)
                .order_by(QuestionGroup.id)
            )
        ).all()
    )
    for group in groups:
        frozen = await db.scalar(
            select(QuestionGroupVersion).where(
                QuestionGroupVersion.group_id == group.id,
                QuestionGroupVersion.version == group.version,
            )
        )
        if not frozen:
            raise AppException(
                "La version du groupe est introuvable.", "GROUP_VERSION_NOT_FOUND", 409
            )
        snapshot = frozen.snapshot_payload
        question_ids = [uuid.UUID(member["id"]) for member in snapshot["questions"]]
        current = list(
            (await db.scalars(select(Question).where(Question.id.in_(question_ids)))).all()
        )
        if len(current) != len(question_ids) or any(
            q.status != "draft" or q.is_live_delivered for q in current
        ):
            continue
        if not set(question_ids).intersection(revisions):
            continue
        fields = {
            name: copy.deepcopy(snapshot[name])
            for name in QuestionGroupWrite.model_fields
            if name not in {"stimuli", "questions"} and name in snapshot
        }
        payload = QuestionGroupUpdate(
            **fields,
            expected_version=group.version,
            stimuli=[
                GroupStimulusInput(
                    stimulus_id=uuid.UUID(member["id"]),
                    version=document.version
                    if member["id"] == str(document.id)
                    else member["version"],
                    display_label=member.get("display_label"),
                )
                for member in snapshot["stimuli"]
            ],
            questions=[
                GroupQuestionInput(
                    question_id=uuid.UUID(member["id"]),
                    version=revisions.get(uuid.UUID(member["id"]), member["version"]),
                )
                for member in snapshot["questions"]
            ],
        )
        await BankContentService.write_group(db, payload, actor_id, group.id)


async def attach_audio(
    db: AsyncSession,
    stimulus_id: uuid.UUID,
    job_id: uuid.UUID,
    expected_version: int,
    actor_id: uuid.UUID,
) -> Stimulus:
    row = await get_listening_stimulus(db, stimulus_id)
    check_version(row, expected_version)
    job = await get_audio_job(db, job_id)
    if job.stimulus_id != row.id:
        raise AppException(
            "Cet audio appartient à un autre document.", "AUDIO_CONTEXT_MISMATCH", 422
        )
    if job.status != "succeeded" or not job.media_asset_id:
        raise AppException("L'audio n'est pas prêt.", "AUDIO_NOT_READY", 409)
    if (
        job.stimulus_version != row.version
        or require_single_narrator(row) != job.request_payload["transcript"]
    ):
        raise AppException(
            "Le transcript a changé depuis la génération. Régénérez l'audio.",
            "AUDIO_TRANSCRIPT_CHANGED",
            409,
        )
    media = await db.get(MediaAsset, job.media_asset_id)
    if not media or media.is_public:
        raise AppException("L'audio privé est indisponible.", "ASSET_UNAVAILABLE", 409)
    asset_id = f"GENERATED:AUDIO:{job.id}"
    asset_ref = {"id": asset_id, "revision": 1}
    pending = {
        "status": "PENDING",
        "reviewer_ref": None,
        "reviewed_at": None,
        "notes": "Écoute et validation éditoriale requises.",
    }
    manifest = {
        "id": asset_id,
        "revision": 1,
        "kind": "AUDIO",
        "media_type": "audio/wav",
        "locator": {"kind": "PACKAGE", "path": f"assets/{job.id}.wav"},
        "sha256": media.checksum,
        "byte_size": media.file_size,
        "duration_ms": round((media.duration_seconds or 0) * 1000),
        "width_px": None,
        "height_px": None,
        "provenance": {
            "origin": "AI_AUTHORED",
            "source_refs": [],
            "derived_from": [],
            "generator": {
                "provider": "Google",
                "model": job.request_payload["model"],
                "prompt_version": "listening-tts-v1",
                "parameters": {
                    "voice": job.request_payload["voice"],
                    "style": job.request_payload["style"],
                    "transcript_sha256": hashlib.sha256(
                        job.request_payload["transcript"].encode()
                    ).hexdigest(),
                },
            },
            "changes": [],
            "creator_ref": str(job.created_by_user_id) if job.created_by_user_id else None,
            "created_at": job.completed_at.isoformat() if job.completed_at else None,
        },
        "review": pending,
        "source_metadata": {},
    }
    binding = QuestionBankAsset(external_id=asset_id, source_revision=1, media_asset_id=media.id)
    db.add(binding)
    await db.flush()
    canonical_payload = {
        "schema_version": "tef.bank.v2.1.0",
        "catalog_version": "tef.canada.catalog.v2.1.0",
        "record": manifest,
    }
    db.add(
        QuestionBankRevision(
            entity_kind="assets",
            external_id=asset_id,
            source_revision=1,
            content_hash=digest(canonical_payload),
            canonical_payload=canonical_payload,
            target_id=binding.id,
            created_by_user_id=actor_id,
        )
    )
    blocks = copy.deepcopy(row.content_blocks or [])
    if not blocks:
        blocks = [
            {
                "block_id": "TRANSCRIPT",
                "type": "dialogue",
                "audience": "REVIEW_ONLY",
                "turns": [
                    {
                        "turn_id": "NARRATOR",
                        "speaker": "Narrateur",
                        "text": job.request_payload["transcript"],
                        "start_ms": None,
                        "end_ms": None,
                    }
                ],
                "audio_asset": None,
            }
        ]
    existing_audio = [b for b in blocks if b.get("type") == "audio"]
    if len(existing_audio) > 1:
        raise AppException(
            "Ce document contient plusieurs extraits. Utilisez l'éditeur de document.",
            "MULTI_AUDIO_DOCUMENT",
            422,
        )
    block_id = existing_audio[0]["block_id"] if existing_audio else "LISTENING_AUDIO"
    blocks = [b for b in blocks if b.get("type") != "audio"]
    blocks.insert(
        0,
        {
            "block_id": block_id,
            "type": "audio",
            "audience": "CANDIDATE",
            "asset": asset_ref,
            "segment": None,
        },
    )
    metadata = copy.deepcopy(row.source_metadata or {})
    metadata["listening_audio"] = {
        "job_id": str(job.id),
        "media_asset_id": str(media.id),
        "review_status": "PENDING",
    }
    return await BankContentService.revise_stimulus(
        db,
        row.id,
        StimulusPatch(
            expected_version=row.version,
            content_type="AUDIO",
            content_text=None,
            content_blocks=TypeAdapter(list[RichBlock]).validate_python(blocks),
            student_presentation=None,
            source_metadata=metadata,
        ),
        actor_id,
    )
