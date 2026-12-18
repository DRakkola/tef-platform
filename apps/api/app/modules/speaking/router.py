import datetime
import uuid

import structlog
from fastapi import (
    APIRouter,
    Depends,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.storage import StorageService, get_storage
from app.modules.auth.dependencies import get_current_user
from app.modules.speaking.enums import (
    ExamSectionType,
    SpeakingSectionState,
    SpeakingSessionType,
)
from app.modules.speaking.exam_service import SpeakingExamService
from app.modules.speaking.models import (
    SpeakingExam,
    SpeakingSection,
    SpeakingSession,
    SpeakingTurn,
)
from app.modules.speaking.schemas import (
    SpeakingEvaluationResponse,
    SpeakingExamCreate,
    SpeakingExamListResponse,
    SpeakingExamResponse,
    SpeakingExamStateResponse,
    SpeakingParticipantResponse,
    SpeakingSectionResponse,
    SpeakingSessionCreate,
    SpeakingSessionDetailResponse,
    SpeakingSessionListResponse,
    SpeakingSessionResponse,
    SpeakingTurnAudioResponse,
    SpeakingTurnCreate,
    SpeakingTurnResponse,
    TeacherEvaluationCreate,
)
from app.modules.speaking.service import (
    SpeakingService,
    media_room_provider,
)
from app.modules.speaking.signaling import signaling_manager
from app.modules.users.models import User, UserRole

logger = structlog.get_logger("tef-api.speaking.router")

router = APIRouter(prefix="/speaking", tags=["Speaking"])


def _ensure_utc(dt: datetime.datetime | None) -> datetime.datetime | None:
    """Ensure datetime is timezone-aware in UTC (normalizes offset-naive SQLite datetimes)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.UTC)
    return dt


def _calculate_remaining_seconds(session: SpeakingSession) -> int | None:
    """Calculate remaining time for active session."""
    expires_at = _ensure_utc(session.expires_at)
    if session.starts_at and expires_at:
        now_utc = datetime.datetime.now(datetime.UTC)
        remaining = int((expires_at - now_utc).total_seconds())
        return max(0, remaining)
    return None


def _serialize_session(session: SpeakingSession) -> SpeakingSessionResponse:
    """Serialize session model to standard response."""
    return SpeakingSessionResponse(
        voice_mode=(session.exam.voice_plan or {}).get("mode") if session.exam else None,
        consent_given=bool(session.exam and session.exam.consent_at),
        can_replay=bool(
            session.exam
            and session.exam.replay_until
            and session.exam.replay_until.replace(tzinfo=datetime.UTC)
            > datetime.datetime.now(datetime.UTC)
        ),
        id=session.id,
        session_type=session.session_type,
        status=session.status,
        topic=session.topic,
        level=session.level,
        duration_minutes=session.duration_minutes,
        starts_at=session.starts_at,
        expires_at=session.expires_at,
        remaining_seconds=_calculate_remaining_seconds(session),
        room_id=session.room_id,
        exam_id=session.exam.id if session.exam is not None else None,
        participants=[SpeakingParticipantResponse.model_validate(p) for p in session.participants],
        created_at=session.created_at,
    )


def _serialize_exam(exam: SpeakingExam) -> SpeakingExamResponse:
    """Serialize SpeakingExam model with sections, timers, and turn counts."""
    now = datetime.datetime.now(datetime.UTC)
    sections_resp = []
    for s in exam.sections:
        s_resp = SpeakingSectionResponse.model_validate(s)
        s_resp.image_url = (exam.voice_plan or {}).get(s.section_type.value, {}).get("image")
        s_expires = _ensure_utc(s.expires_at)
        if s.status == SpeakingSectionState.ACTIVE and s_expires:
            delta = (s_expires - now).total_seconds()
            s_resp.remaining_seconds = max(0, int(delta))
        elif s.status == SpeakingSectionState.PENDING:
            s_resp.remaining_seconds = s.duration_seconds
        else:
            s_resp.remaining_seconds = 0
        s_resp.turns = [SpeakingTurnResponse.model_validate(t) for t in s.turns]
        sections_resp.append(s_resp)

    return SpeakingExamResponse(
        id=exam.id,
        student_id=exam.student_id,
        session_id=exam.session_id,
        status=exam.status,
        current_section_type=exam.current_section_type,
        topic=exam.topic,
        target_level=exam.target_level,
        total_duration_minutes=exam.total_duration_minutes,
        started_at=exam.started_at,
        completed_at=exam.completed_at,
        room_id=exam.session.room_id if exam.session else None,
        sections=sections_resp,
        evaluation=SpeakingEvaluationResponse.model_validate(exam.evaluation)
        if exam.evaluation
        else None,
        created_at=exam.created_at,
    )


@router.post(
    "/sessions",
    response_model=SpeakingSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new speaking session",
)
async def create_speaking_session(
    payload: SpeakingSessionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingSessionResponse:
    """Create a new AI or Teacher speaking session with default 25-minute duration."""
    session = await SpeakingService.create_session(db, current_user, payload)
    return _serialize_session(session)


@router.get(
    "/sessions",
    response_model=SpeakingSessionListResponse,
    summary="List user speaking sessions",
)
async def list_speaking_sessions(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingSessionListResponse:
    """Retrieve speaking sessions for the current authenticated user."""
    sessions, total = await SpeakingService.list_user_sessions(db, current_user, limit, offset)
    items = [_serialize_session(s) for s in sessions]
    return SpeakingSessionListResponse(items=items, total=total)


@router.get(
    "/sessions/{session_id}",
    response_model=SpeakingSessionDetailResponse,
    summary="Get speaking session detail and ICE candidates",
)
async def get_speaking_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingSessionDetailResponse:
    """Get session details, remaining seconds, participants, and WebRTC STUN/TURN servers."""
    session = await SpeakingService.get_session_by_id(db, session_id, current_user)
    base_response = _serialize_session(session)
    ice_servers = [s.model_dump() for s in media_room_provider.get_ice_servers()]

    eval_response = (
        SpeakingEvaluationResponse.model_validate(session.evaluation)
        if session.evaluation
        else None
    )

    return SpeakingSessionDetailResponse(
        **base_response.model_dump(),
        ice_servers=ice_servers,
        evaluation=eval_response,
    )


@router.post(
    "/sessions/{session_id}/start",
    response_model=SpeakingSessionResponse,
    summary="Start speaking session and activate server timer",
)
async def start_speaking_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingSessionResponse:
    """Activate speaking session. Server strictly owns starts_at and expires_at countdown."""
    session = await SpeakingService.start_session(db, session_id, current_user)
    return _serialize_session(session)


@router.post(
    "/sessions/{session_id}/complete",
    response_model=SpeakingSessionResponse,
    summary="Complete speaking session",
)
async def complete_speaking_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingSessionResponse:
    """Complete speaking session and trigger post-session evaluation."""
    session = await SpeakingService.complete_session(db, session_id, current_user)
    return _serialize_session(session)


@router.post(
    "/sessions/{session_id}/cancel",
    response_model=SpeakingSessionResponse,
    summary="Cancel speaking session",
)
async def cancel_speaking_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingSessionResponse:
    """Cancel scheduled speaking session."""
    session = await SpeakingService.cancel_session(db, session_id, current_user)
    return _serialize_session(session)


@router.get(
    "/sessions/{session_id}/evaluation",
    response_model=SpeakingEvaluationResponse,
    summary="Get speaking evaluation results",
)
async def get_speaking_evaluation(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingEvaluationResponse:
    """Retrieve structured post-session evaluation and skill diagnostics."""
    session = await SpeakingService.get_session_by_id(db, session_id, current_user)
    if not session.evaluation:
        raise AppException(
            message="No evaluation found for this speaking session yet",
            code="EVALUATION_NOT_FOUND",
            status_code=404,
        )
    return SpeakingEvaluationResponse.model_validate(session.evaluation)


@router.post(
    "/sessions/{session_id}/evaluation",
    response_model=SpeakingEvaluationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Teacher submits speaking evaluation",
)
async def submit_teacher_evaluation(
    session_id: uuid.UUID,
    payload: TeacherEvaluationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingEvaluationResponse:
    """Teacher submits structured evaluation for a speaking session."""
    evaluation = await SpeakingService.submit_teacher_evaluation(
        db=db,
        session_id=session_id,
        teacher_user=current_user,
        payload=payload,
    )
    return SpeakingEvaluationResponse.model_validate(evaluation)


# --- WebRTC WebSocket Signaling ---


@router.websocket("/ws/{room_id}")
async def speaking_webrtc_signaling_ws(
    websocket: WebSocket,
    room_id: str,
    token: str | None = Query(None, description="Bearer JWT access token for authentication"),
    db: AsyncSession = Depends(get_db),
) -> None:
    """WebSocket endpoint for WebRTC signaling (offer, answer, ICE candidates, room events).

    Human audio uses WebRTC. AI sessions use authenticated duplex WSS.
    """
    from .dialogue import valid_origin

    if not valid_origin(websocket):
        await websocket.close(1008)
        return
    auth_token = token or websocket.cookies.get("access_token")
    if not auth_token:
        auth_header = websocket.headers.get("authorization")
        if auth_header and auth_header.startswith("Bearer "):
            auth_token = auth_header.removeprefix("Bearer ").strip()
        elif "sec-websocket-protocol" in websocket.headers:
            protocols = [p.strip() for p in websocket.headers["sec-websocket-protocol"].split(",")]
            if len(protocols) >= 2 and protocols[0] == "token":
                auth_token = protocols[1]
            elif len(protocols) == 1:
                auth_token = protocols[0]

    if not auth_token:
        logger.warning("webrtc_ws_missing_credentials", room_id=room_id)
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        from app.modules.costs.policy import check_admission

        session, user, participant = await SpeakingService.authorize_room_connection(
            db=db,
            room_id=room_id,
            token=auth_token,
        )
        await check_admission(db, user)
    except AppException as exc:
        logger.warning(
            "webrtc_ws_auth_rejected",
            room_id=room_id,
            code=exc.code,
            message=exc.message,
        )
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    except Exception as exc:  # noqa: BLE001
        logger.error("webrtc_ws_error", room_id=room_id, error=str(exc))
        await websocket.close(code=status.WS_1011_INTERNAL_ERROR)
        return

    connection_id = f"conn_{uuid.uuid4().hex[:12]}"
    display_name = participant.display_name if participant else user.email

    await signaling_manager.connect(
        room_id=room_id,
        connection_id=connection_id,
        websocket=websocket,
        user_id=str(user.id),
        display_name=display_name,
    )

    try:
        if session.session_type == SpeakingSessionType.AI:
            from .dialogue import serve

            exam = await SpeakingExamService.get_exam_by_session_id(db, session.id, user_id=user.id)
            await serve(websocket, db, session, user, exam, connection_id)
            return
        await websocket.send_json(
            {
                "action": "connected",
                "connection_id": connection_id,
                "room_id": room_id,
                "session_id": str(session.id),
            }
        )
        while True:
            data = await websocket.receive_json()
            if not isinstance(data, dict) or data.get("action") not in (
                "offer",
                "answer",
                "ice_candidate",
                "ice-candidate",
                "join",
                "leave",
                "mute",
                "unmute",
                "ping",
            ):
                continue
            envelope = {
                "action": data["action"],
                "sender_id": connection_id,
                "data": data.get("data", {}),
            }
            if target := data.get("target_id"):
                await signaling_manager.send_to_peer(
                    room_id=room_id, target_connection_id=target, message=envelope
                )
            else:
                await signaling_manager.broadcast(
                    room_id=room_id, message=envelope, exclude_connection_id=connection_id
                )
    except WebSocketDisconnect:
        pass
    finally:
        await signaling_manager.disconnect(room_id=room_id, connection_id=connection_id)


# ---------------------------------------------------------------------------
# Structured TEF Speaking Exam Endpoints (Phase 2)
# ---------------------------------------------------------------------------
@router.post(
    "/exams",
    response_model=SpeakingExamResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new structured TEF Speaking Exam",
)
async def create_speaking_exam(
    payload: SpeakingExamCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingExamResponse:
    """Create a structured TEF Speaking Exam with Section A (10 min) and Section B (15 min)."""
    exam = await SpeakingExamService.create_exam(db, current_user.id, payload)
    return _serialize_exam(exam)


@router.get(
    "/exams",
    response_model=SpeakingExamListResponse,
    summary="List current student's speaking exams",
)
async def list_speaking_exams(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingExamListResponse:
    """List historical and active exams for current student."""
    items, total = await SpeakingExamService.list_student_exams(
        db, current_user.id, limit=limit, offset=offset
    )
    return SpeakingExamListResponse(
        items=[_serialize_exam(e) for e in items],
        total=total,
    )


@router.get(
    "/exams/{exam_id}",
    response_model=SpeakingExamResponse,
    summary="Get full Speaking Exam details with sections and turns",
)
async def get_speaking_exam(
    exam_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingExamResponse:
    """Retrieve full exam detail including sections, prompt tasks, and turns."""
    exam = await SpeakingExamService.get_exam(db, exam_id, current_user.id)
    return _serialize_exam(exam)


@router.get(
    "/exams/{exam_id}/state",
    response_model=SpeakingExamStateResponse,
    summary="Get authoritative real-time state and timer for exam",
)
async def get_speaking_exam_state(
    exam_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingExamStateResponse:
    """Get authoritative countdown timer, active section, and transition permission."""
    return await SpeakingExamService.get_exam_state(db, exam_id, current_user.id)


@router.post(
    "/exams/{exam_id}/start",
    response_model=SpeakingExamResponse,
    summary="Start the exam and activate Section A",
)
async def start_speaking_exam(
    exam_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingExamResponse:
    """Start Section A with server-authoritative 10-minute timer. Idempotent."""
    exam = await SpeakingExamService.start_exam(db, exam_id, current_user.id)
    return _serialize_exam(exam)


@router.post(
    "/exams/{exam_id}/sections/{section_type}/start",
    response_model=SpeakingExamResponse,
    summary="Start a specific section (e.g. Section B)",
)
async def start_speaking_section(
    exam_id: uuid.UUID,
    section_type: ExamSectionType,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingExamResponse:
    """Start Section B (15-minute timer) following Section A completion. Idempotent."""
    exam = await SpeakingExamService.start_section(db, exam_id, section_type, current_user.id)
    return _serialize_exam(exam)


@router.post(
    "/exams/{exam_id}/sections/{section_type}/complete",
    response_model=SpeakingExamResponse,
    summary="Complete a section",
)
async def complete_speaking_section(
    exam_id: uuid.UUID,
    section_type: ExamSectionType,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingExamResponse:
    """Complete active section. Section A -> Section B prep; Section B -> exam complete. Idempotent."""
    exam = await SpeakingExamService.complete_section(db, exam_id, section_type, current_user.id)
    return _serialize_exam(exam)


@router.get(
    "/exams/{exam_id}/sections/{section_type}/turns",
    response_model=list[SpeakingTurnResponse],
    summary="List recorded turns for a section",
)
async def list_speaking_section_turns(
    exam_id: uuid.UUID,
    section_type: ExamSectionType,
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SpeakingTurnResponse]:
    """Retrieve ordered turn history for a section."""
    turns = await SpeakingExamService.list_turns(
        db, exam_id, section_type, current_user.id, limit, offset
    )
    return [SpeakingTurnResponse.model_validate(t) for t in turns]


@router.post(
    "/exams/{exam_id}/sections/{section_type}/turns",
    response_model=SpeakingTurnResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a turn",
)
async def record_speaking_section_turn(
    exam_id: uuid.UUID,
    section_type: ExamSectionType,
    payload: SpeakingTurnCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SpeakingTurnResponse:
    """Idempotently record a turn under the given section."""
    exam = await SpeakingExamService.get_exam(db, exam_id, current_user.id)
    if exam.voice_plan:
        raise AppException("Les tours sont enregistrés par le serveur.", "VOICE_ONLY", 403)
    import re

    for key in (payload.audio_storage_key, payload.audio_key):
        if key and not re.fullmatch(
            rf"speaking/exams/{exam_id}/{section_type.value}/turn_[0-9]{{3,6}}_{payload.speaker.value}\.wav",
            key,
        ):
            raise AppException("Extrait non valide.", "INVALID_AUDIO", 422)
    turn = await SpeakingExamService.record_turn(
        db, exam_id, section_type, payload, current_user.id
    )
    return SpeakingTurnResponse.model_validate(turn)


@router.get(
    "/exams/{exam_id}/sections/{section_type}/turns/{turn_id}/audio",
    response_model=SpeakingTurnAudioResponse,
    summary="Get temporary presigned URL for turn audio evidence",
)
async def get_turn_audio_url(
    exam_id: uuid.UUID,
    section_type: ExamSectionType,
    turn_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage),
) -> SpeakingTurnAudioResponse:
    """Generate short-lived presigned URL for turn audio evidence.

    Verifies candidate ownership or teacher/admin authorization.
    """
    exam = await SpeakingExamService.get_exam(db, exam_id, current_user.id)
    if exam.voice_plan:
        raise AppException("Utilisez les extraits privés de la session.", "PRIVATE_CLIP", 403)
    if exam.student_id != current_user.id and current_user.role not in (
        UserRole.ADMIN,
        UserRole.TEACHER,
    ):
        raise AppException(
            message="You are not authorized to access this exam audio",
            code="FORBIDDEN",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    stmt = (
        select(SpeakingTurn)
        .join(SpeakingSection)
        .where(
            SpeakingTurn.id == turn_id,
            SpeakingSection.exam_id == exam_id,
            SpeakingSection.section_type == section_type,
        )
    )
    turn = (await db.execute(stmt)).scalar_one_or_none()
    if not turn:
        raise AppException(
            message=f"Turn {turn_id} not found in {section_type.value}",
            code="NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if not turn.audio_storage_key:
        raise AppException(
            message="No audio recording available for this turn",
            code="NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    presigned_url = storage.generate_presigned_url(
        object_key=turn.audio_storage_key,
        expiration_seconds=3600,
    )
    return SpeakingTurnAudioResponse(
        audio_url=presigned_url,
        expires_in=3600,
        audio_storage_key=turn.audio_storage_key,
    )
