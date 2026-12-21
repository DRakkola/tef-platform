"""Public router for the anonymous adaptive diagnostic.

Guests receive an HttpOnly ``guest_session`` cookie plus a double-submit
``csrf_token`` cookie. Every attempt is owned by either that session or the
authenticated user; scores and corrections stay locked behind an account.
"""

from __future__ import annotations

import datetime
import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.rate_limit import check_rate_limit
from app.core.security import generate_secure_token
from app.core.storage import StorageService, get_storage
from app.modules.admin.bank_asset_service import resolve_document_assets, resolve_stimulus_assets
from app.modules.assessments.bank_schemas import ResolvedBankAssetList
from app.modules.assessments.dependencies import (
    GUEST_SESSION_COOKIE,
    AssessmentActor,
    get_assessment_actor,
    get_optional_assessment_actor,
)
from app.modules.assessments.diagnostic_policy import RESUME_HOURS, entry_state
from app.modules.assessments.diagnostic_service import listening_bank_ready
from app.modules.assessments.enums import AttemptStatus
from app.modules.assessments.models import Attempt, AttemptDeliveredItem, GuestSession, Question
from app.modules.assessments.schemas import (
    AdaptiveDiagnosticConfig,
    AttemptAnswerStudentResponse,
    AttemptDetailResponse,
    AttemptResultsResponse,
    AttemptStateResponse,
    DiagnosticNextResponse,
    DiagnosticStartRequest,
    GuestClaimResponse,
    GuestDiagnosticCompletionResponse,
    GuestDiagnosticOverviewResponse,
    GuestSessionResponse,
    PutAnswerRequest,
)
from app.modules.assessments.service import AssessmentService
from app.modules.auth.dependencies import get_current_user, verify_csrf_if_cookie
from app.modules.users.models import User

router = APIRouter(prefix="/guest", tags=["guest-diagnostic"])

CSRF_COOKIE = "csrf_token"


def _as_utc(value: datetime.datetime) -> datetime.datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=datetime.UTC)
    return value


def _remaining_seconds(attempt: Attempt) -> int:
    now = datetime.datetime.now(datetime.UTC)
    expires_at = _as_utc(attempt.expires_at) if attempt.expires_at else None
    if expires_at and expires_at > now:
        return int((expires_at - now).total_seconds())
    return 0


def _attempt_detail(attempt: Attempt) -> AttemptDetailResponse:
    return AttemptDetailResponse(
        id=attempt.id,
        assessment_id=attempt.assessment_id,
        assessment_version_id=attempt.assessment_version_id,
        user_id=attempt.user_id,
        student_id=attempt.user_id,
        status=attempt.status,
        started_at=_as_utc(attempt.started_at) if attempt.started_at else None,
        expires_at=_as_utc(attempt.expires_at) if attempt.expires_at else None,
        submitted_at=_as_utc(attempt.submitted_at) if attempt.submitted_at else None,
        remaining_seconds=_remaining_seconds(attempt),
        answers=[AttemptAnswerStudentResponse.model_validate(a) for a in attempt.answers],
    )


def _set_guest_cookies(response: Response, guest_session: GuestSession) -> None:
    max_age = settings.GUEST_SESSION_TTL_HOURS * 3600
    response.set_cookie(
        key=GUEST_SESSION_COOKIE,
        value=str(guest_session.id),
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.COOKIE_SAMESITE,
        domain=settings.COOKIE_DOMAIN,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE,
        value=generate_secure_token(32),
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.COOKIE_SAMESITE,
        domain=settings.COOKIE_DOMAIN,
        path="/",
    )


async def _reusable_guest_session(request: Request, db: AsyncSession) -> GuestSession | None:
    raw_session_id = request.cookies.get(GUEST_SESSION_COOKIE)
    if not raw_session_id:
        return None
    try:
        guest_session_id = uuid.UUID(raw_session_id)
    except ValueError:
        return None
    guest_session = await db.get(GuestSession, guest_session_id)
    if guest_session is None:
        return None
    if _as_utc(guest_session.expires_at) <= datetime.datetime.now(datetime.UTC):
        return None
    return guest_session


def _clear_guest_cookies(response: Response) -> None:
    """Retire the guest identity after a successful claim.

    The ``guest_session`` cookie is removed so the server no longer treats the
    claimed attempt as guest-owned. The shared ``csrf_token`` cookie is rotated
    (not blindly deleted) because the account cookie-auth flow reuses the same
    name; rotating invalidates the guest double-submit pairing without stripping
    CSRF protection from the authenticated session. The transferred attempt
    stays reachable through the account cookies.
    """
    response.delete_cookie(key=GUEST_SESSION_COOKIE, path="/", domain=settings.COOKIE_DOMAIN)
    response.set_cookie(
        key=CSRF_COOKIE,
        value=generate_secure_token(32),
        max_age=settings.GUEST_SESSION_TTL_HOURS * 3600,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.COOKIE_SAMESITE,
        domain=settings.COOKIE_DOMAIN,
        path="/",
    )


@router.post(
    "/claim",
    response_model=GuestClaimResponse,
    summary="Link the current guest diagnostic to the authenticated account",
)
async def claim_guest_diagnostic(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GuestClaimResponse:
    """Transfer the validated guest session's diagnostic attempt to the account.

    Ownership is derived from the HttpOnly guest cookie only; the request carries
    no attempt id or user id. Safe to call repeatedly after login, signup, or a
    page refresh: with no guest session or no eligible attempt it is a no-op that
    never fails an otherwise successful authentication.
    """
    await verify_csrf_if_cookie(request)
    await check_rate_limit(request, key_prefix="guest_session")

    raw_session_id = request.cookies.get(GUEST_SESSION_COOKIE)
    guest_session_id: uuid.UUID | None = None
    if raw_session_id:
        try:
            guest_session_id = uuid.UUID(raw_session_id)
        except ValueError:
            guest_session_id = None

    if guest_session_id is None:
        return GuestClaimResponse(claimed=False, outcome="no_guest_session")

    try:
        result = await AssessmentService.claim_guest_attempts(
            db=db,
            user_id=current_user.id,
            guest_session_id=guest_session_id,
        )
    except AppException as exc:
        if exc.code in ("GUEST_SESSION_INVALID", "GUEST_SESSION_EXPIRED"):
            _clear_guest_cookies(response)
            return GuestClaimResponse(
                claimed=False,
                outcome="guest_session_expired",
                guest_session_cleared=True,
            )
        raise

    _clear_guest_cookies(response)
    return GuestClaimResponse(
        claimed=result["claimed"],
        outcome=result["outcome"],
        attempt_id=result["attempt_id"],
        status=result["status"],
        resumable=result["resumable"],
        has_results=result["has_results"],
        guest_session_cleared=True,
    )


@router.post(
    "/session",
    response_model=GuestSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Bootstrap or renew an anonymous guest session",
)
async def create_guest_session(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> GuestSessionResponse:
    """Issue an HttpOnly guest cookie plus a readable CSRF cookie.

    Idempotent while the existing session is still valid so a page refresh never
    abandons an in-flight diagnostic; expired or forged cookies are replaced.
    """
    await check_rate_limit(request, key_prefix="guest_session")

    guest_session = await _reusable_guest_session(request, db)
    if guest_session is not None:
        response.status_code = status.HTTP_200_OK
    else:
        now = datetime.datetime.now(datetime.UTC)
        guest_session = GuestSession(
            expires_at=now + datetime.timedelta(hours=settings.GUEST_SESSION_TTL_HOURS)
        )
        db.add(guest_session)
        await db.flush()

    _set_guest_cookies(response, guest_session)
    return GuestSessionResponse(expires_at=guest_session.expires_at)


@router.get(
    "/diagnostic",
    response_model=GuestDiagnosticOverviewResponse,
    summary="Describe the public adaptive diagnostic",
)
async def get_public_diagnostic(
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: AssessmentActor = Depends(get_optional_assessment_actor),
) -> GuestDiagnosticOverviewResponse:
    """Resolve the published diagnostic without requiring a session."""
    await check_rate_limit(request, key_prefix="guest_diagnostic")
    assessment = await AssessmentService.get_published_diagnostic(db)
    config = AdaptiveDiagnosticConfig.from_assessment(assessment.adaptive_config)
    state = await entry_state(db, assessment_id=assessment.id, **actor.owner_kwargs())
    return GuestDiagnosticOverviewResponse(
        assessment_id=assessment.id,
        title=assessment.title,
        description=assessment.description,
        duration_seconds=RESUME_HOURS * 3600,
        estimated_completion_time_minutes=config.max_items,
        combined_estimated_minutes=config.max_items * 3,
        listening_available=await listening_bank_ready(db, config),
        min_items=config.min_items,
        max_items=config.max_items,
        resume_window_hours=RESUME_HOURS,
        **state,
    )


@router.post(
    "/diagnostic/attempts",
    response_model=AttemptDetailResponse,
    summary="Start or resume the public diagnostic attempt",
)
async def start_public_diagnostic(
    request: Request,
    response: Response,
    body: DiagnosticStartRequest | None = None,
    db: AsyncSession = Depends(get_db),
    actor: AssessmentActor = Depends(get_assessment_actor),
) -> AttemptDetailResponse:
    """Create the caller's single in-flight diagnostic attempt, or resume it."""
    await check_rate_limit(request, key_prefix="guest_diagnostic")
    assessment = await AssessmentService.get_published_diagnostic(db)
    attempt = await AssessmentService.create_attempt(
        db=db,
        assessment_id=assessment.id,
        diagnostic_format=body.format if body else "ce",
        user_id=actor.user_id,
        guest_session_id=actor.guest_session_id,
    )
    if actor.guest_session is not None and attempt.expires_at is not None:
        actor.guest_session.expires_at = max(
            _as_utc(actor.guest_session.expires_at), _as_utc(attempt.expires_at)
        )
        await db.flush()
        _set_guest_cookies(response, actor.guest_session)
    return _attempt_detail(attempt)


@router.get(
    "/diagnostic/attempts/{attempt_id}/questions/{question_id}/assets",
    response_model=ResolvedBankAssetList,
)
async def get_diagnostic_document_assets(
    attempt_id: uuid.UUID,
    question_id: uuid.UUID,
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    actor: AssessmentActor = Depends(get_assessment_actor),
    storage: StorageService = Depends(get_storage),
) -> ResolvedBankAssetList:
    """Sign only candidate assets belonging to an owned, delivered question."""
    await check_rate_limit(request, key_prefix="guest_diagnostic")
    await AssessmentService.get_attempt(
        db, attempt_id, current_user_id=actor.user_id, guest_session_id=actor.guest_session_id
    )
    delivered = (
        await db.execute(
            select(Question.stimulus_id, AttemptDeliveredItem.selection_meta)
            .join(AttemptDeliveredItem, AttemptDeliveredItem.question_id == Question.id)
            .where(AttemptDeliveredItem.attempt_id == attempt_id, Question.id == question_id)
        )
    ).first()
    if delivered is None:
        raise AppException(
            "Document indisponible pour cette question.", "DOCUMENT_NOT_DELIVERED", 404
        )
    stimulus_id, meta = delivered
    frozen_question = (meta or {}).get("question")
    if frozen_question and frozen_question.get("documents"):
        return await resolve_document_assets(db, storage, frozen_question, page, page_size)
    frozen_stimulus = (meta or {}).get("question", {}).get("stimulus")
    if frozen_stimulus:
        stimulus_id = uuid.UUID(frozen_stimulus["id"])
    if stimulus_id is None:
        raise AppException("Document indisponible.", "DOCUMENT_NOT_DELIVERED", 404)
    return await resolve_stimulus_assets(
        db, storage, stimulus_id, (meta or {}).get("stimulus_version"), page, page_size
    )


@router.get(
    "/diagnostic/attempts/{attempt_id}",
    response_model=AttemptStateResponse,
    summary="Get the server-authoritative state of a public diagnostic attempt",
)
async def get_public_diagnostic_state(
    attempt_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: AssessmentActor = Depends(get_assessment_actor),
) -> AttemptStateResponse:
    """Return timer, answered count, and saved answers for reconnect."""
    await check_rate_limit(request, key_prefix="guest_diagnostic")
    state = await AssessmentService.get_attempt_state(
        db=db,
        attempt_id=attempt_id,
        current_user_id=actor.user_id,
        is_admin=actor.is_admin,
        guest_session_id=actor.guest_session_id,
    )
    return AttemptStateResponse(**state)


@router.post(
    "/diagnostic/attempts/{attempt_id}/next",
    response_model=DiagnosticNextResponse,
    summary="Deliver the next adaptive diagnostic question",
)
async def next_public_diagnostic_question(
    attempt_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: AssessmentActor = Depends(get_assessment_actor),
) -> DiagnosticNextResponse:
    """Advance the adaptive engine; refresh-safe while a question is pending."""
    await check_rate_limit(request, key_prefix="guest_diagnostic")
    return await AssessmentService.diagnostic_next(
        db=db,
        attempt_id=attempt_id,
        current_user_id=actor.user_id,
        guest_session_id=actor.guest_session_id,
    )


@router.put(
    "/diagnostic/attempts/{attempt_id}/answers/{question_id}",
    response_model=AttemptAnswerStudentResponse,
    summary="Save an answer to a public diagnostic question",
)
async def answer_public_diagnostic_question(
    attempt_id: uuid.UUID,
    question_id: uuid.UUID,
    body: PutAnswerRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: AssessmentActor = Depends(get_assessment_actor),
) -> AttemptAnswerStudentResponse:
    """Persist an answer idempotently; correctness is never returned."""
    await check_rate_limit(request, key_prefix="guest_diagnostic")
    answer = await AssessmentService.submit_answer(
        db=db,
        attempt_id=attempt_id,
        current_user_id=actor.user_id,
        question_id=question_id,
        selected_option_id=body.selected_option_id,
        selected_option_ids=body.selected_option_ids,
        text_response=body.text_response,
        response_payload=body.response_payload,
        client_timestamp=body.client_timestamp,
        guest_session_id=actor.guest_session_id,
    )
    return AttemptAnswerStudentResponse.model_validate(answer)


@router.post(
    "/diagnostic/attempts/{attempt_id}/submit",
    response_model=GuestDiagnosticCompletionResponse,
    summary="Submit the public diagnostic for locked grading",
)
async def submit_public_diagnostic(
    attempt_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: AssessmentActor = Depends(get_assessment_actor),
) -> GuestDiagnosticCompletionResponse:
    """Grade server-side but return no score, corrections, or explanations."""
    await check_rate_limit(request, key_prefix="guest_diagnostic")
    attempt, score = await AssessmentService.submit_attempt(
        db=db,
        attempt_id=attempt_id,
        current_user_id=actor.user_id,
        guest_session_id=actor.guest_session_id,
    )
    results_locked = attempt.user_id is None
    return GuestDiagnosticCompletionResponse(
        attempt_id=attempt.id,
        status=attempt.status,
        submitted_at=attempt.submitted_at,
        completed=attempt.status == AttemptStatus.SUBMITTED and score.estimated_level is not None,
        results_locked=results_locked,
        results_require_account=results_locked,
    )


@router.get(
    "/diagnostic/attempts/{attempt_id}/results",
    response_model=AttemptResultsResponse,
    summary="Fetch locked public diagnostic results",
)
async def get_public_diagnostic_results(
    attempt_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: AssessmentActor = Depends(get_assessment_actor),
) -> AttemptResultsResponse:
    """Deny anonymous attempts; account-owned attempts follow normal ownership."""
    await check_rate_limit(request, key_prefix="guest_diagnostic")
    attempt = await AssessmentService.get_attempt(
        db=db,
        attempt_id=attempt_id,
        current_user_id=actor.user_id,
        is_admin=actor.is_admin,
        guest_session_id=actor.guest_session_id,
    )
    if attempt.user_id is None:
        raise AppException(
            message="Create an account to unlock your detailed results",
            code="RESULTS_REQUIRE_ACCOUNT",
            status_code=403,
        )
    last_delivery = await db.scalar(
        select(AttemptDeliveredItem)
        .where(AttemptDeliveredItem.attempt_id == attempt_id)
        .order_by(AttemptDeliveredItem.order_index.desc())
        .limit(1)
    )
    canonical_id = (
        (last_delivery.selection_meta or {}).get("canonical_result_id") if last_delivery else None
    )
    if canonical_id:
        attempt_id = uuid.UUID(canonical_id)
    results = await AssessmentService.get_attempt_results(
        db=db,
        attempt_id=attempt_id,
        current_user_id=actor.user_id,
        is_admin=actor.is_admin,
        guest_session_id=actor.guest_session_id,
    )
    return AttemptResultsResponse(**results)
