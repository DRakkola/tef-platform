"""Speaking session service managing timers, state transitions, room authorization, and evaluations."""

import datetime
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.core.security import decode_access_token, is_token_revoked
from app.modules.speaking.enums import (
    SpeakingEvaluatorType,
    SpeakingParticipantRole,
    SpeakingSessionState,
    SpeakingSessionType,
)
from app.modules.speaking.models import (
    SpeakingEvaluation,
    SpeakingParticipant,
    SpeakingSession,
)
from app.modules.speaking.providers.gemini_live import GeminiSpeakingEvaluator
from app.modules.speaking.providers.mock import MockMediaRoomProvider
from app.modules.speaking.schemas import SpeakingSessionCreate, TeacherEvaluationCreate
from app.modules.teachers.models import TeacherBooking
from app.modules.users.models import User, UserRole

media_room_provider = MockMediaRoomProvider()
speaking_evaluator = GeminiSpeakingEvaluator()


def _ensure_utc(dt: datetime.datetime | None) -> datetime.datetime | None:
    """Ensure datetime is timezone-aware in UTC (normalizes offset-naive SQLite datetimes)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.UTC)
    return dt


class SpeakingService:
    """Business logic for speaking sessions, room authorization, and scoring."""

    @staticmethod
    async def create_session(
        db: AsyncSession,
        user: User,
        payload: SpeakingSessionCreate,
    ) -> SpeakingSession:
        """Create a new speaking session with participants and server room allocation."""
        from app.modules.billing.learning_access import LearningAccess
        from app.modules.billing.learning_access_models import LearningUsage

        await LearningAccess.profile(db, user.id)
        await db.scalar(select(User.id).where(User.id == user.id).with_for_update())
        reference = "speaking:" + (payload.request_key or uuid.uuid4().hex)
        if payload.session_type == SpeakingSessionType.AI:
            from app.modules.billing.learning_access import ORAL_PRACTICE

            feature = "oral_practice_session"
            used = await db.scalar(
                select(LearningUsage).where(
                    LearningUsage.user_id == user.id,
                    LearningUsage.feature == feature,
                    LearningUsage.reference == reference,
                )
            )
            if used and used.target_id:
                previous = await SpeakingService.get_session_by_id(db, used.target_id, user)
                if (
                    used.source_entity_id != payload.scenario_id
                    or (
                        not payload.scenario_id
                        and previous.duration_minutes != payload.duration_minutes
                    )
                    or (
                        not payload.scenario_id
                        and (previous.topic != payload.topic or previous.level != payload.level)
                    )
                ):
                    raise AppException(
                        "La clé de session a déjà été utilisée.",
                        "IDEMPOTENCY_PAYLOAD_MISMATCH",
                        409,
                    )
                return previous
            from .studio import active_catalog

            release = await active_catalog(db) if not payload.scenario_id else None
            if release and release.data["edition"] != "legacy":
                raise AppException("Choisissez un scénario publié.", "SCENARIO_REQUIRED", 422)
            decision = await LearningAccess.decision(db, user, ORAL_PRACTICE)
            if not decision["allowed"]:
                raise AppException(
                    "Temps de pratique orale indisponible.", "LEARNING_LIMIT_REACHED", 402
                )
            usage = LearningUsage(
                user_id=user.id, feature=feature, reference=reference, period="session", units=0
            )
            db.add(usage)
        if payload.scenario_id:
            from app.modules.admin.speaking_scenario_models import SpeakingScenario

            from .studio import practice_filter

            scenario = await db.scalar(
                select(SpeakingScenario).where(
                    SpeakingScenario.id == payload.scenario_id, await practice_filter(db)
                )
            )
            if not scenario:
                raise AppException("Scénario indisponible.", "SCENARIO_NOT_FOUND", 404)
            payload.topic = scenario.title
            payload.level = scenario.target_level
        room_id = f"room_{uuid.uuid4().hex[:16]}"
        session = SpeakingSession(
            session_type=payload.session_type,
            status=SpeakingSessionState.SCHEDULED,
            topic=payload.topic,
            level=payload.level,
            duration_minutes=payload.duration_minutes,
            room_id=room_id,
            booking_id=payload.booking_id,
            created_by_user_id=user.id,
        )
        db.add(session)
        await db.flush()

        if payload.session_type == SpeakingSessionType.AI:
            usage.target_id = session.id
            usage.source_entity_id = payload.scenario_id
            from .studio import practice

            await practice(db, session, payload)
        # 1. Primary student participant
        student_participant = SpeakingParticipant(
            session_id=session.id,
            user_id=user.id,
            role=SpeakingParticipantRole.STUDENT,
            display_name=user.email.split("@")[0],
        )
        db.add(student_participant)

        # 2. Add counter-participant depending on session type
        if payload.session_type == SpeakingSessionType.AI:
            ai_participant = SpeakingParticipant(
                session_id=session.id,
                user_id=None,
                role=SpeakingParticipantRole.AI_ASSISTANT,
                display_name="Examinateur Virtuel TEF",
            )
            db.add(ai_participant)
        elif payload.session_type == SpeakingSessionType.TEACHER and payload.booking_id:
            # Look up booking to link teacher participant
            booking_stmt = (
                select(TeacherBooking)
                .where(TeacherBooking.id == payload.booking_id)
                .options(selectinload(TeacherBooking.teacher))
            )
            booking = (await db.execute(booking_stmt)).scalar_one_or_none()
            if booking and booking.teacher:
                teacher_participant = SpeakingParticipant(
                    session_id=session.id,
                    user_id=booking.teacher.user_id,
                    role=SpeakingParticipantRole.TEACHER,
                    display_name=booking.teacher.display_name,
                )
                db.add(teacher_participant)

        if payload.scenario_id:
            from app.modules.learning.journey_service import JourneyService

            await JourneyService.started(db, user.id, "speaking", payload.scenario_id)
        await db.commit()

        # Initialize media room abstraction
        media_room_provider.create_room(room_id=room_id, session_id=session.id)

        # Reload with selectin relationships
        return await SpeakingService.get_session_by_id(db, session.id, user)

    @staticmethod
    async def get_session_by_id(
        db: AsyncSession,
        session_id: uuid.UUID,
        user: User,
    ) -> SpeakingSession:
        """Fetch session checking authorization and enforcing server expiry."""
        stmt = (
            select(SpeakingSession)
            .where(SpeakingSession.id == session_id)
            .options(
                selectinload(SpeakingSession.participants),
                selectinload(SpeakingSession.evaluation),
            )
        )
        session = (await db.execute(stmt)).scalar_one_or_none()

        if not session:
            raise AppException(
                message="Speaking session not found",
                code="SESSION_NOT_FOUND",
                status_code=404,
            )

        # Authorization check: user must be participant, creator, or admin
        participant_user_ids = {p.user_id for p in session.participants if p.user_id}
        is_participant = user.id in participant_user_ids or session.created_by_user_id == user.id
        is_admin = user.role == UserRole.ADMIN

        if not (is_participant or is_admin):
            raise AppException(
                message="Not authorized to access this speaking session",
                code="FORBIDDEN",
                status_code=403,
            )

        # Check server timer expiry
        await SpeakingService.check_and_expire(db, session)
        return session

    @staticmethod
    async def list_user_sessions(
        db: AsyncSession,
        user: User,
        limit: int = 25,
        offset: int = 0,
    ) -> tuple[list[SpeakingSession], int]:
        """List speaking sessions where the user is a participant or creator."""
        stmt = (
            select(SpeakingSession)
            .join(SpeakingParticipant, SpeakingParticipant.session_id == SpeakingSession.id)
            .where(SpeakingParticipant.user_id == user.id)
            .options(
                selectinload(SpeakingSession.participants),
                selectinload(SpeakingSession.evaluation),
            )
            .order_by(SpeakingSession.created_at.desc(), SpeakingSession.id)
            .limit(limit)
            .offset(offset)
        )
        result = await db.execute(stmt)
        sessions = list(result.scalars().unique().all())

        # Enforce server expiration on all fetched sessions
        for s in sessions:
            await SpeakingService.check_and_expire(db, s)
        total = await db.scalar(
            select(func.count())
            .select_from(SpeakingParticipant)
            .where(SpeakingParticipant.user_id == user.id)
        )
        return sessions, total or 0

    @staticmethod
    async def start_session(
        db: AsyncSession,
        session_id: uuid.UUID,
        user: User,
    ) -> SpeakingSession:
        """Start session and activate server-authoritative timer."""
        session = await SpeakingService.get_session_by_id(db, session_id, user)

        if session.status in (
            SpeakingSessionState.COMPLETED,
            SpeakingSessionState.EXPIRED,
            SpeakingSessionState.CANCELLED,
        ):
            raise AppException(
                message=f"Cannot start session in status '{session.status.value}'",
                code="INVALID_SESSION_STATE",
                status_code=400,
            )

        if (
            session.exam
            and session.exam.voice_plan
            and session.exam.voice_plan["mode"] == "simulation"
        ):
            from .exam_service import SpeakingExamService

            await SpeakingExamService.start_exam(db, session.exam.id, user.id)
            return await SpeakingService.get_session_by_id(db, session_id, user)
        if session.status != SpeakingSessionState.ACTIVE:
            from app.modules.billing.learning_access import ORAL_PRACTICE, LearningAccess
            from app.modules.billing.learning_access_models import LearningUsage
            from app.modules.learning.journey_models import SimulationPart
            from app.modules.speaking.exam_service import SpeakingExamService
            from app.modules.speaking.models import SpeakingExam

            exam_id = await db.scalar(
                select(SpeakingExam.id)
                .join(SimulationPart, SimulationPart.activity_id == SpeakingExam.id)
                .where(SpeakingExam.session_id == session.id, SimulationPart.kind == "speaking")
            )
            if session.exam and (session.exam.voice_plan or {}).get("mode") == "simulation":
                exam_id = session.exam.id
            if exam_id:
                await SpeakingExamService.start_exam(db, exam_id, user.id)
                return await SpeakingService.get_session_by_id(db, session_id, user)

            duration_seconds = session.duration_minutes * 60
            marker = await db.scalar(
                select(LearningUsage.id).where(
                    LearningUsage.target_id == session.id,
                    LearningUsage.feature == "oral_practice_session",
                )
            )
            if marker:
                decision = await LearningAccess.decision(db, user, ORAL_PRACTICE)
                if not decision["allowed"]:
                    raise AppException(
                        "Temps de pratique orale épuisé.", "LEARNING_LIMIT_REACHED", 402
                    )
                if not decision["unlimited"]:
                    duration_seconds = min(
                        duration_seconds, decision["remaining"] + decision["pack_remaining"]
                    )
            now_utc = datetime.datetime.now(datetime.UTC)
            session.starts_at = now_utc
            session.expires_at = now_utc + datetime.timedelta(seconds=duration_seconds)
            session.status = SpeakingSessionState.ACTIVE
            if session.exam and session.exam.voice_plan:
                from .enums import ExamSectionType, SpeakingExamState, SpeakingSectionState

                exam = session.exam
                exam.started_at = now_utc
                exam.status = (
                    SpeakingExamState.SECTION_B_ACTIVE
                    if exam.current_section_type == ExamSectionType.SECTION_B
                    else SpeakingExamState.SECTION_A_ACTIVE
                )
                sec = (await exam.awaitable_attrs.sections)[0]
                sec.started_at = now_utc
                sec.expires_at = session.expires_at
                sec.status = SpeakingSectionState.ACTIVE
            await db.commit()
            await db.refresh(session)

        return session

    @staticmethod
    async def check_and_expire(db: AsyncSession, session: SpeakingSession) -> bool:
        """Enforce server-authoritative expiration."""
        expires_at = _ensure_utc(session.expires_at)
        if session.status == SpeakingSessionState.ACTIVE and expires_at:
            now_utc = datetime.datetime.now(datetime.UTC)
            if now_utc > expires_at:
                if session.exam and session.exam.voice_plan:
                    from .exam_service import SpeakingExamService

                    if session.exam.voice_plan.get("mode") != "simulation":
                        from .enums import SpeakingSectionState

                        sec = (await session.exam.awaitable_attrs.sections)[0]
                        sec.expires_at = expires_at
                        sec.status = SpeakingSectionState.ACTIVE
                    await SpeakingExamService.get_exam(db, session.exam.id)
                    return session.status != SpeakingSessionState.ACTIVE
                session.status = SpeakingSessionState.EXPIRED
                session.ended_at = expires_at
                media_room_provider.close_room(session.room_id)
                await db.commit()
                return True
        return False

    @staticmethod
    async def complete_session(
        db: AsyncSession,
        session_id: uuid.UUID,
        user: User,
    ) -> SpeakingSession:
        """Complete speaking session and generate structured evaluation for AI practice."""
        session = await SpeakingService.get_session_by_id(db, session_id, user)

        if session.status in (SpeakingSessionState.COMPLETED, SpeakingSessionState.CANCELLED):
            return session

        session.status = SpeakingSessionState.COMPLETED
        session.ended_at = datetime.datetime.now(datetime.UTC)
        if session.exam and session.exam.voice_plan:
            from .enums import SpeakingExamState, SpeakingSectionState

            session.exam.status = SpeakingExamState.EVALUATING
            session.exam.completed_at = session.ended_at
            for section in await session.exam.awaitable_attrs.sections:
                if section.status == SpeakingSectionState.ACTIVE:
                    section.status = SpeakingSectionState.COMPLETED
                    section.completed_at = session.ended_at
        media_room_provider.close_room(session.room_id)

        from app.modules.billing.learning_access_models import LearningUsage
        from app.modules.learning.journey_models import ProductionFeedbackJob
        from app.modules.learning.journey_service import JourneyService

        usage = await db.scalar(
            select(LearningUsage).where(
                LearningUsage.user_id == user.id,
                LearningUsage.feature.in_(("ai_speaking", "oral_practice_session")),
                LearningUsage.target_id == session.id,
            )
        )
        await JourneyService.complete(
            db,
            user.id,
            "speaking_session",
            session.id,
            usage.source_entity_id if usage and usage.source_entity_id else session.id,
            "speaking",
        )
        if session.session_type == SpeakingSessionType.AI and not session.evaluation:
            existing = await db.scalar(
                select(ProductionFeedbackJob.id).where(
                    ProductionFeedbackJob.user_id == user.id,
                    ProductionFeedbackJob.feature == "ai_speaking",
                    ProductionFeedbackJob.entity_id == session.id,
                )
            )
            if not existing:
                db.add(
                    ProductionFeedbackJob(
                        user_id=user.id,
                        feature="ai_speaking",
                        entity_id=session.id,
                        status="queued",
                    )
                )
        await db.commit()
        return await SpeakingService.get_session_by_id(db, session_id, user)

    @staticmethod
    async def cancel_session(
        db: AsyncSession,
        session_id: uuid.UUID,
        user: User,
    ) -> SpeakingSession:
        """Cancel a speaking session."""
        session = await SpeakingService.get_session_by_id(db, session_id, user)
        if session.status in (SpeakingSessionState.COMPLETED, SpeakingSessionState.EXPIRED):
            raise AppException(
                message=f"Cannot cancel session in status '{session.status.value}'",
                code="INVALID_SESSION_STATE",
                status_code=400,
            )

        from app.modules.billing.learning_access import LearningAccess
        from app.modules.billing.learning_access_models import LearningUsage

        usage = await db.scalar(
            select(LearningUsage).where(
                LearningUsage.user_id == user.id,
                LearningUsage.feature == "ai_speaking",
                LearningUsage.target_id == session.id,
            )
        )
        if usage and usage.status == "reserved":
            await LearningAccess.release(db, user.id, "ai_speaking", usage.reference)
        if session.exam and session.exam.voice_plan:
            from .enums import SpeakingExamState

            session.exam.status = SpeakingExamState.CANCELLED
            session.exam.completed_at = datetime.datetime.now(datetime.UTC)
            session.exam.replay_until = None
        session.status = SpeakingSessionState.CANCELLED
        media_room_provider.close_room(session.room_id)
        await db.commit()
        return session

    @staticmethod
    async def submit_teacher_evaluation(
        db: AsyncSession,
        session_id: uuid.UUID,
        teacher_user: User,
        payload: TeacherEvaluationCreate,
    ) -> SpeakingEvaluation:
        """Certified teacher submits post-session evaluation."""
        session = await SpeakingService.get_session_by_id(db, session_id, teacher_user)

        # Check authorization: user must be the teacher participant or admin
        teacher_participant = next(
            (
                p
                for p in session.participants
                if p.role == SpeakingParticipantRole.TEACHER and p.user_id == teacher_user.id
            ),
            None,
        )
        if not teacher_participant and teacher_user.role != UserRole.ADMIN:
            raise AppException(
                message="Only the assigned teacher or admin can evaluate this speaking session",
                code="FORBIDDEN",
                status_code=403,
            )

        # Find student participant
        student_participant = next(
            (
                p
                for p in session.participants
                if p.role == SpeakingParticipantRole.STUDENT and p.user_id
            ),
            None,
        )
        if not student_participant or not student_participant.user_id:
            raise AppException(
                message="Student participant not found for this session",
                code="STUDENT_NOT_FOUND",
                status_code=400,
            )

        # Complete session if not already completed
        if session.status != SpeakingSessionState.COMPLETED:
            session.status = SpeakingSessionState.COMPLETED
            session.ended_at = datetime.datetime.now(datetime.UTC)

        evaluation = SpeakingEvaluation(
            session_id=session.id,
            student_id=student_participant.user_id,
            evaluator_user_id=teacher_user.id,
            evaluator_type=SpeakingEvaluatorType.TEACHER,
            estimated_level=payload.estimated_level,
            fluency=payload.fluency,
            vocabulary=payload.vocabulary,
            grammar=payload.grammar,
            coherence=payload.coherence,
            pronunciation=payload.pronunciation,
            overall_score=payload.overall_score,
            strengths=payload.strengths,
            weaknesses=payload.weaknesses,
            recommendations=payload.recommendations,
            detailed_feedback=payload.detailed_feedback,
            is_official_tef=False,
        )
        db.add(evaluation)
        await db.flush()

        # Ingest teacher speaking evidence and attach canonical skills via EvaluationSkillMapper
        from app.modules.learning.evaluation_mapper import EvaluationSkillMapper

        if student_participant.user_id:
            await EvaluationSkillMapper.apply_speaking_evaluation_evidence(
                db=db,
                evaluation=evaluation,
                student_id=student_participant.user_id,
            )

        await db.commit()
        await db.refresh(evaluation)
        return evaluation

    @staticmethod
    async def authorize_room_connection(
        db: AsyncSession,
        room_id: str,
        token: str,
    ) -> tuple[SpeakingSession, User, SpeakingParticipant]:
        """Authorize participant for WebRTC WebSocket connection.

        Verifies:
        1. Token is cryptographically valid and not expired.
        2. User exists in database.
        3. Media room / session exists.
        4. Session is not expired or completed.
        5. User belongs to the session participants.
        """
        token_payload = decode_access_token(token)
        if not token_payload:
            raise AppException(
                message="Invalid or expired access token",
                code="INVALID_TOKEN",
                status_code=401,
            )

        jti = token_payload.get("jti")
        if jti and await is_token_revoked(jti):
            raise AppException(
                message="Token has been revoked",
                code="TOKEN_REVOKED",
                status_code=401,
            )

        user_id_str = token_payload.get("sub")
        if not user_id_str:
            raise AppException(
                message="Token subject missing",
                code="INVALID_TOKEN",
                status_code=401,
            )

        user_id = uuid.UUID(user_id_str)
        user_stmt = select(User).where(User.id == user_id)
        user = (await db.execute(user_stmt)).scalar_one_or_none()
        if not user or not user.is_active:
            raise AppException(
                message="User not found",
                code="USER_NOT_FOUND",
                status_code=404,
            )

        session_stmt = (
            select(SpeakingSession)
            .where(SpeakingSession.room_id == room_id)
            .options(selectinload(SpeakingSession.participants))
        )
        session = (await db.execute(session_stmt)).scalar_one_or_none()
        if not session:
            raise AppException(
                message="Speaking media room not found",
                code="ROOM_NOT_FOUND",
                status_code=404,
            )

        # Check timer expiration
        is_expired = await SpeakingService.check_and_expire(db, session)
        if is_expired or session.status in (
            SpeakingSessionState.EXPIRED,
            SpeakingSessionState.COMPLETED,
            SpeakingSessionState.CANCELLED,
        ):
            raise AppException(
                message=f"Session is closed or expired (status: {session.status.value})",
                code="SESSION_CLOSED",
                status_code=400,
            )

        # Find matching participant
        participant = next((p for p in session.participants if p.user_id == user.id), None)
        if not participant and user.role != UserRole.ADMIN:
            raise AppException(
                message="User is not authorized as a participant for this speaking session",
                code="FORBIDDEN",
                status_code=403,
            )

        return session, user, participant  # type: ignore[return-value]
