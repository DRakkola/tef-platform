"""Service layer orchestrating TEF Speaking Examinations, Section Transitions, and Turn Lifecycle."""

import datetime
import uuid

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.speaking_scenario_models import SpeakingScenario
from app.modules.assessments import timing
from app.modules.speaking.enums import (
    ConversationState,
    ExamSectionType,
    SpeakingExamState,
    SpeakingParticipantRole,
    SpeakingSectionState,
    SpeakingSessionState,
    SpeakingSessionType,
    SpeakingTurnState,
    TranscriptStatus,
)
from app.modules.speaking.models import (
    SpeakingExam,
    SpeakingParticipant,
    SpeakingSection,
    SpeakingSession,
    SpeakingTurn,
)
from app.modules.speaking.schemas import (
    SpeakingExamCreate,
    SpeakingExamStateResponse,
    SpeakingSectionResponse,
    SpeakingTurnCreate,
)

logger = structlog.get_logger("tef-api.speaking.exam_service")


def _not_found(msg: str) -> AppException:
    return AppException(message=msg, code="NOT_FOUND", status_code=404)


def _forbidden(msg: str) -> AppException:
    return AppException(message=msg, code="FORBIDDEN", status_code=403)


def _bad_request(msg: str) -> AppException:
    return AppException(message=msg, code="BAD_REQUEST", status_code=400)


def _ensure_utc(dt: datetime.datetime | None) -> datetime.datetime | None:
    """Ensure datetime is timezone-aware in UTC (normalizes offset-naive datetimes)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.UTC)
    return dt


# Default TEF Section Times (Server Authoritative)
SECTION_A_DURATION_SECONDS = 300
SECTION_B_DURATION_SECONDS = 600


class SpeakingExamService:
    """Orchestrates authoritative TEF Speaking Examination state machine and turn logging."""

    @staticmethod
    async def create_exam(
        db: AsyncSession,
        student_id: uuid.UUID,
        payload: SpeakingExamCreate,
        *,
        commit: bool = True,
        scenario_ids: dict[str, uuid.UUID] | None = None,
    ) -> SpeakingExam:
        """Create a new structured TEF Speaking Exam with Section A and Section B tasks."""
        from app.modules.billing.learning_access import LearningAccess
        from app.modules.billing.learning_access_models import LearningUsage
        from app.modules.users.models import User

        await db.scalar(select(User.id).where(User.id == student_id).with_for_update())
        reference = "speaking:" + (payload.request_key or uuid.uuid4().hex)
        prior = await db.scalar(
            select(LearningUsage).where(
                LearningUsage.user_id == student_id,
                LearningUsage.feature == "oral_practice_session",
                LearningUsage.reference == reference,
            )
        )
        if prior and prior.target_id:
            existing = await db.scalar(
                select(SpeakingExam.id).where(SpeakingExam.session_id == prior.target_id)
            )
            if existing:
                return await SpeakingExamService.get_exam(db, existing, student_id)
        from app.modules.billing.learning_access import ORAL_PRACTICE

        from .studio import pair_for, snapshot

        user = await db.get(User, student_id)
        if not user:
            raise _not_found("Étudiant indisponible.")
        decision = await LearningAccess.decision(db, user, ORAL_PRACTICE)
        if not decision["allowed"] or (
            not decision["unlimited"] and decision["remaining"] + decision["pack_remaining"] < 900
        ):
            raise AppException(
                "Temps de pratique orale indisponible.", "LEARNING_LIMIT_REACHED", 402
            )
        usage = LearningUsage(
            user_id=student_id,
            feature="oral_practice_session",
            reference=reference,
            status="reserved" if scenario_ids else "consumed",
            period="session",
            units=0,
        )
        db.add(usage)
        pair = await pair_for(db, student_id)
        if not pair or (scenario_ids and pair[1] != scenario_ids):
            raise AppException(
                "Aucune combinaison approuvée disponible. Réessayez plus tard.",
                "NO_APPROVED_PAIR",
                409,
            )
        scenario_ids = pair[1]
        topic = "Simulation TEF Canada"
        target_level = payload.target_level or "B2"
        room_id = f"room-exam-{uuid.uuid4().hex[:12]}"

        # A single session spans both timed sections.
        session = SpeakingSession(
            session_type=SpeakingSessionType.AI,
            status=SpeakingSessionState.SCHEDULED,
            topic=topic,
            level=target_level,
            duration_minutes=15,
            room_id=room_id,
            created_by_user_id=student_id,
        )
        db.add(session)
        await db.flush()

        usage.target_id = session.id
        # Add participants
        student_part = SpeakingParticipant(
            session_id=session.id,
            user_id=student_id,
            role=SpeakingParticipantRole.STUDENT,
            display_name="Candidat",
            is_connected=False,
        )
        ai_part = SpeakingParticipant(
            session_id=session.id,
            user_id=None,
            role=SpeakingParticipantRole.AI_ASSISTANT,
            display_name="Examinateur Virtuel TEF",
            is_connected=False,
        )
        db.add_all([student_part, ai_part])

        # 2. Create authoritative SpeakingExam
        exam = SpeakingExam(
            student_id=student_id,
            session_id=session.id,
            status=SpeakingExamState.CREATED,
            current_section_type=ExamSectionType.SECTION_A,
            topic=topic,
            target_level=target_level,
            timing_snapshot={"profile": "oral-practice-v1", "prep": timing.PRACTICE_PREP},
            total_duration_minutes=15,
            config_version="v2",
        )
        db.add(exam)
        await db.flush()

        # Link session to exam
        session.exam = exam

        plan = {"mode": "simulation", "pair": pair[0]}
        for sequence, kind in enumerate((ExamSectionType.SECTION_A, ExamSectionType.SECTION_B), 1):
            scene = await db.get(SpeakingScenario, scenario_ids[kind.value])
            if not scene or not scene.is_active or scene.section != kind.value:
                raise _bad_request("Le scénario oral est indisponible.")
            config = await snapshot(db, scene, "simulation")
            plan[kind.value] = config
            db.add(
                SpeakingSection(
                    exam_id=exam.id,
                    section_type=kind,
                    sequence=sequence,
                    title="Section A · Demande d’informations formelle"
                    if sequence == 1
                    else "Section B · Argumentation et persuasion",
                    description=config["objective"],
                    prompt_topic=config["title"],
                    prompt_context=config["document"],
                    examiner_persona=config["persona"]["voice"],
                    system_prompt="",
                    duration_seconds=SECTION_A_DURATION_SECONDS
                    if sequence == 1
                    else SECTION_B_DURATION_SECONDS,
                    status=SpeakingSectionState.PENDING,
                )
            )
        exam.voice_plan = plan
        if commit:
            await db.commit()
        else:
            await db.flush()

        # Re-fetch exam with all eager relationships loaded
        return await SpeakingExamService.get_exam(db, exam.id, student_id)

    @staticmethod
    async def get_exam(
        db: AsyncSession,
        exam_id: uuid.UUID,
        user_id: uuid.UUID | None = None,
    ) -> SpeakingExam:
        """Fetch exam and verify ownership, updating section timer expiry if elapsed."""
        stmt = (
            select(SpeakingExam)
            .options(
                selectinload(SpeakingExam.sections).selectinload(SpeakingSection.turns),
                selectinload(SpeakingExam.session).selectinload(SpeakingSession.participants),
                selectinload(SpeakingExam.evaluation),
            )
            .where(SpeakingExam.id == exam_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        res = await db.execute(stmt)
        exam = res.scalar_one_or_none()

        if not exam:
            raise _not_found(f"Speaking exam {exam_id} not found.")

        if user_id and exam.student_id != user_id:
            raise _forbidden("You do not have access to this speaking exam.")

        # Authoritative server timer synchronization
        await SpeakingExamService._sync_server_timers(db, exam)

        return exam

    @staticmethod
    async def get_exam_by_session_id(
        db: AsyncSession,
        session_id: uuid.UUID,
        user_id: uuid.UUID | None = None,
    ) -> SpeakingExam | None:
        """Find an associated SpeakingExam given a SpeakingSession ID."""
        stmt = (
            select(SpeakingExam)
            .options(
                selectinload(SpeakingExam.sections).selectinload(SpeakingSection.turns),
                selectinload(SpeakingExam.session),
                selectinload(SpeakingExam.evaluation),
            )
            .where(SpeakingExam.session_id == session_id)
        )
        res = await db.execute(stmt)
        exam = res.scalar_one_or_none()
        if exam and user_id and exam.student_id != user_id:
            raise _forbidden("You do not have access to this speaking exam.")
        return exam

    @staticmethod
    async def start_exam(
        db: AsyncSession,
        exam_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> SpeakingExam:
        """Start the exam and activate Section A. Idempotent on repeated calls."""
        from app.modules.learning.journey_models import SimulationPart, SimulationRun
        from app.modules.learning.journey_service import JourneyService

        await JourneyService.lock_user(db, user_id)
        exam = await SpeakingExamService.get_exam(db, exam_id, user_id)
        if len(exam.sections) != 2:
            raise _bad_request("Utilisez le démarrage de la session de pratique.")
        run = None
        if not exam.started_at:
            run = await db.scalar(
                select(SimulationRun)
                .join(SimulationPart)
                .where(
                    SimulationPart.activity_id == exam_id,
                    SimulationPart.kind == "speaking",
                    SimulationRun.user_id == user_id,
                )
                .with_for_update(of=SimulationRun)
                .execution_options(populate_existing=True)
            )
            if run and (
                run.closed_at
                or run.reservation_deadline.replace(tzinfo=datetime.UTC) <= timing.now_utc()
            ):
                raise AppException(
                    "La réservation de cette simulation a expiré.",
                    "SIMULATION_RESERVATION_EXPIRED",
                    409,
                )

        # Idempotency: if already active in Section A, return immediately
        if exam.status == SpeakingExamState.SECTION_A_ACTIVE:
            return exam

        # Terminal / invalid transition checks
        if exam.status in (
            SpeakingExamState.COMPLETED,
            SpeakingExamState.EVALUATING,
            SpeakingExamState.EVALUATED,
            SpeakingExamState.CANCELLED,
            SpeakingExamState.EXPIRED,
            SpeakingExamState.FAILED,
        ):
            raise _bad_request(f"Cannot start exam in terminal state: {exam.status.value}")
        if exam.started_at:
            return exam

        now = timing.now_utc()
        from app.modules.billing.learning_access_models import LearningUsage

        if run and run.timing_snapshot:
            from app.modules.learning.exam_session import ExamSessionService

            session_clock = ExamSessionService(run)
            session_clock.start("speaking", now)
        marker = await db.scalar(
            select(LearningUsage).where(
                LearningUsage.target_id == exam.session_id,
                LearningUsage.feature == "oral_practice_session",
                LearningUsage.status == "reserved",
            )
        )
        if marker:
            marker.status = "consumed"
        exam.status = SpeakingExamState.SECTION_A_ACTIVE
        exam.current_section_type = ExamSectionType.SECTION_A
        if not exam.started_at:
            exam.started_at = now

        # Activate Section A
        sec_a = next(
            (s for s in exam.sections if s.section_type == ExamSectionType.SECTION_A), None
        )
        if sec_a:
            sec_a.status = SpeakingSectionState.ACTIVE
            if not sec_a.started_at:
                sec_a.started_at = now
            if not sec_a.expires_at:
                sec_a.expires_at = now + datetime.timedelta(seconds=sec_a.duration_seconds)

            # Sync underlying session timer
            if exam.session:
                exam.session.status = SpeakingSessionState.ACTIVE
                exam.session.starts_at = exam.session.starts_at or now
                exam.session.expires_at = sec_a.expires_at

        await db.commit()
        logger.info(
            "speaking_exam_started",
            exam_id=str(exam.id),
            student_id=str(user_id),
            section=ExamSectionType.SECTION_A.value,
        )
        return await SpeakingExamService.get_exam(db, exam_id, user_id)

    @staticmethod
    async def complete_section(
        db: AsyncSession,
        exam_id: uuid.UUID,
        section_type: ExamSectionType,
        user_id: uuid.UUID,
    ) -> SpeakingExam:
        """Complete an active section.

        Section A -> transitions to SECTION_B_PREPARING.
        Section B -> transitions to COMPLETED and triggers evaluation.
        Idempotent on repeated calls.
        """
        exam = await SpeakingExamService.get_exam(db, exam_id, user_id)
        now = timing.now_utc()

        if len(exam.sections) != 2:
            raise _bad_request("Terminez la session de pratique.")
        if section_type == ExamSectionType.SECTION_A:
            # Idempotent: already completed Section A
            if exam.status in (
                SpeakingExamState.SECTION_A_COMPLETED,
                SpeakingExamState.SECTION_B_PREPARING,
                SpeakingExamState.SECTION_B_ACTIVE,
                SpeakingExamState.COMPLETED,
                SpeakingExamState.EVALUATING,
                SpeakingExamState.EVALUATED,
            ):
                return exam

            if exam.status != SpeakingExamState.SECTION_A_ACTIVE:
                raise _bad_request(f"Cannot complete Section A from status {exam.status.value}")

            sec_a = next(
                (s for s in exam.sections if s.section_type == ExamSectionType.SECTION_A), None
            )
            if sec_a:
                sec_a.status = SpeakingSectionState.COMPLETED
                sec_a.completed_at = sec_a.completed_at or now

            exam.status = SpeakingExamState.SECTION_B_PREPARING
            exam.current_section_type = ExamSectionType.SECTION_B
            await db.flush()
            logger.info("speaking_section_a_completed", exam_id=str(exam.id))
            return await SpeakingExamService.get_exam(db, exam_id, user_id)

        if section_type == ExamSectionType.SECTION_B:
            # Idempotent: already completed Section B / exam
            if exam.status in (
                SpeakingExamState.COMPLETED,
                SpeakingExamState.EVALUATING,
                SpeakingExamState.EVALUATED,
            ):
                return exam

            if exam.status != SpeakingExamState.SECTION_B_ACTIVE:
                raise _bad_request(f"Cannot complete Section B from status {exam.status.value}")

            sec_b = next(
                (s for s in exam.sections if s.section_type == ExamSectionType.SECTION_B), None
            )
            if sec_b:
                sec_b.status = SpeakingSectionState.COMPLETED
                sec_b.completed_at = sec_b.completed_at or now

            exam.status = SpeakingExamState.COMPLETED
            exam.completed_at = exam.completed_at or now

            if exam.session:
                exam.session.status = SpeakingSessionState.COMPLETED
                exam.session.ended_at = now

            await db.flush()
            logger.info("speaking_exam_completed", exam_id=str(exam.id))

            # Auto-evaluate session asynchronously or inline if service available
            await SpeakingExamService._trigger_auto_evaluation(db, exam)

            return await SpeakingExamService.get_exam(db, exam_id, user_id)

        raise _bad_request(f"Unknown section type: {section_type}")

    @staticmethod
    async def start_section(
        db: AsyncSession,
        exam_id: uuid.UUID,
        section_type: ExamSectionType,
        user_id: uuid.UUID,
    ) -> SpeakingExam:
        """Start Section B after preparation. Idempotent."""
        exam = await SpeakingExamService.get_exam(db, exam_id, user_id)

        if section_type == ExamSectionType.SECTION_B:
            # Idempotency
            if exam.status == SpeakingExamState.SECTION_B_ACTIVE:
                return exam

            if exam.status != SpeakingExamState.SECTION_B_PREPARING:
                raise _bad_request(
                    f"Cannot start Section B: Exam is in state {exam.status.value}, expected SECTION_B_PREPARING."
                )

            now = timing.now_utc()
            sec_b = next(
                (s for s in exam.sections if s.section_type == ExamSectionType.SECTION_B), None
            )
            if sec_b:
                sec_b.status = SpeakingSectionState.ACTIVE
                sec_b.started_at = sec_b.started_at or now
                sec_b.expires_at = now + datetime.timedelta(seconds=sec_b.duration_seconds)

            exam.status = SpeakingExamState.SECTION_B_ACTIVE
            exam.current_section_type = ExamSectionType.SECTION_B

            if exam.session:
                exam.session.status = SpeakingSessionState.ACTIVE
                if sec_b and sec_b.expires_at:
                    exam.session.expires_at = sec_b.expires_at

            await db.commit()
            logger.info("speaking_section_b_started", exam_id=str(exam.id))
            return await SpeakingExamService.get_exam(db, exam_id, user_id)

        if section_type == ExamSectionType.SECTION_A:
            return await SpeakingExamService.start_exam(db, exam_id, user_id)

        raise _bad_request(f"Unsupported section type: {section_type}")

    @staticmethod
    async def get_exam_state(
        db: AsyncSession,
        exam_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> SpeakingExamStateResponse:
        """Get authoritative real-time state, countdown timer, and turn permission."""
        exam = await SpeakingExamService.get_exam(db, exam_id, user_id)
        now = timing.now_utc()

        current_sec = None
        rem_sec = 0
        can_submit = False
        can_advance = False

        if exam.current_section_type:
            current_sec = next(
                (s for s in exam.sections if s.section_type == exam.current_section_type),
                None,
            )

        sec_expires = _ensure_utc(current_sec.expires_at) if current_sec else None
        if current_sec and current_sec.status == SpeakingSectionState.ACTIVE and sec_expires:
            rem_sec = timing.remaining(sec_expires, now)
            can_submit = rem_sec > 0
            can_advance = True
        elif exam.status == SpeakingExamState.SECTION_B_PREPARING:
            completed = _ensure_utc(exam.sections[0].completed_at) or now
            rem_sec = timing.remaining(
                completed
                + datetime.timedelta(seconds=(exam.timing_snapshot or {}).get("prep", 60)),
                now,
            )
            can_submit = False
            can_advance = True
        elif exam.status in (SpeakingExamState.CREATED, SpeakingExamState.READY):
            rem_sec = current_sec.duration_seconds if current_sec else SECTION_A_DURATION_SECONDS
            can_submit = False
            can_advance = True

        # Total remaining duration across remaining sections
        total_rem = rem_sec
        if (
            exam.current_section_type == ExamSectionType.SECTION_A
            and exam.status == SpeakingExamState.SECTION_A_ACTIVE
        ):
            total_rem += sum(
                s.duration_seconds
                for s in exam.sections
                if s.section_type == ExamSectionType.SECTION_B
            )
        elif exam.status == SpeakingExamState.SECTION_B_PREPARING:
            total_rem = current_sec.duration_seconds if current_sec else SECTION_B_DURATION_SECONDS

        conv_state = ConversationState.IDLE
        if exam.status in (SpeakingExamState.SECTION_A_ACTIVE, SpeakingExamState.SECTION_B_ACTIVE):
            conv_state = ConversationState.WAITING_FOR_CANDIDATE
        elif exam.status == SpeakingExamState.SECTION_B_PREPARING:
            conv_state = ConversationState.PREPARING
        elif exam.status in (
            SpeakingExamState.COMPLETED,
            SpeakingExamState.EVALUATING,
            SpeakingExamState.EVALUATED,
        ):
            conv_state = ConversationState.COMPLETED
        elif exam.status in (
            SpeakingExamState.EXPIRED,
            SpeakingExamState.CANCELLED,
            SpeakingExamState.FAILED,
        ):
            conv_state = ConversationState.ERROR

        current_sec_resp = (
            SpeakingSectionResponse.model_validate(current_sec) if current_sec else None
        )
        if current_sec_resp:
            current_sec_resp.remaining_seconds = rem_sec

        prep_sec = rem_sec if exam.status == SpeakingExamState.SECTION_B_PREPARING else None

        return SpeakingExamStateResponse(
            timing_profile=(exam.timing_snapshot or {}).get("profile", "legacy-practice"),
            server_time=now,
            exam_id=exam.id,
            status=exam.status,
            current_section_type=exam.current_section_type,
            current_section=current_sec_resp,
            conversation_state=conv_state,
            remaining_section_seconds=rem_sec,
            prep_remaining_seconds=prep_sec,
            total_remaining_seconds=total_rem,
            can_submit_turn=can_submit,
            can_advance_section=can_advance,
        )

    @staticmethod
    async def record_turn(
        db: AsyncSession,
        exam_id: uuid.UUID,
        section_type: ExamSectionType,
        turn_data: SpeakingTurnCreate,
        user_id: uuid.UUID,
    ) -> SpeakingTurn:
        """Idempotently record a completed or interrupted conversational turn with row-level locking."""
        exam = await SpeakingExamService.get_exam(db, exam_id, user_id)
        section = next((s for s in exam.sections if s.section_type == section_type), None)
        if not section:
            raise _not_found(f"Section {section_type} not found for exam {exam_id}")

        # Row-level lock on SpeakingSection to serialize concurrent turn generation
        sec_lock_stmt = (
            select(SpeakingSection).where(SpeakingSection.id == section.id).with_for_update()
        )
        await db.execute(sec_lock_stmt)

        # Idempotency check: if client_turn_id matches an existing turn in this section, return it
        if turn_data.client_turn_id:
            existing_stmt = select(SpeakingTurn).where(
                SpeakingTurn.section_id == section.id,
                SpeakingTurn.client_turn_id == turn_data.client_turn_id,
            )
            existing_res = await db.execute(existing_stmt)
            existing_turn = existing_res.scalar_one_or_none()
            if existing_turn:
                if section.status != SpeakingSectionState.ACTIVE:
                    return existing_turn
                dirty = False
                if turn_data.content_text and existing_turn.content_text != turn_data.content_text:
                    existing_turn.content_text = turn_data.content_text
                    dirty = True
                audio_key = turn_data.audio_storage_key or turn_data.audio_key
                if audio_key and existing_turn.audio_storage_key != audio_key:
                    existing_turn.audio_storage_key = audio_key
                    dirty = True
                duration = turn_data.audio_duration_seconds or turn_data.duration_seconds
                if duration is not None and existing_turn.audio_duration_seconds != duration:
                    existing_turn.audio_duration_seconds = duration
                    dirty = True
                if (
                    turn_data.transcript_status
                    and existing_turn.transcript_status != turn_data.transcript_status
                ):
                    existing_turn.transcript_status = turn_data.transcript_status
                    dirty = True
                if turn_data.interrupted and not existing_turn.interrupted:
                    existing_turn.interrupted = True
                    existing_turn.interruption_reason = turn_data.interruption_reason
                    dirty = True
                if dirty:
                    await db.commit()
                    await db.refresh(existing_turn)
                return existing_turn

        expiry = _ensure_utc(section.expires_at)
        if (
            section.status != SpeakingSectionState.ACTIVE
            or not expiry
            or timing.now_utc() >= expiry
        ):
            raise _bad_request("Cette section est terminée.")
        # Calculate next turn number for this section
        max_turn_stmt = select(func.max(SpeakingTurn.turn_number)).where(
            SpeakingTurn.section_id == section.id
        )
        max_turn_res = await db.execute(max_turn_stmt)
        next_number = (max_turn_res.scalar() or 0) + 1

        audio_key = turn_data.audio_storage_key or turn_data.audio_key
        duration = turn_data.audio_duration_seconds or turn_data.duration_seconds
        transcript_status = turn_data.transcript_status
        if (
            not turn_data.content_text or not turn_data.content_text.strip()
        ) and transcript_status == TranscriptStatus.COMPLETED:
            transcript_status = TranscriptStatus.EMPTY

        turn_state = (
            SpeakingTurnState.INTERRUPTED if turn_data.interrupted else SpeakingTurnState.COMPLETED
        )

        now = timing.now_utc()
        turn = SpeakingTurn(
            section_id=section.id,
            section=section,
            turn_number=next_number,
            speaker=turn_data.speaker,
            state=turn_state,
            content_text=turn_data.content_text,
            transcript_status=transcript_status,
            audio_storage_key=audio_key,
            audio_duration_seconds=duration,
            interrupted=turn_data.interrupted,
            interruption_reason=turn_data.interruption_reason,
            transcription_confidence=turn_data.transcription_confidence,
            turn_metadata=turn_data.turn_metadata,
            started_at=now,
            completed_at=now,
            client_turn_id=turn_data.client_turn_id,
        )
        db.add(turn)
        await db.commit()
        await db.refresh(turn)
        return turn

    @staticmethod
    async def list_turns(
        db: AsyncSession,
        exam_id: uuid.UUID,
        section_type: ExamSectionType,
        user_id: uuid.UUID,
        limit: int = 100,
        offset: int = 0,
    ) -> list[SpeakingTurn]:
        """Fetch all conversational turns for a section ordered by turn_number."""
        exam = await SpeakingExamService.get_exam(db, exam_id, user_id)
        section = next((s for s in exam.sections if s.section_type == section_type), None)
        if not section:
            raise _not_found(f"Section {section_type} not found")

        stmt = (
            select(SpeakingTurn)
            .where(SpeakingTurn.section_id == section.id)
            .order_by(SpeakingTurn.turn_number.asc())
            .limit(limit)
            .offset(offset)
        )
        res = await db.execute(stmt)
        return list(res.scalars().all())

    @staticmethod
    async def list_student_exams(
        db: AsyncSession,
        student_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[SpeakingExam], int]:
        """List historical and active exams for a student."""
        count_stmt = select(func.count(SpeakingExam.id)).where(
            SpeakingExam.student_id == student_id
        )
        total_res = await db.execute(count_stmt)
        total = total_res.scalar() or 0

        stmt = (
            select(SpeakingExam)
            .options(
                selectinload(SpeakingExam.sections).selectinload(SpeakingSection.turns),
                selectinload(SpeakingExam.session),
                selectinload(SpeakingExam.evaluation),
            )
            .where(SpeakingExam.student_id == student_id)
            .order_by(SpeakingExam.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        res = await db.execute(stmt)
        return list(res.scalars().all()), total

    # ---------------------------------------------------------------------------
    # Private Helpers
    # ---------------------------------------------------------------------------
    @staticmethod
    async def _sync_server_timers(db: AsyncSession, exam: SpeakingExam) -> None:
        """Check active section expiration against current server timestamp."""
        now = timing.now_utc()
        dirty = False

        prep = (exam.timing_snapshot or {}).get("prep", 60)
        if exam.status == SpeakingExamState.SECTION_B_PREPARING and len(exam.sections) == 2:
            first, second = sorted(exam.sections, key=lambda s: s.sequence)
            completed = _ensure_utc(first.completed_at)
            if completed and now >= completed + datetime.timedelta(seconds=prep):
                second.started_at = completed + datetime.timedelta(seconds=prep)
                second.expires_at = second.started_at + datetime.timedelta(
                    seconds=second.duration_seconds
                )
                second.status = SpeakingSectionState.ACTIVE
                exam.status = SpeakingExamState.SECTION_B_ACTIVE
                if exam.session:
                    exam.session.expires_at = second.expires_at
                dirty = True
        for sec in exam.sections:
            sec_expires = _ensure_utc(sec.expires_at)
            if sec.status == SpeakingSectionState.ACTIVE and sec_expires and now >= sec_expires:
                sec.status = SpeakingSectionState.EXPIRED
                sec.completed_at = sec_expires
                dirty = True

                # Transition exam state on expiration
                if sec.section_type == ExamSectionType.SECTION_A and len(exam.sections) > 1:
                    exam.status = SpeakingExamState.SECTION_B_PREPARING
                    exam.current_section_type = ExamSectionType.SECTION_B
                    if now >= sec_expires + datetime.timedelta(seconds=prep):
                        # Reconcile B relative to A's original boundary, never the reconnect.
                        return await SpeakingExamService._sync_server_timers(db, exam)
                else:
                    exam.status = SpeakingExamState.COMPLETED
                    exam.completed_at = sec.expires_at
                    if exam.session:
                        exam.session.status = (
                            SpeakingSessionState.EXPIRED
                            if len(exam.sections) == 1
                            else SpeakingSessionState.COMPLETED
                        )
                        exam.session.ended_at = sec_expires

        if dirty:
            if exam.status == SpeakingExamState.COMPLETED:
                await SpeakingExamService._trigger_auto_evaluation(db, exam)
            else:
                await db.flush()

    @staticmethod
    async def _trigger_auto_evaluation(db: AsyncSession, exam: SpeakingExam) -> None:
        """Trigger evaluation for the completed exam asynchronously via Celery."""
        from app.modules.billing.learning_access_models import LearningUsage
        from app.modules.learning.journey_models import ProductionFeedbackJob
        from app.modules.learning.journey_service import JourneyService

        existing = await db.scalar(
            select(ProductionFeedbackJob.id).where(
                ProductionFeedbackJob.user_id == exam.student_id,
                ProductionFeedbackJob.feature == "ai_speaking",
                ProductionFeedbackJob.entity_id == exam.session_id,
            )
        )
        if not existing:
            db.add(
                ProductionFeedbackJob(
                    user_id=exam.student_id,
                    feature="ai_speaking",
                    entity_id=exam.session_id,
                    status="queued",
                )
            )
        usage = await db.scalar(
            select(LearningUsage).where(
                LearningUsage.user_id == exam.student_id,
                LearningUsage.feature.in_(["ai_speaking", "oral_practice_session"]),
                LearningUsage.target_id == exam.session_id,
            )
        )
        await JourneyService.complete(
            db,
            exam.student_id,
            "speaking_session",
            exam.session_id,
            usage.source_entity_id if usage and usage.source_entity_id else exam.session_id,
            "speaking",
        )
        exam.status = SpeakingExamState.EVALUATING
        await db.flush()
