"""Admin-only transcript authoring and speech jobs."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.media_validation import MAX_FILE_SIZE_BYTES
from app.core.storage import StorageService, get_storage
from app.modules.admin import listening_service as service
from app.modules.admin.bank_service import BankContentService
from app.modules.admin.listening_models import ListeningAudioJob
from app.modules.admin.listening_provider import VOICE_DESIGN_MODELS
from app.modules.admin.listening_removal import prepare_removal, remove_transcript
from app.modules.admin.listening_schemas import (
    AudioGenerationRequest,
    AudioJobResponse,
    TranscriptCreate,
    TranscriptionSettings,
    TranscriptRemovalPreview,
    TranscriptRemovalRequest,
    TranscriptRemovalResult,
    TranscriptResponse,
    TranscriptWrite,
)
from app.modules.admin.listening_transcription import queue_transcription
from app.modules.admin.schemas import AdminStimulusCreate, AdminStimulusResponse
from app.modules.auth.dependencies import require_role, verify_csrf_if_cookie
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/admin/content", tags=["Listening Audio"])


class AudioAttachment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)


@router.get("/listening-transcription-settings", response_model=TranscriptionSettings)
async def get_transcription_settings(
    _: User = Depends(require_role(UserRole.ADMIN)),
) -> TranscriptionSettings:
    return TranscriptionSettings(
        available=bool(settings.GEMINI_API_KEY and settings.GEMINI_TRANSCRIPTION_MODEL.strip()),
        max_bytes=MAX_FILE_SIZE_BYTES,
    )


@router.post(
    "/listening-transcriptions",
    response_model=AudioJobResponse,
    status_code=202,
    dependencies=[Depends(verify_csrf_if_cookie)],
)
async def upload_transcription(
    title: Annotated[str, Form(min_length=1, max_length=255)],
    upload_id: Annotated[uuid.UUID, Form()],
    file: Annotated[UploadFile, File()],
    admin: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage),
) -> AudioJobResponse:
    title = title.strip()
    if not title:
        raise AppException("Donnez un titre au support d'écoute.", "EMPTY_TITLE", 422)
    job, created = await queue_transcription(
        db,
        storage,
        upload_id=upload_id,
        title=title,
        data=await file.read(MAX_FILE_SIZE_BYTES + 1),
        declared_type=file.content_type or "",
        filename=file.filename or "",
        actor_id=admin.id,
    )
    if created:
        await service.enqueue_audio_job(db, job)
    return AudioJobResponse.model_validate(job)


@router.post("/listening-transcripts", response_model=AdminStimulusResponse, status_code=201)
async def create_transcript(
    payload: TranscriptCreate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
):
    if not payload.title.strip():
        raise AppException("Renseignez le titre et le transcript.", "EMPTY_TRANSCRIPT", 422)
    row = await BankContentService.create_stimulus(
        db,
        AdminStimulusCreate(
            title=payload.title.strip(),
            modality="listening",
            content_type="AUDIO",
            content_blocks=[service.transcript_block(payload, "TRANSCRIPT")],
            source_metadata={"review_status": "PENDING"},
        ),
        admin.id,
    )
    return AdminStimulusResponse.model_validate(row)


@router.get("/stimuli/{stimulus_id}/transcript", response_model=TranscriptResponse)
async def get_transcript(
    stimulus_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_role(UserRole.ADMIN)),
):
    row = await service.get_listening_stimulus(db, stimulus_id)
    text, turns, supported = service.transcript_content(row)
    latest = await db.scalar(
        select(ListeningAudioJob.id)
        .where(ListeningAudioJob.stimulus_id == row.id)
        .order_by(ListeningAudioJob.updated_at.desc(), ListeningAudioJob.created_at.desc())
        .limit(1)
    )
    audio_metadata = (row.source_metadata or {}).get("listening_audio") or {}
    question_count, audio_asset_id = (await service.listening_list_details(db, [row]))[row.id]
    return TranscriptResponse(
        stimulus_id=row.id,
        version=row.version,
        transcript=text,
        turns=turns if supported else [],
        supported=supported,
        generation_available=bool(settings.GEMINI_API_KEY),
        profile_generation_available=settings.GEMINI_TTS_MODEL in VOICE_DESIGN_MODELS,
        model=settings.GEMINI_TTS_MODEL,
        latest_job_id=latest,
        uploaded_audio=service.has_uploaded_audio(row),
        attached_job_id=audio_metadata.get("job_id") if isinstance(audio_metadata, dict) else None,
        audio_media_asset_id=audio_asset_id,
        linked_question_count=question_count,
    )


@router.post(
    "/stimuli/{stimulus_id}/transcript/audio",
    response_model=AdminStimulusResponse,
    dependencies=[Depends(verify_csrf_if_cookie)],
)
async def upload_existing_transcript_audio(
    stimulus_id: uuid.UUID,
    expected_version: Annotated[int, Form(ge=1)],
    upload_id: Annotated[uuid.UUID, Form()],
    file: Annotated[UploadFile, File()],
    admin: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage),
) -> AdminStimulusResponse:
    return AdminStimulusResponse.model_validate(
        await service.upload_transcript_audio(
            db,
            storage,
            stimulus_id,
            expected_version,
            upload_id,
            await file.read(MAX_FILE_SIZE_BYTES + 1),
            file.content_type or "",
            file.filename or "",
            admin.id,
        )
    )


@router.get("/stimuli/{stimulus_id}/transcript/removal", response_model=TranscriptRemovalPreview)
async def get_transcript_removal(
    stimulus_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_role(UserRole.ADMIN)),
) -> TranscriptRemovalPreview:
    return (await prepare_removal(db, stimulus_id)).preview


@router.delete(
    "/stimuli/{stimulus_id}/transcript",
    response_model=TranscriptRemovalResult,
    dependencies=[Depends(verify_csrf_if_cookie)],
)
async def delete_transcript(
    stimulus_id: uuid.UUID,
    payload: TranscriptRemovalRequest,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
    storage: StorageService = Depends(get_storage),
) -> TranscriptRemovalResult:
    return await remove_transcript(db, storage, stimulus_id, payload.token, admin.id)


@router.put("/stimuli/{stimulus_id}/transcript", response_model=AdminStimulusResponse)
async def update_transcript(
    stimulus_id: uuid.UUID,
    payload: TranscriptWrite,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
):
    return AdminStimulusResponse.model_validate(
        await service.save_transcript(db, stimulus_id, payload, admin.id)
    )


@router.post("/stimuli/{stimulus_id}/audio-jobs", response_model=AudioJobResponse, status_code=202)
async def generate_audio(
    stimulus_id: uuid.UUID,
    payload: AudioGenerationRequest,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
):
    job, created = await service.queue_audio(db, stimulus_id, payload, admin.id)
    if created:
        await service.enqueue_audio_job(db, job)
    return AudioJobResponse.model_validate(job)


@router.get("/listening-audio-jobs/{job_id}", response_model=AudioJobResponse)
async def get_audio_job(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_role(UserRole.ADMIN)),
):
    return AudioJobResponse.model_validate(await service.get_audio_job(db, job_id))


@router.post(
    "/stimuli/{stimulus_id}/audio-jobs/{job_id}/attach", response_model=AdminStimulusResponse
)
async def attach_audio(
    stimulus_id: uuid.UUID,
    job_id: uuid.UUID,
    payload: AudioAttachment,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
):
    return AdminStimulusResponse.model_validate(
        await service.attach_audio(db, stimulus_id, job_id, payload.expected_version, admin.id)
    )
