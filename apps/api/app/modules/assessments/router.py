"""FastAPI router for assessments, student attempts, and scoring."""

import datetime
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.storage import StorageService, get_storage
from app.modules.admin.bank_asset_service import resolve_document_assets
from app.modules.assessments.bank_schemas import ResolvedBankAssetList
from app.modules.assessments.enums import AssessmentType
from app.modules.assessments.models import AssessmentSection, AssessmentSectionQuestion
from app.modules.assessments.schemas import (
    ActiveAttemptResponse,
    AnswerSubmitRequest,
    AssessmentDetailResponse,
    AssessmentListItemResponse,
    AssessmentRecommendationResponse,
    AttemptAnswerStudentResponse,
    AttemptDetailResponse,
    AttemptHistoryItemResponse,
    AttemptNavigationRequest,
    AttemptResultsResponse,
    AttemptStateResponse,
    DiagnosticNextResponse,
    PaginatedAssessmentsResponse,
    PutAnswerRequest,
)
from app.modules.assessments.service import AssessmentService
from app.modules.auth.dependencies import get_current_user
from app.modules.learning.journey_schemas import AssessmentConfirmation, SimulationQuote
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="", tags=["assessments"])


@router.get(
    "/attempts/{attempt_id}/questions/{question_id}/assets", response_model=ResolvedBankAssetList
)
async def question_assets(
    attempt_id: uuid.UUID,
    question_id: uuid.UUID,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    storage: StorageService = Depends(get_storage),
):
    attempt = await AssessmentService.get_attempt(db, attempt_id, current_user_id=current_user.id)
    record = await db.scalar(
        select(AssessmentSectionQuestion.question_id)
        .join(
            AssessmentSection,
            AssessmentSection.id == AssessmentSectionQuestion.assessment_section_id,
        )
        .where(
            AssessmentSection.assessment_id == attempt.assessment_id,
            AssessmentSectionQuestion.question_id == question_id,
        )
        .limit(1)
    )
    if attempt.form_snapshot:
        from .models import Assessment
        from .publication_views import fixed_pins, section_views

        if question_id not in await fixed_pins(db, attempt):
            raise AppException(
                "Question absente de cette tentative.", "QUESTION_NOT_DELIVERED", 404
            )
        sections = await section_views(
            db, await db.get(Assessment, attempt.assessment_id), student=True, attempt=attempt
        )
        selected = next(q for section in sections for q in section.questions if q.id == question_id)
        return await resolve_document_assets(db, storage, selected, page, page_size)
    if record is None:
        raise AppException("Question absente de cette tentative.", "QUESTION_NOT_DELIVERED", 404)
    detail = await AssessmentService.get_assessment_for_taking(
        db, attempt.assessment_id, current_user.id
    )
    question = next(
        q for section in detail.sections for q in section.questions if q.id == question_id
    )
    return await resolve_document_assets(db, storage, question, page, page_size)


@router.get(
    "/assessments",
    response_model=PaginatedAssessmentsResponse,
    summary="List published assessments",
)
async def list_assessments(
    assessment_type: AssessmentType | None = None,
    diagnostic: bool | None = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
    level: Literal["A1", "A2", "B1", "B2", "C1", "C2"] | None = None,
    duration: Literal["short", "medium", "long"] | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: AsyncSession = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> PaginatedAssessmentsResponse:
    """Retrieve available published assessments."""
    items, total = await AssessmentService.list_assessments(
        db=db,
        assessment_type=assessment_type,
        diagnostic=diagnostic,
        search=search,
        level=level,
        duration=duration,
        page=page,
        page_size=page_size,
    )
    return PaginatedAssessmentsResponse(
        items=[AssessmentListItemResponse.model_validate(it) for it in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/assessments/me/active-attempt",
    response_model=ActiveAttemptResponse | None,
    summary="Get current active attempt for authenticated student",
)
async def get_my_active_attempt(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ActiveAttemptResponse | None:
    """Retrieve ongoing active attempt for student with remaining time."""
    active = await AssessmentService.get_active_attempt_summary(db=db, user_id=current_user.id)
    if not active:
        return None
    return ActiveAttemptResponse(**active)


@router.get(
    "/assessments/me/history",
    response_model=list[AttemptHistoryItemResponse],
    summary="Get completed assessment history for student",
)
async def get_my_assessment_history(
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=1000000)] = 0,
    assessment_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[AttemptHistoryItemResponse]:
    """Retrieve chronological completed and expired assessment attempts."""
    history = await AssessmentService.get_assessment_history(
        db=db,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
        assessment_id=assessment_id,
    )
    return [AttemptHistoryItemResponse(**h) for h in history]


@router.get(
    "/assessments/me/recommendation",
    response_model=AssessmentRecommendationResponse | None,
    summary="Get personalized assessment recommendation for student",
)
async def get_my_assessment_recommendation(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AssessmentRecommendationResponse | None:
    """Retrieve prioritized assessment recommendation based on student goals and history."""
    rec = await AssessmentService.get_recommended_assessment(db=db, user_id=current_user.id)
    if not rec:
        return None
    return AssessmentRecommendationResponse(**rec)


@router.get(
    "/assessments/{assessment_id}",
    response_model=AssessmentDetailResponse,
    summary="Get assessment details and questions for taking",
)
async def get_assessment(
    assessment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> AssessmentDetailResponse:
    """Retrieve assessment questions and sections. Correct answers are omitted."""
    assessment = await AssessmentService.get_assessment_for_taking(
        db=db,
        assessment_id=assessment_id,
        current_user_id=_current_user.id,
    )
    return AssessmentDetailResponse.model_validate(assessment)


@router.post(
    "/assessments/{assessment_id}/attempts",
    response_model=AttemptDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start an assessment attempt",
)
async def start_attempt(
    assessment_id: uuid.UUID,
    body: AssessmentConfirmation | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttemptDetailResponse:
    """Initialize or resume an exam attempt with server-controlled start and expiration timestamps."""
    if body is not None:
        from app.modules.learning.journey_service import JourneyService
        from app.modules.learning.simulations import assessment_quote

        await JourneyService.lock_user(db, current_user.id)
        quote = await assessment_quote(db, current_user, assessment_id)
        if not quote["allowed"] or quote["quote_key"] != body.quote_key:
            raise AppException(
                "L’accès a changé. Vérifiez les conditions avant de démarrer.",
                "SIMULATION_QUOTE_CHANGED",
                409,
            )
    attempt = await AssessmentService.create_attempt(
        db=db,
        assessment_id=assessment_id,
        user_id=current_user.id,
    )
    now = datetime.datetime.now(datetime.UTC)
    remaining = 0
    exp = (
        attempt.expires_at
        if (attempt.expires_at and attempt.expires_at.tzinfo)
        else (attempt.expires_at.replace(tzinfo=datetime.UTC) if attempt.expires_at else None)
    )
    if exp and exp > now:
        remaining = int((exp - now).total_seconds())

    return AttemptDetailResponse(
        id=attempt.id,
        assessment_id=attempt.assessment_id,
        assessment_version_id=attempt.assessment_version_id,
        user_id=attempt.user_id,
        student_id=attempt.user_id,
        status=attempt.status,
        started_at=attempt.started_at,
        expires_at=exp,
        submitted_at=attempt.submitted_at,
        remaining_seconds=remaining,
        answers=[AttemptAnswerStudentResponse.model_validate(a) for a in attempt.answers],
    )


@router.get("/assessments/{assessment_id}/access", response_model=SimulationQuote)
async def get_assessment_access(
    assessment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.modules.learning.simulations import assessment_quote

    return await assessment_quote(db, current_user, assessment_id)


@router.get(
    "/attempts/{attempt_id}",
    response_model=AttemptDetailResponse,
    summary="Get current attempt progress and remaining time",
)
async def get_attempt(
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttemptDetailResponse:
    """Retrieve attempt status, previous answers, and server-side remaining time."""
    is_admin = current_user.role == UserRole.ADMIN
    attempt = await AssessmentService.get_attempt(
        db=db,
        attempt_id=attempt_id,
        current_user_id=current_user.id,
        is_admin=is_admin,
    )
    now = datetime.datetime.now(datetime.UTC)
    remaining = 0
    exp = (
        attempt.expires_at
        if (attempt.expires_at and attempt.expires_at.tzinfo)
        else (attempt.expires_at.replace(tzinfo=datetime.UTC) if attempt.expires_at else None)
    )
    if exp and exp > now:
        remaining = int((exp - now).total_seconds())

    return AttemptDetailResponse(
        id=attempt.id,
        assessment_id=attempt.assessment_id,
        assessment_version_id=attempt.assessment_version_id,
        user_id=attempt.user_id,
        student_id=attempt.user_id,
        status=attempt.status,
        started_at=attempt.started_at,
        expires_at=exp,
        submitted_at=attempt.submitted_at,
        remaining_seconds=remaining,
        answers=[AttemptAnswerStudentResponse.model_validate(a) for a in attempt.answers],
    )


@router.get(
    "/attempts/{attempt_id}/state",
    response_model=AttemptStateResponse,
    summary="Get authoritative attempt sync state, timer, and answers",
)
async def get_attempt_state(
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttemptStateResponse:
    """Retrieve authoritative attempt synchronization state for taking, reconnecting, and autosave."""
    is_admin = current_user.role == UserRole.ADMIN
    state = await AssessmentService.get_attempt_state(
        db=db,
        attempt_id=attempt_id,
        current_user_id=current_user.id,
        is_admin=is_admin,
    )
    return AttemptStateResponse(**state)


@router.post("/attempts/{attempt_id}/navigation", status_code=204)
async def navigate_attempt(
    attempt_id: uuid.UUID,
    body: AttemptNavigationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    await AssessmentService.navigate_attempt(db, attempt_id, current_user.id, body.question_index)


@router.post(
    "/attempts/{attempt_id}/diagnostic/next",
    response_model=DiagnosticNextResponse,
    summary="Deliver the next adaptive diagnostic question",
)
async def diagnostic_next(
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DiagnosticNextResponse:
    """Advance the adaptive diagnostic: resume a pending item, serve the next one, or finish.

    Idempotent while a delivered question is still unanswered (refresh-safe).
    """
    return await AssessmentService.diagnostic_next(
        db=db,
        attempt_id=attempt_id,
        current_user_id=current_user.id,
    )


@router.put(
    "/attempts/{attempt_id}/answers/{question_id}",
    response_model=AttemptAnswerStudentResponse,
    summary="Idempotently save or update an answer for a specific question",
)
async def put_answer(
    attempt_id: uuid.UUID,
    question_id: uuid.UUID,
    body: PutAnswerRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttemptAnswerStudentResponse:
    """Save or update an answer to a question within an active attempt with stale write protection."""
    answer = await AssessmentService.submit_answer(
        db=db,
        attempt_id=attempt_id,
        current_user_id=current_user.id,
        question_id=question_id,
        selected_option_id=body.selected_option_id,
        selected_option_ids=body.selected_option_ids,
        text_response=body.text_response,
        response_payload=body.response_payload,
        client_timestamp=body.client_timestamp,
    )
    return AttemptAnswerStudentResponse.model_validate(answer)


@router.post(
    "/attempts/{attempt_id}/answers",
    response_model=AttemptAnswerStudentResponse,
    summary="Submit or update an answer for an attempt question",
)
async def submit_answer(
    attempt_id: uuid.UUID,
    body: AnswerSubmitRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttemptAnswerStudentResponse:
    """Idempotently save or update an answer to a question within an active attempt."""
    answer = await AssessmentService.submit_answer(
        db=db,
        attempt_id=attempt_id,
        current_user_id=current_user.id,
        question_id=body.question_id,
        selected_option_id=body.selected_option_id,
        selected_option_ids=body.selected_option_ids,
        text_response=body.text_response,
        response_payload=body.response_payload,
        client_timestamp=body.client_timestamp,
    )
    return AttemptAnswerStudentResponse.model_validate(answer)


@router.post(
    "/attempts/{attempt_id}/submit",
    response_model=AttemptResultsResponse,
    summary="Submit attempt for final grading",
)
async def submit_attempt(
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttemptResultsResponse:
    """Lock attempt, grade all answers using the isolated scoring engine, and return results."""
    await AssessmentService.submit_attempt(
        db=db,
        attempt_id=attempt_id,
        current_user_id=current_user.id,
    )
    # Return full results view
    results = await AssessmentService.get_attempt_results(
        db=db,
        attempt_id=attempt_id,
        current_user_id=current_user.id,
        is_admin=(current_user.role == UserRole.ADMIN),
    )
    return AttemptResultsResponse(**results)


@router.get(
    "/attempts/{attempt_id}/results",
    response_model=AttemptResultsResponse,
    summary="Get detailed attempt results and explanations",
)
async def get_attempt_results(
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AttemptResultsResponse:
    """View full score breakdown, correct answers, and explanations for a completed attempt."""
    is_admin = current_user.role == UserRole.ADMIN
    results = await AssessmentService.get_attempt_results(
        db=db,
        attempt_id=attempt_id,
        current_user_id=current_user.id,
        is_admin=is_admin,
    )
    return AttemptResultsResponse(**results)
