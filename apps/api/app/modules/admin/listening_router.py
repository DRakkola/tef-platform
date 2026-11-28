"""Admin-only transcript authoring and speech jobs."""

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import AppException
from app.modules.admin import listening_service as service
from app.modules.admin.bank_service import BankContentService
from app.modules.admin.listening_models import ListeningAudioJob
from app.modules.admin.listening_schemas import (
    AudioGenerationRequest,
    AudioJobResponse,
    TranscriptResponse,
    TranscriptWrite,
)
from app.modules.admin.schemas import AdminStimulusCreate, AdminStimulusResponse
from app.modules.assessments.bank_schemas import DialogueBlock
from app.modules.assessments.models import Question
from app.modules.auth.dependencies import require_role
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/admin/content", tags=["Listening Audio"])


class TranscriptCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=255)
    transcript: str = Field(min_length=1, max_length=12_000)


class AudioAttachment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)


@router.post("/listening-transcripts", response_model=AdminStimulusResponse, status_code=201)
async def create_transcript(
    payload: TranscriptCreate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
):
    if not payload.title.strip() or not payload.transcript.strip():
        raise AppException("Renseignez le titre et le transcript.", "EMPTY_TRANSCRIPT", 422)
    row = await BankContentService.create_stimulus(
        db,
        AdminStimulusCreate(
            title=payload.title.strip(),
            modality="listening",
            content_type="AUDIO",
            content_blocks=[
                DialogueBlock.model_validate(
                    {
                        "block_id": "TRANSCRIPT",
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
            ],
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
    text, supported = service.transcript_text(row)
    latest = await db.scalar(
        select(ListeningAudioJob.id)
        .where(ListeningAudioJob.stimulus_id == row.id)
        .order_by(ListeningAudioJob.created_at.desc())
        .limit(1)
    )
    audio_metadata = (row.source_metadata or {}).get("listening_audio") or {}
    return TranscriptResponse(
        stimulus_id=row.id,
        version=row.version,
        transcript=text,
        supported=supported,
        generation_available=bool(settings.GEMINI_API_KEY),
        model=settings.GEMINI_TTS_MODEL,
        latest_job_id=latest,
        attached_job_id=audio_metadata.get("job_id") if isinstance(audio_metadata, dict) else None,
        linked_question_count=await db.scalar(
            select(func.count()).select_from(Question).where(Question.stimulus_id == row.id)
        )
        or 0,
    )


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
        await db.commit()  # The worker must see the durable row before dispatch.
        try:
            from app.workers.tasks import run_listening_audio_job_task

            task = run_listening_audio_job_task.delay(str(job.id))
        except Exception:  # noqa: BLE001 -- persist a sanitized broker failure
            job.status = "failed"
            job.error_message = (
                "Le service de génération est indisponible. Réessayez après son rétablissement."
            )
            await db.commit()
        else:
            # Dispatch succeeded: a later metadata write failure must not mark
            # an already running/completed worker job as a broker failure.
            job.celery_task_id = str(task.id)
            await db.commit()
            await db.refresh(job)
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
