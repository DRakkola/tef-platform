"""Admin monitoring and controls for durable background AI jobs."""

import datetime
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import (
    DateTime,
    String,
    and_,
    case,
    cast,
    func,
    literal,
    null,
    or_,
    select,
    union_all,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.modules.admin import listening_service
from app.modules.admin.ai_question_service import AIQuestionGenerationService
from app.modules.admin.listening_models import ListeningAudioJob
from app.modules.admin.models import AIGenerationJob
from app.modules.admin.service import AuditService
from app.modules.assessments.models import Stimulus
from app.modules.auth.dependencies import require_role, verify_csrf_if_cookie
from app.modules.learning.journey_models import ProductionFeedbackJob
from app.modules.speaking.enums import SpeakingExamState
from app.modules.speaking.models import SpeakingExam
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/admin/ai-jobs", tags=["Admin AI Jobs"])
JobKind = Literal["listening_audio", "question_generation", "writing_feedback", "speaking_feedback"]
JobStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]
ManagedJobKind = Literal["listening_audio", "question_generation"]
Admin = Annotated[User, Depends(require_role(UserRole.ADMIN))]
DB = Annotated[AsyncSession, Depends(get_db)]


class JobSummary(BaseModel):
    id: uuid.UUID
    kind: JobKind
    title: str
    status: JobStatus
    target_id: uuid.UUID
    created_at: datetime.datetime
    updated_at: datetime.datetime
    started_at: datetime.datetime | None
    completed_at: datetime.datetime | None
    error: str | None
    can_cancel: bool
    can_retry: bool


class JobPage(BaseModel):
    items: list[JobSummary]
    total: int
    page: int
    page_size: int


class JobActionResult(BaseModel):
    id: uuid.UUID
    status: JobStatus
    error_message: str | None = None


def _question_retryable(job: type[AIGenerationJob]):
    return or_(
        job.status.in_(("failed", "cancelled")),
        and_(job.status == "queued", job.celery_task_id.is_(None), job.error_message.is_not(None)),
    )


@router.get("", response_model=JobPage)
async def list_jobs(
    db: DB,
    _: Admin,
    kind: JobKind | None = None,
    status: JobStatus | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 15,
) -> JobPage:
    audio = ListeningAudioJob
    question = AIGenerationJob
    feedback = ProductionFeedbackJob
    exam = SpeakingExam
    no_time = cast(null(), DateTime(timezone=True))
    audio_expired = and_(
        audio.status.in_(("queued", "running")),
        func.coalesce(audio.started_at, audio.updated_at)
        < datetime.datetime.now(datetime.UTC) - listening_service.AUDIO_JOB_TIMEOUT,
    )
    audio_status = case((audio_expired, "failed"), else_=audio.status)
    writing = feedback.feature == "ai_writing"
    sources = {
        "listening_audio": select(
            audio.id.label("id"),
            literal("listening_audio").label("kind"),
            Stimulus.title.label("title"),
            audio_status.label("status"),
            audio.stimulus_id.label("target_id"),
            audio.created_at.label("created_at"),
            audio.updated_at.label("updated_at"),
            audio.started_at.label("started_at"),
            audio.completed_at.label("completed_at"),
            case(
                (
                    audio_expired,
                    case(
                        (
                            audio.request_payload["operation"].as_string() == "transcription",
                            listening_service.TRANSCRIPTION_JOB_EXPIRED,
                        ),
                        else_=listening_service.AUDIO_JOB_EXPIRED,
                    ),
                ),
                else_=audio.error_message,
            ).label("error"),
            (audio_status == "queued").label("can_cancel"),
            and_(
                audio_status.in_(("failed", "cancelled")),
                Stimulus.version == audio.stimulus_version,
            ).label("can_retry"),
        ).join(Stimulus, Stimulus.id == audio.stimulus_id),
        "question_generation": select(
            question.id,
            literal("question_generation"),
            question.modality
            + " · "
            + question.target_cefr
            + " · "
            + cast(question.requested_count, String()),
            question.status,
            question.id,
            question.created_at,
            question.updated_at,
            question.started_at,
            question.completed_at,
            question.error_message,
            question.status == "queued",
            _question_retryable(question),
        ),
        "feedback": select(
            feedback.id,
            case((writing, "writing_feedback"), else_="speaking_feedback"),
            case((writing, "Correction écrite"), else_="Évaluation orale"),
            case(
                (feedback.status == "processing", "running"),
                (feedback.status == "completed", "succeeded"),
                else_=feedback.status,
            ),
            feedback.entity_id,
            feedback.created_at,
            feedback.updated_at,
            no_time,
            no_time,
            feedback.error_code,
            literal(False),
            literal(False),
        ).where(feedback.feature.in_(("ai_writing", "ai_speaking"))),
        "legacy_speaking": select(
            exam.id,
            literal("speaking_feedback"),
            literal("Évaluation orale"),
            case(
                (exam.status == SpeakingExamState.EVALUATED, "succeeded"),
                (exam.status == SpeakingExamState.EVALUATING, "running"),
                else_="failed",
            ),
            exam.id,
            exam.created_at,
            exam.updated_at,
            no_time,
            no_time,
            null(),
            literal(False),
            literal(False),
        ).where(
            exam.status.in_(
                (
                    SpeakingExamState.EVALUATING,
                    SpeakingExamState.EVALUATED,
                    SpeakingExamState.FAILED,
                )
            ),
            ~select(feedback.id)
            .where(
                feedback.feature == "ai_speaking",
                feedback.entity_id == exam.session_id,
                feedback.user_id == exam.student_id,
            )
            .exists(),
        ),
    }
    jobs = union_all(*sources.values()).subquery()
    query = select(jobs)
    if kind is not None:
        query = query.where(jobs.c.kind == kind)
    if status is not None:
        query = query.where(jobs.c.status == status)
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await db.execute(
        query.order_by(jobs.c.updated_at.desc(), jobs.c.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return JobPage(
        items=[JobSummary.model_validate(row) for row in rows.mappings()],
        total=total,
        page=page,
        page_size=page_size,
    )


async def _lock_question(
    db: AsyncSession, job_id: uuid.UUID, *, retry: bool = False
) -> AIGenerationJob:
    query = select(AIGenerationJob).where(AIGenerationJob.id == job_id)
    if retry:
        query = query.where(_question_retryable(AIGenerationJob))
    job = await db.scalar(query.with_for_update().execution_options(populate_existing=True))
    if job is None:
        if retry and (await db.get(AIGenerationJob, job_id)) is not None:
            raise AppException(
                "Cette génération ne peut pas être relancée.", "JOB_NOT_RETRYABLE", 409
            )
        raise AppException("Génération introuvable.", "NOT_FOUND", 404)
    return job


@router.post("/{kind}/{job_id}/cancel", dependencies=[Depends(verify_csrf_if_cookie)])
async def cancel_job(
    kind: ManagedJobKind, job_id: uuid.UUID, db: DB, admin: Admin
) -> JobActionResult:
    job = (
        await listening_service.get_audio_job(db, job_id)
        if kind == "listening_audio"
        else await _lock_question(db, job_id)
    )
    if job.status != "cancelled":
        if job.status != "queued":
            raise AppException(
                "Seules les tâches en attente peuvent être annulées.", "JOB_NOT_QUEUED", 409
            )
        job.status = "cancelled"
        job.completed_at = datetime.datetime.now(datetime.UTC)
        job.error_message = None
        await AuditService.log_event(db, admin.id, "update", kind, job.id, {"action": "cancel_job"})
    return JobActionResult(id=job.id, status="cancelled")


@router.post(
    "/{kind}/{job_id}/retry", status_code=202, dependencies=[Depends(verify_csrf_if_cookie)]
)
async def retry_job(
    kind: ManagedJobKind, job_id: uuid.UUID, db: DB, admin: Admin
) -> JobActionResult:
    job = (
        await listening_service.lock_audio_retry(db, job_id)
        if kind == "listening_audio"
        else await _lock_question(db, job_id, retry=True)
    )
    job.status = "queued"
    job.error_message = None
    job.started_at = None
    job.completed_at = None
    job.celery_task_id = None
    job.updated_at = datetime.datetime.now(datetime.UTC)
    await AuditService.log_event(db, admin.id, "update", kind, job.id, {"action": "retry_job"})
    if isinstance(job, ListeningAudioJob):
        job.created_by_user_id = job.created_by_user_id or admin.id
        await listening_service.enqueue_audio_job(db, job)
    else:
        await AIQuestionGenerationService.enqueue_generation_job(db, job)
    return JobActionResult.model_validate(job, from_attributes=True)
