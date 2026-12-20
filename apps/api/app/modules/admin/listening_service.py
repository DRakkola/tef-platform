"""Versioned private transcripts and durable background speech generation."""

import asyncio
import copy
import datetime
import hashlib
import io
import uuid
from typing import Any

import httpx
import structlog
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.storage import StorageService
from app.modules.admin.bank_identity import digest
from app.modules.admin.bank_service import BankContentService
from app.modules.admin.enums import MediaType
from app.modules.admin.listening_models import ListeningAudioJob, ListeningStudio
from app.modules.admin.listening_profile import (
    add_oral_markers,
    delivery_style,
    resolve_profile,
    voice_design,
)
from app.modules.admin.listening_provider import VOICE_DESIGN_MODELS, synthesize_speech
from app.modules.admin.listening_schemas import (
    LISTENING_REMOVED_AT,
    MAX_DIALOGUE_SPEAKERS,
    MAX_DIALOGUE_TURNS,
    MAX_TRANSCRIPT_LENGTH,
    AudioGenerationRequest,
    TranscriptContent,
    TranscriptTurn,
    TranscriptWrite,
)
from app.modules.admin.listening_transcription import (
    AUDIO_TYPES,
    TRANSCRIPTION_PROMPT_VERSION,
    inspect_audio,
    require_transcription_model,
    transcribe_audio,
)
from app.modules.admin.models import MediaAsset
from app.modules.assessments.bank_models import (
    QuestionBankAsset,
    QuestionBankRevision,
    QuestionGroup,
    QuestionGroupStimulus,
    QuestionGroupVersion,
)
from app.modules.assessments.bank_schemas import (
    AudioBlock,
    DialogueBlock,
    GroupQuestionInput,
    GroupStimulusInput,
    QuestionGroupUpdate,
    QuestionGroupWrite,
    RichBlock,
    StimulusPatch,
)
from app.modules.assessments.models import Question, Stimulus

logger = structlog.get_logger("tef-api.listening")
AUDIO_JOB_TIMEOUT = datetime.timedelta(minutes=15)
AUDIO_JOB_EXPIRED = "La génération a expiré. Vous pouvez la relancer."
TRANSCRIPTION_JOB_EXPIRED = "La transcription a expiré. Vous pouvez la relancer."


async def listening_list_details(
    db: AsyncSession, rows: list[Stimulus]
) -> dict[uuid.UUID, tuple[int, uuid.UUID | None]]:
    """Resolve question counts and available audio in batches for the current list page."""
    if not rows:
        return {}
    count_rows = await db.execute(
        select(Question.stimulus_id, func.count(Question.id))
        .where(Question.stimulus_id.in_([row.id for row in rows]))
        .group_by(Question.stimulus_id)
    )
    counts = dict(count_rows.tuples().all())
    references = {
        row.id: (block["asset"]["id"], block["asset"]["revision"])
        for row in rows
        for block in row.content_blocks or []
        if block["type"] == "audio" and block["audience"] == "CANDIDATE"
    }
    assets: dict[tuple[str, int], uuid.UUID] = {}
    if references:
        asset_rows = await db.execute(
            select(
                QuestionBankAsset.external_id,
                QuestionBankAsset.source_revision,
                QuestionBankAsset.media_asset_id,
            )
            .join(MediaAsset, MediaAsset.id == QuestionBankAsset.media_asset_id)
            .where(
                MediaAsset.media_type == MediaType.AUDIO,
                tuple_(QuestionBankAsset.external_id, QuestionBankAsset.source_revision).in_(
                    set(references.values())
                ),
            )
        )
        assets = {(external_id, revision): media for external_id, revision, media in asset_rows}
    resolved = {stimulus_id: assets.get(reference) for stimulus_id, reference in references.items()}
    return {
        row.id: (counts.get(row.id, 0), resolved.get(row.id) or row.media_asset_id) for row in rows
    }


def transcript_content(stimulus: Stimulus) -> tuple[str, list[TranscriptTurn], bool]:
    blocks = stimulus.content_blocks or []
    private = [
        b
        for b in blocks
        if b.get("audience") == "REVIEW_ONLY" and b.get("type") in {"dialogue", "paragraph"}
    ]
    if not blocks:
        return stimulus.content_text or "", [], True
    if len(private) != 1 or sum(b.get("type") == "audio" for b in blocks) > 1:
        return "", [], False
    block = private[0]
    if block["type"] == "dialogue":
        source = block.get("turns", [])
        if len(source) > MAX_DIALOGUE_TURNS:
            return "", [], False
        text = "\n".join(turn["text"] for turn in source)
        if len(source) <= 1:
            return text, [], len(source) == 1
        if len(text) > MAX_TRANSCRIPT_LENGTH:
            return "", [], False
        try:
            turns = [
                TranscriptTurn(turn_id=turn["turn_id"], speaker=turn["speaker"], text=turn["text"])
                for turn in source
            ]
        except ValidationError:
            return "", [], False
        return text, turns, len({turn.speaker for turn in turns}) <= MAX_DIALOGUE_SPEAKERS
    return "".join(r.get("text", "") for r in block.get("runs", [])), [], True


def transcript_block(payload: TranscriptContent, block_id: str) -> DialogueBlock:
    turns = payload.turns
    if turns is None:
        if payload.transcript is None or not payload.transcript.strip():
            raise AppException("Renseignez le transcript.", "EMPTY_TRANSCRIPT", 422)
        turns = [TranscriptTurn(turn_id="NARRATOR", speaker="Narrateur", text=payload.transcript)]
    return DialogueBlock.model_validate(
        {
            "block_id": block_id,
            "type": "dialogue",
            "audience": "REVIEW_ONLY",
            "turns": [turn.model_dump() for turn in turns],
        }
    )


async def get_listening_stimulus(db: AsyncSession, stimulus_id: uuid.UUID) -> Stimulus:
    row = await db.scalar(
        select(Stimulus)
        .where(Stimulus.id == stimulus_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not row or (row.source_metadata or {}).get(LISTENING_REMOVED_AT):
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


def require_transcript(row: Stimulus) -> tuple[str, list[TranscriptTurn]]:
    text, turns, supported = transcript_content(row)
    if not supported:
        raise AppException(
            "Ce support dépasse le format du générateur. Utilisez l’éditeur de document.",
            "UNSUPPORTED_LISTENING_TRANSCRIPT",
            422,
        )
    return text, turns


async def save_transcript(
    db: AsyncSession, stimulus_id: uuid.UUID, payload: TranscriptWrite, actor_id: uuid.UUID
) -> Stimulus:
    row = await get_listening_stimulus(db, stimulus_id)
    check_version(row, payload.expected_version)
    if await db.get(ListeningStudio, stimulus_id):
        raise AppException("Modifiez le brouillon dans Studio audio IA.", "STUDIO_MANAGED", 409)
    old, old_turns = require_transcript(row)
    if old_turns and payload.turns is None:
        raise AppException("Conservez les répliques du dialogue.", "DIALOGUE_TURNS_REQUIRED", 422)
    if payload.turns == old_turns or (not payload.turns and old == payload.transcript):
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
    # A generated recording depends on the script. Correcting a transcription
    # leaves the source recording attached to the new revision.
    metadata = copy.deepcopy(row.source_metadata or {})
    keep_audio = has_uploaded_audio(row)
    blocks = [b for b in blocks if b is not original and (keep_audio or b.get("type") != "audio")]
    block_id = original["block_id"] if original else "LISTENING_TRANSCRIPT"
    blocks.append(transcript_block(payload, block_id).model_dump(mode="json"))
    if not keep_audio:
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


def has_uploaded_audio(row: Stimulus) -> bool:
    metadata = (row.source_metadata or {}).get("listening_audio")
    return isinstance(metadata, dict) and metadata.get("origin") == "upload"


async def expire_stale_job(db: AsyncSession, job: ListeningAudioJob) -> None:
    if job.status not in {"queued", "running"}:
        return
    start = (job.started_at or job.updated_at).replace(tzinfo=datetime.UTC)
    if datetime.datetime.now(datetime.UTC) - start > AUDIO_JOB_TIMEOUT:
        job.status = "failed"
        job.error_message = (
            TRANSCRIPTION_JOB_EXPIRED if job.operation == "transcription" else AUDIO_JOB_EXPIRED
        )
        job.completed_at = datetime.datetime.now(datetime.UTC)
        await db.flush()


async def queue_audio(
    db: AsyncSession, stimulus_id: uuid.UUID, payload: AudioGenerationRequest, actor_id: uuid.UUID
) -> tuple[ListeningAudioJob, bool]:
    row = await get_listening_stimulus(db, stimulus_id)
    check_version(row, payload.expected_version)
    if await db.get(ListeningStudio, stimulus_id):
        raise AppException(
            "Utilisez Studio audio IA pour générer un aperçu.", "STUDIO_MANAGED", 409
        )
    text, turns = require_transcript(row)
    if not text.strip() or len(text) > MAX_TRANSCRIPT_LENGTH:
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
            if active.operation == "transcription":
                raise AppException("Une transcription est déjà en cours.", "JOB_ACTIVE", 409)
            return active, False
    request: dict[str, Any] = {
        "transcript": text,
        "voice": payload.voice,
        "style": payload.style,
        "model": settings.GEMINI_TTS_MODEL,
    }
    if (
        payload.options or payload.speaker_options
    ) and settings.GEMINI_TTS_MODEL not in VOICE_DESIGN_MODELS:
        raise AppException(
            "Le modèle Gemini configuré ne prend pas en charge les profils de voix.",
            "VOICE_DESIGN_UNAVAILABLE",
            503,
        )
    if turns:
        options = {speaker.speaker: speaker.options for speaker in payload.speaker_options or []}
        names = list(dict.fromkeys(turn.speaker for turn in turns))
        if set(options) != set(names) or len(options) != len(payload.speaker_options or []):
            raise AppException(
                "Choisissez un profil pour chaque intervenant du dialogue.",
                "INVALID_SPEAKER_OPTIONS",
                422,
            )
        profiles = {speaker: resolve_profile(options[speaker]) for speaker in names}
        request = {
            "transcript": text,
            "turns": [
                {
                    **turn.model_dump(mode="json"),
                    "spoken_text": add_oral_markers(
                        turn.text, profiles[turn.speaker], opening=index == 0
                    ),
                }
                for index, turn in enumerate(turns)
            ],
            "model": settings.GEMINI_TTS_MODEL,
            "speakers": [
                {
                    "speaker": speaker,
                    "profile": profile.model_dump(mode="json"),
                    "voice_design": voice_design(profile),
                    "style": delivery_style(profile),
                }
                for speaker, profile in profiles.items()
            ],
        }
    elif payload.speaker_options:
        raise AppException(
            "Ce transcript utilise un seul profil de narration.",
            "INVALID_SPEAKER_OPTIONS",
            422,
        )
    elif payload.options:
        profile = resolve_profile(payload.options)
        request = {
            "transcript": text,
            "spoken_transcript": add_oral_markers(text, profile),
            "style": delivery_style(profile),
            "model": settings.GEMINI_TTS_MODEL,
            "profile": profile.model_dump(mode="json"),
            "voice_design": voice_design(profile),
        }
    job = ListeningAudioJob(
        stimulus_id=row.id,
        stimulus_version=row.version,
        status="queued",
        created_by_user_id=actor_id,
        request_payload=request,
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


async def enqueue_audio_job(db: AsyncSession, job: ListeningAudioJob) -> None:
    await db.commit()  # The worker must see the queued row before dispatch.
    try:
        from app.workers.tasks import run_listening_audio_job_task

        task = run_listening_audio_job_task.delay(str(job.id))
    except Exception:  # noqa: BLE001 -- persist a sanitized broker failure
        await db.refresh(job, with_for_update=True)
        if job.status == "queued":
            job.status = "failed"
            job.completed_at = datetime.datetime.now(datetime.UTC)
            job.error_message = "Le service de traitement audio est indisponible. Réessayez après son rétablissement."
    else:
        job.celery_task_id = str(task.id)
    await db.commit()
    await db.refresh(job)


async def lock_audio_retry(db: AsyncSession, job_id: uuid.UUID) -> ListeningAudioJob:
    job = await db.get(ListeningAudioJob, job_id)
    if not job:
        raise AppException("Génération introuvable.", "NOT_FOUND", 404)
    # Serialize retries with starts and transcript edits for this document.
    stimulus = await get_listening_stimulus(db, job.stimulus_id)
    job = await get_audio_job(db, job_id)
    if job.status not in {"failed", "cancelled"}:
        raise AppException("Cette génération ne peut pas être relancée.", "JOB_NOT_RETRYABLE", 409)
    check_version(stimulus, job.stimulus_version)
    if job.operation == "transcription":
        require_transcription_model()
        if job.media_asset_id is None:
            raise AppException("Le fichier audio privé est indisponible.", "ASSET_UNAVAILABLE", 409)
    elif not settings.GEMINI_API_KEY:
        raise AppException("La génération audio est indisponible.", "TTS_UNAVAILABLE", 503)
    active = await db.scalar(
        select(ListeningAudioJob.id)
        .where(
            ListeningAudioJob.stimulus_id == stimulus.id,
            ListeningAudioJob.id != job.id,
            ListeningAudioJob.status.in_(["queued", "running"]),
        )
        .limit(1)
    )
    if active:
        raise AppException(
            "Une génération est déjà en cours pour ce transcript.", "JOB_ACTIVE", 409
        )
    return job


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
    from app.modules.costs import meter

    meter.identify("admin", job.created_by_user_id, job.id)
    meter.worker_loop.set(asyncio.get_running_loop())
    if job.operation == "transcription":
        return await run_transcription_job(db, job, storage)
    uploaded_key = None
    try:
        if "studio" in request:
            from app.modules.admin.studio_service import render_job

            return await render_job(db, job, storage)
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
                await cleanup_uncommitted_audio(db, storage, uploaded_key)
            job.status = "failed"
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429:
                job.error_message = (
                    "Gemini limite les demandes de génération audio. Réessayez plus tard."
                )
            elif (
                "studio" in request
                and isinstance(exc, httpx.HTTPStatusError)
                and exc.response.status_code == 404
            ):
                job.error_message = (
                    "Voix indisponible. Recréez-la ou choisissez une voix de la bibliothèque."
                )
            elif isinstance(exc, AppException) and exc.code in {
                "AUDIO_TRANSCRIPT_CHANGED",
                "STUDIO_STALE",
                "CONCURRENT_MODIFICATION_CONFLICT",
            }:
                job.error_message = (
                    "Le transcript a changé pendant la génération. "
                    "L'ancien audio n'a pas été rattaché ; relancez la génération."
                )
            else:
                job.error_message = (
                    "La génération audio a échoué. "
                    "Vérifiez la disponibilité et le quota Gemini, puis réessayez."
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


async def register_listening_asset(
    db: AsyncSession,
    media: MediaAsset,
    asset_id: str,
    actor_id: uuid.UUID,
    *,
    job: ListeningAudioJob | None = None,
    generator: dict[str, Any] | None = None,
) -> None:
    created_at = job.completed_at if job else media.created_at
    pending = {
        "status": "PENDING",
        "reviewer_ref": None,
        "reviewed_at": None,
        "notes": "Écoute et validation éditoriale requises.",
    }
    provenance: dict[str, Any] = {
        "origin": "AI_AUTHORED" if generator else "UNKNOWN",
        "source_refs": [],
        "derived_from": [],
        "generator": generator,
        "changes": [],
        "creator_ref": str(job.created_by_user_id)
        if generator and job and job.created_by_user_id
        else None,
        "created_at": created_at.isoformat() if created_at else None,
    }
    manifest = {
        "id": asset_id,
        "revision": 1,
        "kind": "AUDIO",
        "media_type": media.content_type,
        "locator": {
            "kind": "PACKAGE",
            "path": f"assets/{job.id if job else media.id}{AUDIO_TYPES[media.content_type]}",
        },
        "sha256": media.checksum,
        "byte_size": media.file_size,
        "duration_ms": round((media.duration_seconds or 0) * 1000),
        "width_px": None,
        "height_px": None,
        "provenance": provenance,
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
    if await db.get(ListeningStudio, stimulus_id):
        raise AppException("Approuvez l’aperçu dans Studio audio IA.", "STUDIO_MANAGED", 409)
    if job.operation != "generation" or "studio" in job.request_payload:
        raise AppException(
            "Le fichier d'origine est rattaché lors de la transcription.",
            "AUDIO_CONTEXT_MISMATCH",
            422,
        )
    if job.status != "succeeded" or not job.media_asset_id:
        raise AppException("L'audio n'est pas prêt.", "AUDIO_NOT_READY", 409)
    text, turns = require_transcript(row)
    request = job.request_payload
    expected_turns = [
        {key: turn[key] for key in ("turn_id", "speaker", "text")}
        for turn in request.get("turns", [])
    ]
    if (
        job.stimulus_version != row.version
        or text != request["transcript"]
        or [turn.model_dump() for turn in turns] != expected_turns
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
    parameters: dict[str, Any] = {
        "transcript_sha256": hashlib.sha256(request["transcript"].encode()).hexdigest(),
    }
    profile = job.profile
    if turns:
        prompt_version = "listening-dialogue-v1"
        parameters.update(
            speakers=[speaker.model_dump(mode="json") for speaker in job.speaker_profiles],
            spoken_transcript_sha256=hashlib.sha256(
                "\n".join(turn["spoken_text"] for turn in request["turns"]).encode()
            ).hexdigest(),
        )
    elif profile:
        prompt_version = "listening-tts-v2"
        parameters.update(
            style=request["style"],
            profile=profile.model_dump(mode="json"),
            spoken_transcript_sha256=hashlib.sha256(
                request["spoken_transcript"].encode()
            ).hexdigest(),
        )
    else:
        prompt_version = "listening-tts-v1"
        parameters.update(voice=request["voice"], style=request["style"])
    await register_listening_asset(
        db,
        media,
        asset_id,
        actor_id,
        job=job,
        generator={
            "provider": "Google",
            "model": request["model"],
            "prompt_version": prompt_version,
            "parameters": parameters,
        },
    )
    return await revise_audio_attachment(
        db,
        row,
        text,
        asset_id,
        actor_id,
        {"job_id": str(job.id), "media_asset_id": str(media.id), "review_status": "PENDING"},
    )


async def revise_audio_attachment(
    db: AsyncSession,
    row: Stimulus,
    transcript: str,
    asset_id: str,
    actor_id: uuid.UUID,
    audio_metadata: dict[str, str],
    *,
    studio_turns: list[dict] | None = None,
) -> Stimulus:
    asset_ref = {"id": asset_id, "revision": 1}
    blocks = copy.deepcopy(row.content_blocks or [])
    if studio_turns:
        original = next(
            (
                b
                for b in blocks
                if b.get("audience") == "REVIEW_ONLY" and b.get("type") in {"dialogue", "paragraph"}
            ),
            None,
        )
        blocks = [b for b in blocks if b is not original]
        blocks.append(
            {
                "block_id": original["block_id"] if original else "TRANSCRIPT",
                "type": "dialogue",
                "audience": "REVIEW_ONLY",
                "turns": studio_turns,
                "audio_asset": None,
            }
        )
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
                        "text": transcript,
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
    dialogue = next(
        (b for b in blocks if b["type"] == "dialogue" and b["audience"] == "REVIEW_ONLY"), None
    )
    if dialogue:
        dialogue["audio_asset"] = asset_ref
        for turn in dialogue["turns"]:
            turn["start_ms"] = None
            turn["end_ms"] = None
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
    from app.modules.assessments.bank_schemas import StudentPresentation

    metadata = copy.deepcopy(row.source_metadata or {})
    metadata["listening_audio"] = audio_metadata
    return await BankContentService.revise_stimulus(
        db,
        row.id,
        StimulusPatch(
            expected_version=row.version,
            content_type="AUDIO",
            content_text=None,
            content_blocks=TypeAdapter(list[RichBlock]).validate_python(blocks),
            student_presentation=StudentPresentation.model_validate(row.student_presentation)
            if row.student_presentation is not None
            else None,
            source_metadata=metadata,
        ),
        actor_id,
    )


async def cleanup_uncommitted_audio(
    db: AsyncSession, storage: StorageService, object_key: str
) -> None:
    # Check durable state before compensating for a failed upload or commit.
    try:
        saved = await db.scalar(
            select(MediaAsset.id).where(MediaAsset.storage_object_key == object_key).limit(1)
        )
        if saved is None:
            await asyncio.to_thread(storage.delete_file, object_key)
    except Exception:  # noqa: BLE001 -- preserve the original error and any committed object
        logger.warning("listening_upload_cleanup_failed")


async def upload_transcript_audio(
    db: AsyncSession,
    storage: StorageService,
    stimulus_id: uuid.UUID,
    expected_version: int,
    upload_id: uuid.UUID,
    data: bytes,
    declared_type: str,
    filename: str,
    actor_id: uuid.UUID,
) -> Stimulus:
    mime, extension, duration = await asyncio.to_thread(
        inspect_audio, data, declared_type, filename
    )
    checksum = hashlib.sha256(data).hexdigest()
    row = await get_listening_stimulus(db, stimulus_id)
    existing = await db.get(MediaAsset, upload_id)
    audio_metadata = (row.source_metadata or {}).get("listening_audio")
    if existing is not None:
        if (
            isinstance(audio_metadata, dict)
            and audio_metadata.get("upload_id") == str(upload_id)
            and existing.checksum == checksum
            and existing.uploaded_by_user_id == actor_id
        ):
            return row
        raise AppException("Cet import est déjà utilisé.", "UPLOAD_ID_CONFLICT", 409)
    check_version(row, expected_version)
    studio = await db.get(ListeningStudio, stimulus_id)
    if studio and (studio.version != row.version or studio.resources.get("preview")):
        raise AppException("Vérifiez le brouillon avant de joindre cet audio.", "STUDIO_STALE", 409)
    transcript, _ = require_transcript(row)
    if not transcript.strip():
        raise AppException("Enregistrez d’abord le transcript.", "EMPTY_TRANSCRIPT", 422)

    object_key = None
    try:
        object_key = await asyncio.to_thread(
            storage.upload_file, io.BytesIO(data), mime, "listening", extension, uuid.uuid4().hex
        )
        media = MediaAsset(
            id=upload_id,
            title=row.title,
            filename=f"{upload_id}{extension}",
            content_type=mime,
            file_size=len(data),
            storage_object_key=object_key,
            bucket="tef-private",
            checksum=checksum,
            duration_seconds=duration,
            media_type=MediaType.AUDIO,
            is_public=False,
            uploaded_by_user_id=actor_id,
        )
        db.add(media)
        await db.flush()
        asset_id = f"UPLOADED:AUDIO:{upload_id}"
        await register_listening_asset(db, media, asset_id, actor_id)
        document = await revise_audio_attachment(
            db,
            row,
            transcript,
            asset_id,
            actor_id,
            {
                "upload_id": str(upload_id),
                "media_asset_id": str(media.id),
                "origin": "upload",
                "review_status": "PENDING",
            },
        )
        await sync_draft_questions(db, document, actor_id)
        if studio:
            studio.version = document.version
            studio.revision += 1
        await db.commit()
    except Exception:
        await db.rollback()
        if object_key:
            await cleanup_uncommitted_audio(db, storage, object_key)
        raise
    return document


async def run_transcription_job(
    db: AsyncSession, job: ListeningAudioJob, storage: StorageService
) -> ListeningAudioJob:
    job_id = job.id
    try:
        media = await db.get(MediaAsset, job.media_asset_id) if job.media_asset_id else None
        if not media or media.is_public or not job.created_by_user_id:
            raise AppException("Le fichier audio privé est indisponible.", "ASSET_UNAVAILABLE", 409)
        media_id, object_key, mime = media.id, media.storage_object_key, media.content_type
        request = job.request_payload
        await db.commit()
        content = await asyncio.to_thread(storage.download_file, object_key)
        if hashlib.sha256(content).hexdigest() != request["audio_sha256"]:
            raise AppException("Le fichier audio a changé.", "ASSET_UNAVAILABLE", 409)
        transcript = await asyncio.to_thread(transcribe_audio, content, mime, request["model"])
        row = await get_listening_stimulus(db, job.stimulus_id)
        await db.refresh(job, with_for_update=True)
        if job.status != "running":
            return job
        check_version(row, job.stimulus_version)
        media = await db.get(MediaAsset, media_id, populate_existing=True, with_for_update=True)
        if not media or media.is_public or job.media_asset_id != media.id:
            raise AppException("Le fichier audio privé est indisponible.", "ASSET_UNAVAILABLE", 409)
        actor_id = job.created_by_user_id
        if actor_id is None:
            raise AppException("Le demandeur est indisponible.", "AUDIO_ACTOR_UNAVAILABLE", 409)

        job.completed_at = datetime.datetime.now(datetime.UTC)
        asset_id = f"UPLOADED:AUDIO:{job.id}"
        await register_listening_asset(db, media, asset_id, actor_id, job=job)
        metadata = {
            **(row.source_metadata or {}),
            "listening_audio": {
                "job_id": str(job.id),
                "media_asset_id": str(media.id),
                "origin": "upload",
                "review_status": "PENDING",
            },
            "listening_transcription": {
                "provider": "Google",
                "model": job.request_payload["model"],
                "prompt_version": TRANSCRIPTION_PROMPT_VERSION,
                "source_sha256": job.request_payload["audio_sha256"],
                "review_status": "PENDING",
            },
        }
        document = await BankContentService.revise_stimulus(
            db,
            row.id,
            StimulusPatch(
                expected_version=row.version,
                content_type="AUDIO",
                content_text=None,
                content_blocks=[
                    AudioBlock.model_validate(
                        {
                            "block_id": "LISTENING_AUDIO",
                            "type": "audio",
                            "audience": "CANDIDATE",
                            "asset": {"id": asset_id, "revision": 1},
                            "segment": None,
                        }
                    ),
                    transcript_block(TranscriptContent(transcript=transcript), "TRANSCRIPT"),
                ],
                student_presentation=None,
                source_metadata=metadata,
            ),
            actor_id,
        )
        await sync_draft_questions(db, document, actor_id)
        job.status = "succeeded"
        await db.commit()
    except Exception as exc:  # noqa: BLE001 -- persist only sanitized provider and storage errors
        await db.rollback()
        await db.refresh(job, with_for_update=True)
        if job.status == "running":
            job.status = "failed"
            job.completed_at = datetime.datetime.now(datetime.UTC)
            if isinstance(exc, AppException) and exc.code in {
                "ASSET_UNAVAILABLE",
                "INVALID_TRANSCRIPTION_RESULT",
                "TRANSCRIPTION_UNAVAILABLE",
                "CONCURRENT_MODIFICATION_CONFLICT",
            }:
                job.error_message = exc.message
            else:
                logger.warning(
                    "listening_transcription_failed",
                    job_id=str(job_id),
                    error_type=type(exc).__name__,
                )
                job.error_message = (
                    "La transcription a échoué. Vérifiez le fichier et la disponibilité de Gemini, "
                    "puis relancez la tâche."
                )
            await db.commit()
    return job
