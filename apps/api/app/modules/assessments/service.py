import asyncio
import datetime
import hashlib
import uuid
from types import SimpleNamespace
from typing import Any

import structlog
from sqlalchemy import ColumnElement, and_, desc, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.models import AssessmentVersion, QuestionVersion
from app.modules.assessments import timing
from app.modules.assessments.candidate_context import assembly_key
from app.modules.assessments.diagnostic_policy import RESUME_HOURS, entry_state
from app.modules.assessments.diagnostic_report import (
    DIAGNOSTIC_PRACTICE_THRESHOLD,
    build_diagnostic_report,
    delivered_revision_questions,
    delivery_pin,
    load_diagnostic_result_questions,
)
from app.modules.assessments.diagnostic_service import (
    DIAGNOSTIC_BANDS,
    delivered_only_view,
    delivered_outcome,
    diagnostic_pool_where,
    diagnostic_units,
    estimate_ability,
    item_logit,
    listening_bank_ready,
    load_delivered_items,
    load_diagnostic_candidates,
    question_skill_ids,
    select_next_question,
    should_stop,
)
from app.modules.assessments.enums import (
    AssessmentType,
    AttemptStatus,
)
from app.modules.assessments.models import (
    Assessment,
    AssessmentSection,
    AssessmentSectionQuestion,
    Attempt,
    AttemptAnswer,
    AttemptDeliveredItem,
    AttemptScore,
    GuestSession,
    Question,
    QuestionSkillTag,
    Skill,
)
from app.modules.assessments.schemas import (
    AdaptiveDiagnosticConfig,
    AnswerSubmitRequest,
    DiagnosticFormat,
    DiagnosticNextResponse,
    DiagnosticProgressResponse,
    QuestionStudentResponse,
)
from app.modules.assessments.scoring import ScoringEngine
from app.modules.learning.enums import RecommendationStatus
from app.modules.learning.models import Exercise, ExerciseSkill, Recommendation, SkillAssessment
from app.modules.learning.service import LearningService
from app.modules.users.models import User, UserRole

logger = structlog.get_logger("tef-api.assessments")


def _ensure_utc(dt: datetime.datetime | None) -> datetime.datetime | None:
    """Ensure datetime is timezone-aware in UTC (normalizes offset-naive SQLite datetimes)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.UTC)
    return dt


def _attempt_owner_filter(
    *,
    user_id: uuid.UUID | None,
    guest_session_id: uuid.UUID | None,
) -> ColumnElement[bool]:
    """Build the ownership predicate for attempt queries (user XOR guest session)."""
    if user_id is not None:
        return Attempt.user_id == user_id
    if guest_session_id is not None:
        return Attempt.guest_session_id == guest_session_id
    raise AppException(
        message="An authenticated user or guest session is required",
        code="ATTEMPT_OWNER_REQUIRED",
        status_code=401,
    )


def _owns_attempt(
    attempt: Attempt,
    *,
    user_id: uuid.UUID | None,
    guest_session_id: uuid.UUID | None,
) -> bool:
    """Return True only when the attempt belongs to the supplied actor.

    A missing actor never matches a guest-owned attempt, so an unauthenticated
    caller cannot inherit ownership through ``None == None``.
    """
    if user_id is not None:
        return attempt.user_id == user_id
    if guest_session_id is not None:
        return attempt.guest_session_id == guest_session_id
    return False


def _diagnostic_has_authoritative_result(attempt: Attempt) -> bool:
    """Return True when an attempt is a scored, canonical diagnostic completion.

    A ``SUBMITTED`` attempt only counts as a usable diagnostic result when an
    authoritative ``AttemptScore`` row is present. This keeps eligibility from
    treating a submission that never produced a stored score as a completed
    diagnostic.
    """
    return (
        attempt.status == AttemptStatus.SUBMITTED
        and attempt.score is not None
        and attempt.score.estimated_level is not None
    )


def _owner_lock_key(namespace: int, owner_id: uuid.UUID) -> int:
    """Derive a stable signed 64-bit advisory-lock key for an owner.

    PostgreSQL advisory locks take ``bigint`` keys, so the owner UUID is hashed
    into a stable 64-bit integer and combined with a small namespace so
    unrelated lock families never collide.
    """
    digest = hashlib.blake2b(owner_id.bytes, digest_size=8).digest()
    value = int.from_bytes(digest, "big")
    # Fold into the signed 64-bit range expected by pg_advisory_xact_lock and
    # keep the namespace in the high bits to separate lock families.
    return (value & 0x7FFFFFFFFFFFFFFF) ^ ((namespace & 0xFFFF) << 47)


async def _acquire_owner_lock(
    db: AsyncSession,
    *,
    namespace: int,
    owner_id: uuid.UUID,
) -> None:
    """Serialize start/claim decisions for one owner within the transaction.

    Uses a transaction-scoped PostgreSQL advisory lock so concurrent requests
    across multiple application workers cannot double-decide eligibility for the
    same owner. On databases without advisory locks (SQLite tests) this is a
    no-op and the partial unique index remains the backstop.
    """
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return
    key = _owner_lock_key(namespace, owner_id)
    await db.execute(select(func.pg_advisory_xact_lock(key)))


class AssessmentService:
    """Manages assessment lifecycle, student attempts, answers, and scoring."""

    _submit_lock: asyncio.Lock = asyncio.Lock()

    @staticmethod
    async def list_assessments(
        db: AsyncSession,
        assessment_type: AssessmentType | None = None,
        diagnostic: bool | None = None,
        page: int = 1,
        page_size: int = 20,
        search: str | None = None,
        level: str | None = None,
        duration: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        """List published assessments with section and question counts."""
        stmt = (
            select(Assessment)
            .where(Assessment.is_published.is_(True))
            .options(selectinload(Assessment.sections).selectinload(AssessmentSection.questions))
            .order_by(Assessment.created_at.desc())
        )

        if assessment_type:
            stmt = stmt.where(Assessment.assessment_type == assessment_type)
        if diagnostic is not None:
            stmt = stmt.where(Assessment.is_diagnostic.is_(diagnostic))

        if search:
            stmt = stmt.where(
                or_(
                    Assessment.title.icontains(search, autoescape=True),
                    Assessment.description.icontains(search, autoescape=True),
                )
            )
        if level:
            stmt = stmt.where(
                select(AssessmentSectionQuestion.question_id)
                .join(AssessmentSection)
                .join(Question, Question.id == AssessmentSectionQuestion.question_id)
                .outerjoin(
                    QuestionVersion,
                    QuestionVersion.id == AssessmentSectionQuestion.question_version_id,
                )
                .where(
                    AssessmentSection.assessment_id == Assessment.id,
                    func.coalesce(QuestionVersion.level, Question.level) == level,
                )
                .exists()
            )
        if duration == "short":
            stmt = stmt.where(Assessment.duration_seconds < 2700)
        elif duration == "medium":
            stmt = stmt.where(
                Assessment.duration_seconds >= 2700, Assessment.duration_seconds <= 3600
            )
        elif duration == "long":
            stmt = stmt.where(Assessment.duration_seconds > 3600)

        total = (
            await db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
        )

        # Apply pagination
        offset = (page - 1) * page_size
        stmt = stmt.offset(offset).limit(page_size)
        result = await db.execute(stmt)
        assessments = result.scalars().all()

        revisions = (
            await db.execute(
                select(
                    AssessmentSectionQuestion.assessment_section_id,
                    AssessmentSectionQuestion.question_id,
                    QuestionVersion.level,
                    QuestionVersion.points,
                )
                .join(AssessmentSection)
                .join(
                    QuestionVersion,
                    QuestionVersion.id == AssessmentSectionQuestion.question_version_id,
                )
                .where(
                    AssessmentSection.assessment_id.in_(
                        [assessment.id for assessment in assessments]
                    )
                )
            )
        ).all()
        pinned = {
            (section_id, question_id): (level, points)
            for section_id, question_id, level, points in revisions
        }
        items: list[dict[str, Any]] = []
        for a in assessments:
            q_count = sum(len(s.questions) for s in a.sections)
            t_points = sum(
                pinned.get((section.id, q.id), (q.level, q.points))[1]
                for section in a.sections
                for q in section.questions
            )
            levels = {
                pinned.get((section.id, q.id), (q.level, q.points))[0]
                for section in a.sections
                for q in section.questions
            }
            if a.template_config:
                cells = a.template_config["cells"]
                q_count = sum(c["count"] for c in cells)
                t_points = q_count
                levels = {c["level"] for c in cells if c.get("level")}
            items.append(
                {
                    "id": a.id,
                    "title": a.title,
                    "description": a.description,
                    "assessment_type": a.assessment_type,
                    "duration_seconds": a.duration_seconds,
                    "estimated_completion_time_minutes": max(1, round(a.duration_seconds / 60)),
                    "level": "–".join(sorted(levels)) or "Non précisé",
                    "navigation_policy": a.navigation_policy,
                    "scoring_policy": a.scoring_policy,
                    "max_attempts": a.max_attempts,
                    "pass_percentage": a.pass_percentage,
                    "section_count": len({c["section"] for c in a.template_config["cells"]})
                    if a.template_config
                    else len(a.sections),
                    "question_count": q_count,
                    "is_diagnostic": a.is_diagnostic,
                    "total_points": t_points,
                }
            )

        return items, total

    @staticmethod
    async def get_assessment_for_taking(
        db: AsyncSession,
        assessment_id: uuid.UUID,
        current_user_id: uuid.UUID | None = None,
    ) -> Any:
        """Fetch assessment with sections and questions for student taking (hiding answers)."""
        can_read: ColumnElement[bool] = Assessment.is_published.is_(True)
        if current_user_id is not None:
            can_read = or_(
                can_read,
                select(Attempt.id)
                .where(Attempt.assessment_id == Assessment.id, Attempt.user_id == current_user_id)
                .exists(),
            )
        stmt = (
            select(Assessment)
            .where(Assessment.id == assessment_id, can_read)
            .options(
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.options),
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.skill_tags),
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.stimulus),
            )
        )
        result = await db.execute(stmt)
        assessment = result.scalar_one_or_none()
        if not assessment:
            raise AppException(
                message="Assessment not found",
                code="ASSESSMENT_NOT_FOUND",
                status_code=404,
            )
        from app.modules.assessments.publication_views import section_views

        values = {
            column.key: getattr(assessment, column.key) for column in Assessment.__table__.columns
        }
        active = None
        if assessment.template_config:
            active = await db.scalar(
                select(Attempt).where(
                    Attempt.assessment_id == assessment.id,
                    Attempt.user_id == current_user_id,
                    Attempt.status == AttemptStatus.STARTED,
                    Attempt.expires_at > timing.now_utc(),
                )
            )
        sections = await section_views(db, assessment, student=True, attempt=active)
        cells = (assessment.template_config or {}).get("cells", [])
        levels = {question.level for section in sections for question in section.questions}
        if cells:
            levels = {c["level"] for c in cells if c.get("level")}
        return SimpleNamespace(
            **values,
            planned_question_count=sum(c["count"] for c in cells) if cells else None,
            level="–".join(sorted(levels)) or ("Variable" if cells else "Non précisé"),
            sections=sections,
            estimated_completion_time_minutes=max(1, round(assessment.duration_seconds / 60)),
        )

    @staticmethod
    async def get_published_diagnostic(db: AsyncSession) -> Assessment:
        """Return the most recent published adaptive diagnostic (public entry point)."""
        assessment = await db.scalar(
            select(Assessment)
            .where(
                Assessment.is_published.is_(True),
                Assessment.is_diagnostic.is_(True),
                Assessment.assessment_type == AssessmentType.READING,
            )
            .order_by(Assessment.created_at.desc())
        )
        if not assessment:
            raise AppException(
                message="No public diagnostic is currently available",
                code="DIAGNOSTIC_NOT_AVAILABLE",
                status_code=404,
            )
        return assessment

    @staticmethod
    async def claim_guest_attempts(
        db: AsyncSession,
        *,
        user_id: uuid.UUID,
        guest_session_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Link the validated guest session's diagnostic attempts to an account.

        Ownership is derived strictly server-side: the caller has already
        validated the HttpOnly guest cookie, and this method re-reads and locks
        the guest session by primary key. No browser-supplied attempt id or user
        id is trusted. The transfer is atomic within the request transaction and
        preserves the ``ck_attempts_single_owner`` invariant at every boundary.

        Returns a minimal outcome describing what the client should do next.
        Never returns scores or answers.
        """
        now = timing.now_utc()

        # Serialize the whole claim against concurrent starts/completions for
        # the same account so eligibility is decided on a stable snapshot.
        await _acquire_owner_lock(db, namespace=1, owner_id=user_id)

        await _acquire_owner_lock(db, namespace=1, owner_id=guest_session_id)
        # Serialize concurrent claims for the same guest session on the row lock.
        guest_session = await db.scalar(
            select(GuestSession).where(GuestSession.id == guest_session_id).with_for_update()
        )
        if guest_session is None:
            raise AppException(
                message="Guest session is invalid",
                code="GUEST_SESSION_INVALID",
                status_code=401,
            )
        session_exp = _ensure_utc(guest_session.expires_at)
        if session_exp and session_exp <= now:
            raise AppException(
                message="Guest session has expired. Please start a new diagnostic.",
                code="GUEST_SESSION_EXPIRED",
                status_code=401,
            )

        guest_attempts = list(
            (
                await db.execute(
                    select(Attempt)
                    .where(Attempt.guest_session_id == guest_session_id)
                    .options(
                        selectinload(Attempt.answers),
                        selectinload(Attempt.score),
                    )
                    .order_by(Attempt.created_at)
                    .with_for_update()
                )
            )
            .scalars()
            .all()
        )
        if not guest_attempts:
            return {
                "claimed": False,
                "outcome": "no_attempt",
                "attempt_id": None,
                "status": None,
                "resumable": False,
                "has_results": False,
            }

        # Deterministically process only the newest guest attempt; older guest
        # attempts for the same assessment are resolved as superseded history.
        primary = guest_attempts[-1]
        assessment_id = primary.assessment_id

        account_attempts = list(
            (
                await db.execute(
                    select(Attempt)
                    .where(
                        Attempt.user_id == user_id,
                        Attempt.assessment_id == assessment_id,
                    )
                    .options(selectinload(Attempt.score))
                )
            )
            .scalars()
            .all()
        )
        account_active = next(
            (
                a
                for a in account_attempts
                if a.status in (AttemptStatus.CREATED, AttemptStatus.STARTED)
            ),
            None,
        )
        policy = await entry_state(
            db, assessment_id=assessment_id, user_id=user_id, guest_session_id=None
        )
        if account_active is None and policy["active_attempt_id"] is not None:
            account_active = await db.scalar(
                select(Attempt)
                .where(Attempt.id == policy["active_attempt_id"])
                .options(selectinload(Attempt.score))
            )
        account_completed = (
            await db.scalar(
                select(Attempt)
                .where(Attempt.id == policy["last_result_id"])
                .options(selectinload(Attempt.score))
            )
            if policy["last_result_id"]
            else None
        )

        # Resolve expired-but-still-active guest attempts to their terminal
        # status before deciding, so an abandoned timer never masquerades as a
        # resumable diagnostic.
        exp = _ensure_utc(primary.expires_at)
        if primary.status == AttemptStatus.STARTED and exp and now >= exp:
            await AssessmentService.submit_attempt(
                db=db,
                attempt_id=primary.id,
                current_user_id=None,
                guest_session_id=guest_session_id,
            )
            # submit_attempt re-selects the attempt with a row lock but without
            # eager relationship options, so re-load it here with answers/score
            # eagerly to avoid a lazy load outside the greenlet context.
            primary = (
                await db.execute(
                    select(Attempt)
                    .where(Attempt.id == primary.id)
                    .options(
                        selectinload(Attempt.answers),
                        selectinload(Attempt.score),
                    )
                )
            ).scalar_one()

        guest_completed = _diagnostic_has_authoritative_result(primary)
        guest_active = primary.status in (AttemptStatus.CREATED, AttemptStatus.STARTED)

        claimed = False
        replay_needed = False
        resumable = False
        has_results = False
        outcome: str

        if guest_active and account_active is not None:
            # Case A duplicate: keep the account-owned attempt canonical and
            # abandon the guest in-flight attempt so no ownerless/duplicate row
            # survives the partial unique index.
            primary.status = AttemptStatus.ABANDONED
            await db.flush()
            outcome = "account_active_preserved"
            resumable = True
        elif guest_active and account_completed is not None:
            # Case C: account already has a canonical completed diagnostic.
            # Preserve it and record the guest attempt as abandoned history.
            primary.status = AttemptStatus.ABANDONED
            primary.user_id = user_id
            primary.guest_session_id = None
            await db.flush()
            outcome = "account_completed_preserved"
            claimed = True
            has_results = True
        elif guest_active:
            # Case A: transfer ownership; the student resumes the same attempt.
            primary.user_id = user_id
            primary.guest_session_id = None
            await db.flush()
            outcome = "transferred_active"
            claimed = True
            resumable = True
        elif guest_completed and account_completed is None:
            # Case B: transfer the completed scored attempt and replay learning.
            primary.user_id = user_id
            primary.guest_session_id = None
            await db.flush()
            outcome = "transferred_completed"
            claimed = True
            has_results = True
            replay_needed = True
        elif guest_completed:
            # Case D: account already assessed. Preserve canonical result and
            # add the guest attempt to the account's history, without authorizing
            # a retake.
            primary.user_id = user_id
            primary.guest_session_id = None
            primary.status = AttemptStatus.ABANDONED
            await db.flush()
            outcome = "account_completed_preserved"
            claimed = True
            has_results = True
        else:
            # Case E: terminal states (expired/abandoned) without a score are
            # linked as history only when they carry persisted answers; otherwise
            # they are left untouched so no fabricated result appears.
            if primary.answers:
                primary.user_id = user_id
                primary.guest_session_id = None
                await db.flush()
                outcome = "linked_as_history"
                claimed = True
            else:
                outcome = "no_attempt"

        # Absorb any older guest attempts for the same assessment so the guest
        # session cannot retain duplicate history after the claim.
        for stale in guest_attempts[:-1]:
            if stale.user_id is not None or stale.guest_session_id is None:
                continue
            if account_completed is not None and stale.status == AttemptStatus.SUBMITTED:
                stale.status = AttemptStatus.ABANDONED
            if stale.status in (AttemptStatus.CREATED, AttemptStatus.STARTED):
                stale.status = AttemptStatus.ABANDONED
            stale.user_id = user_id
            stale.guest_session_id = None
            await db.flush()
            if _diagnostic_has_authoritative_result(stale):
                await AssessmentService._replay_learning_for_claimed_attempt(
                    db, attempt=stale, user_id=user_id
                )

        from app.modules.billing.assessment_usage import record_diagnostic

        for linked in guest_attempts:
            if linked.user_id == user_id and linked.status == AttemptStatus.SUBMITTED:
                await record_diagnostic(db, linked)
        if outcome == "account_completed_preserved" and account_completed is not None:
            delivered = await load_delivered_items(db, primary.id)
            if delivered:
                delivered[-1].selection_meta = {
                    **(delivered[-1].selection_meta or {}),
                    "canonical_result_id": str(account_completed.id),
                }
                await db.flush()

        if replay_needed:
            await AssessmentService._replay_learning_for_claimed_attempt(
                db=db, attempt=primary, user_id=user_id
            )

        logger.info(
            "guest_attempt_claim_resolved",
            outcome=outcome,
            claimed=claimed,
            attempt_status=primary.status.value,
            replay_needed=replay_needed,
        )

        return {
            "claimed": claimed,
            "outcome": outcome,
            "attempt_id": account_completed.id
            if outcome == "account_completed_preserved" and account_completed
            else primary.id,
            "status": account_completed.status
            if outcome == "account_completed_preserved" and account_completed
            else primary.status,
            "resumable": resumable,
            "has_results": has_results,
        }

    @staticmethod
    async def _replay_learning_for_claimed_attempt(
        db: AsyncSession,
        *,
        attempt: Attempt,
        user_id: uuid.UUID,
    ) -> None:
        """Replay learning processing for a completed, newly claimed attempt.

        Uses the same idempotency anchor as the live submission path
        (``SkillAssessment.source_id``): a repeated claim finds the existing
        snapshot and returns without duplicating rows. Scores are re-derived
        from persisted answers with the shared scoring engine so the replay
        never fabricates a result.
        """
        now = timing.now_utc()

        if attempt.status != AttemptStatus.SUBMITTED:
            # Never generate completion learning rows for an incomplete attempt.
            return

        existing = await db.scalar(
            select(SkillAssessment.id)
            .where(
                SkillAssessment.source_id == attempt.id,
                SkillAssessment.source_type == "assessment_attempt",
            )
            .limit(1)
        )
        if existing:
            return

        assessment_stmt = (
            select(Assessment)
            .where(Assessment.id == attempt.assessment_id)
            .options(
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.options),
                selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.skill_tags),
            )
        )
        assessment = (await db.execute(assessment_stmt)).scalar_one()

        answers = list(
            (
                await db.execute(
                    select(AttemptAnswer)
                    .where(AttemptAnswer.attempt_id == attempt.id)
                    .options(selectinload(AttemptAnswer.question_version))
                )
            )
            .scalars()
            .all()
        )

        grade_view: Any = assessment
        estimated_level_override: str | None = None
        if assessment.is_diagnostic:
            delivered_items = await load_delivered_items(db, attempt.id)
            grade_view = delivered_only_view(
                assessment, await delivered_revision_questions(db, delivered_items)
            )
            estimated_level_override = await db.scalar(
                select(AttemptScore.estimated_level).where(AttemptScore.attempt_id == attempt.id)
            )

        if not assessment.is_diagnostic:
            from app.modules.assessments.publication_views import fixed_grade_view

            grade_view = await fixed_grade_view(db, assessment, attempt)
        score_result = ScoringEngine.calculate_score(assessment=grade_view, answers=answers)
        if estimated_level_override is not None:
            score_result.estimated_level = estimated_level_override

        await LearningService.process_assessment_submission(
            db=db,
            attempt=attempt,
            assessment=grade_view,
            score_result=score_result,
        )

        logger.info(
            "guest_attempt_learning_replayed",
            attempt_id=str(attempt.id),
            user_id=str(user_id),
            replayed_at=now.isoformat(),
        )

    @staticmethod
    async def create_attempt(
        db: AsyncSession,
        assessment_id: uuid.UUID,
        user_id: uuid.UUID | None = None,
        guest_session_id: uuid.UUID | None = None,
        *,
        diagnostic_format: DiagnosticFormat = "ce",
        reservation_reference: str | None = None,
        expected_version: int | None = None,
        confirmed_quote: str | None = None,
    ) -> Attempt:
        """Start a new assessment attempt and set authoritative server-side timestamps.

        Exactly one owner must be provided: an authenticated ``user_id`` or an
        anonymous ``guest_session_id``.
        """
        from app.modules.billing.assessment_usage import reserve_test
        from app.modules.billing.learning_access import LearningAccess
        from app.modules.learning.simulations import assessment_quote

        if (user_id is None) == (guest_session_id is None):
            raise AppException(
                message="Exactly one attempt owner is required",
                code="ATTEMPT_OWNER_REQUIRED",
                status_code=401,
            )
        if user_id:
            await db.scalar(select(User.id).where(User.id == user_id).with_for_update())
        digest = None
        if confirmed_quote is not None:
            from app.modules.billing.assessment_quotes import confirmation_id

            digest = confirmation_id(confirmed_quote)
            replay = await db.scalar(
                select(Attempt)
                .where(
                    Attempt.user_id == user_id,
                    Attempt.assessment_id == assessment_id,
                    Attempt.confirmation_id == digest,
                )
                .options(selectinload(Attempt.answers))
            )
            if replay is not None:
                return replay
        owner_filter = _attempt_owner_filter(user_id=user_id, guest_session_id=guest_session_id)
        assessment = await db.get(Assessment, assessment_id)
        if assessment is not None:
            # Re-read under the lock without expiring already-loaded section trees.
            await db.refresh(
                assessment,
                attribute_names=[column.key for column in Assessment.__table__.columns],
                with_for_update={"read": True},
            )
        if assessment is not None and guest_session_id and not assessment.is_diagnostic:
            raise AppException("Authentification requise.", "ATTEMPT_OWNER_REQUIRED", 401)
        if assessment is not None and not assessment.is_published and not reservation_reference:
            active = await db.scalar(
                select(Attempt)
                .where(
                    Attempt.assessment_id == assessment_id,
                    owner_filter,
                    Attempt.status == AttemptStatus.STARTED,
                    Attempt.expires_at > timing.now_utc(),
                )
                .options(selectinload(Attempt.answers))
            )
            if active is not None:
                return active
            assessment = None
        if not assessment:
            raise AppException(
                message="Assessment not found or not published",
                code="ASSESSMENT_NOT_FOUND",
                status_code=404,
            )
        if confirmed_quote is not None:
            await assessment_quote(db, await db.get(User, user_id), assessment_id, confirmed_quote)
        reservation = None
        if reservation_reference:
            from app.modules.billing.learning_access_models import LearningUsage
            from app.modules.learning.journey_models import SimulationPart, SimulationRun

            reservation = await db.scalar(
                select(LearningUsage)
                .join(SimulationPart, SimulationPart.usage_reference == LearningUsage.reference)
                .join(SimulationRun, SimulationRun.id == SimulationPart.simulation_id)
                .where(
                    SimulationRun.user_id == user_id,
                    SimulationRun.closed_at.is_(None),
                    SimulationRun.reservation_deadline > timing.now_utc(),
                    SimulationPart.kind == "comprehension",
                    SimulationPart.activity_id.is_(None),
                    SimulationPart.content_id == assessment_id,
                    SimulationPart.content_version == expected_version,
                    LearningUsage.target_id.is_(None),
                    LearningUsage.user_id == user_id,
                    LearningUsage.feature == "mock_tests",
                    LearningUsage.reference == reservation_reference,
                    LearningUsage.status == "reserved",
                )
                .with_for_update(of=LearningUsage)
            )
            if (
                not reservation
                or assessment.is_diagnostic
                or assessment.assessment_type != AssessmentType.MIXED
            ):
                raise AppException(
                    "Réservation indisponible.", "SIMULATION_RESERVATION_UNAVAILABLE", 409
                )

        # Serialize the resume/quota/insert decision per owner so two workers
        # cannot independently conclude "no active attempt" and both insert.
        # The partial unique index remains the last-resort backstop.
        lock_owner = user_id if user_id is not None else guest_session_id
        if lock_owner is not None:
            await _acquire_owner_lock(db, namespace=1, owner_id=lock_owner)

        now = timing.now_utc()

        # Resume the single in-flight attempt before applying the attempt quota:
        # a page refresh must never consume or be blocked by the attempt limit.
        existing_active = await db.scalar(
            select(Attempt)
            .where(
                Attempt.assessment_id == assessment_id,
                owner_filter,
                Attempt.status == AttemptStatus.STARTED,
            )
            .options(selectinload(Attempt.answers))
        )
        if existing_active:
            exp = _ensure_utc(existing_active.expires_at)
            if exp and now < exp:
                if reservation and reservation.target_id != existing_active.id:
                    raise AppException(
                        "Terminez la tentative de lecture et écoute déjà en cours.",
                        "SIMULATION_ATTEMPT_ACTIVE",
                        409,
                    )
                logger.info(
                    "resuming_active_attempt",
                    attempt_id=str(existing_active.id),
                    user_id=str(user_id) if user_id else None,
                    has_guest_owner=guest_session_id is not None,
                )
                return existing_active
            else:
                # Expire previous attempt and auto-finalize
                await AssessmentService.submit_attempt(
                    db=db,
                    attempt_id=existing_active.id,
                    current_user_id=existing_active.user_id,
                    guest_session_id=existing_active.guest_session_id,
                )

        if assessment.is_diagnostic:
            state = await entry_state(
                db, assessment_id=assessment_id, user_id=user_id, guest_session_id=guest_session_id
            )
            if state["active_attempt_id"]:
                resumable = await db.scalar(
                    select(Attempt)
                    .where(Attempt.id == state["active_attempt_id"])
                    .options(selectinload(Attempt.answers))
                )
                if resumable is not None:
                    return resumable
            if state["attempts_remaining"] == 0:
                raise AppException(
                    message="Vous avez terminé vos deux diagnostics.",
                    code="DIAGNOSTIC_ATTEMPTS_EXHAUSTED",
                    status_code=409,
                )
            config = AdaptiveDiagnosticConfig.from_assessment(assessment.adaptive_config)
            pool_size = (
                await db.scalar(
                    select(func.count())
                    .select_from(Question)
                    .where(*diagnostic_pool_where(), Question.status == "published")
                )
                or 0
            )
            if pool_size < config.min_items:
                raise AppException(
                    message="Le diagnostic est temporairement indisponible : la banque doit être complétée.",
                    code="DIAGNOSTIC_BANK_INSUFFICIENT",
                    status_code=409,
                )

            if diagnostic_format == "ce_co" and not await listening_bank_ready(db, config):
                raise AppException(
                    "Les questions audio du diagnostic ne sont pas encore disponibles.",
                    "DIAGNOSTIC_LISTENING_UNAVAILABLE",
                    409,
                )

        # Ordinary assessment quotas also count unfinished attempts.
        if not assessment.is_diagnostic and assessment.max_attempts is not None:
            from app.modules.billing.learning_access_models import LearningUsage

            failed = select(LearningUsage.id).where(
                LearningUsage.target_id == Attempt.id,
                LearningUsage.user_id == Attempt.user_id,
                LearningUsage.feature == "mock_tests",
                LearningUsage.status == "released",
                LearningUsage.assessment_terms["outcome"].as_string() == "delivery_failure",
            )
            attempt_count_stmt = select(func.count(Attempt.id)).where(
                ~failed.exists(),
                Attempt.assessment_id == assessment_id,
                owner_filter,
            )
            count = await db.scalar(attempt_count_stmt) or 0
            if count >= assessment.max_attempts:
                raise AppException(
                    message="Maximum allowed attempts reached for this assessment",
                    code="MAX_ATTEMPTS_REACHED",
                    status_code=400,
                )

        learner = None
        if user_id and not assessment.is_diagnostic and reservation is None:
            from app.core.config import settings

            learner = await db.get(User, user_id)
            if (
                settings.LEARNING_PAID_PACKAGES_ENABLED
                and assessment.assessment_type != AssessmentType.MIXED
                and learner is not None
                and learner.role != UserRole.ADMIN
                and not await LearningAccess.membership(db, user_id)
            ):
                raise AppException(
                    "Le test blanc inclus dans Gratuit combine la lecture et l’écoute.",
                    "FREE_MIXED_MOCK_REQUIRED",
                    402,
                )

        # Identify authoritative published AssessmentVersion snapshot
        version_query = select(AssessmentVersion).where(
            AssessmentVersion.assessment_id == assessment_id
        )
        if expected_version is not None:
            version_query = version_query.where(AssessmentVersion.version == expected_version)
        latest_version = await db.scalar(version_query.order_by(AssessmentVersion.version.desc()))
        if expected_version is not None and latest_version is None:
            raise AppException(
                "La version réservée est indisponible.", "SIMULATION_CONTENT_CHANGED", 409
            )
        version_id = latest_version.id if latest_version else None
        version_num = latest_version.version if latest_version else assessment.version

        form = None
        playback = []
        if assessment.template_config or (latest_version and latest_version.template_config):
            from .template_service import freeze_form

            form = await freeze_form(db, assessment, latest_version, user_id)
        elif latest_version and not assessment.is_diagnostic:
            from .playback_schedule import fixed_schedule

            playback = await fixed_schedule(
                db, latest_version.sections_snapshot, latest_version.duration_seconds
            )
        # Initialize fresh attempt with server-controlled clock
        started_at = timing.now_utc()
        expires_at = started_at + (
            datetime.timedelta(hours=RESUME_HOURS)
            if assessment.is_diagnostic
            else datetime.timedelta(
                seconds=latest_version.duration_seconds
                if latest_version
                else assessment.duration_seconds
            )
        )

        new_attempt = Attempt(
            timing_snapshot={
                "profile": "diagnostic-resume-v1"
                if assessment.is_diagnostic
                else "practice-countdown-v1",
                "duration_seconds": int((expires_at - started_at).total_seconds()),
                "playback_events": playback,
            },
            form_snapshot=form,
            confirmation_id=digest,
            diagnostic_format=diagnostic_format if assessment.is_diagnostic else None,
            assessment_id=assessment_id,
            assessment_version_id=version_id,
            assessment_version=version_num,
            user_id=user_id,
            guest_session_id=guest_session_id,
            status=AttemptStatus.STARTED,
            started_at=started_at,
            expires_at=expires_at,
        )
        async with db.begin_nested():
            try:
                async with db.begin_nested():
                    db.add(new_attempt)
                    await db.flush()
            except IntegrityError:
                # The savepoint rolls back only the conflicting insert.
                winner = await db.scalar(
                    select(Attempt)
                    .where(
                        Attempt.assessment_id == assessment_id,
                        owner_filter,
                        Attempt.status.in_((AttemptStatus.CREATED, AttemptStatus.STARTED)),
                    )
                    .options(selectinload(Attempt.answers))
                )
                if winner is None:
                    raise
                logger.info(
                    "concurrent_attempt_start_resolved",
                    attempt_id=str(winner.id),
                    has_guest_owner=guest_session_id is not None,
                )
                return winner

            if form:
                from .template_service import log_form

                log_form(db, new_attempt)
                await db.flush()
            if reservation:
                reservation.target_id = new_attempt.id
                reservation.status = "consumed"
                await db.flush()
            elif learner:
                quote = await assessment_quote(db, learner, assessment_id, confirmed_quote)
                await reserve_test(db, learner, new_attempt, assessment, quote)

        # Reload with answers relationship populated
        result = await db.execute(
            select(Attempt)
            .where(Attempt.id == new_attempt.id)
            .options(selectinload(Attempt.answers))
        )
        attempt = result.scalar_one()

        logger.info(
            "attempt_started",
            attempt_id=str(attempt.id),
            assessment_id=str(assessment_id),
            version_id=str(version_id) if version_id else None,
            user_id=str(user_id),
            expires_at=expires_at.isoformat(),
        )
        return attempt

    @staticmethod
    async def get_attempt(
        db: AsyncSession,
        attempt_id: uuid.UUID,
        current_user_id: uuid.UUID | None = None,
        is_admin: bool = False,
        guest_session_id: uuid.UUID | None = None,
    ) -> Attempt:
        """Retrieve attempt state and check for server-side expiration."""
        stmt = (
            select(Attempt).where(Attempt.id == attempt_id).options(selectinload(Attempt.answers))
        )
        result = await db.execute(stmt)
        attempt = result.scalar_one_or_none()
        if not attempt:
            raise AppException(
                message="Attempt not found",
                code="ATTEMPT_NOT_FOUND",
                status_code=404,
            )

        if not is_admin and not _owns_attempt(
            attempt, user_id=current_user_id, guest_session_id=guest_session_id
        ):
            raise AppException(
                message="You do not have permission to access this attempt",
                code="FORBIDDEN_RESOURCE",
                status_code=403,
            )

        # Automatic expiry check
        now = timing.now_utc()
        exp = _ensure_utc(attempt.expires_at)
        if attempt.status == AttemptStatus.STARTED and exp and now >= exp:
            await AssessmentService.submit_attempt(
                db=db,
                attempt_id=attempt.id,
                current_user_id=attempt.user_id,
                guest_session_id=attempt.guest_session_id,
            )
            # The locked re-read expires previously loaded relationships.
            await db.refresh(attempt, attribute_names=["answers"])
            logger.info("attempt_auto_expired", attempt_id=str(attempt.id))

        return attempt

    @staticmethod
    async def get_attempt_state(
        db: AsyncSession,
        attempt_id: uuid.UUID,
        current_user_id: uuid.UUID | None = None,
        is_admin: bool = False,
        guest_session_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        """Retrieve authoritative attempt synchronization state for taking/reconnecting."""
        stmt = (
            select(Attempt)
            .where(Attempt.id == attempt_id)
            .options(
                selectinload(Attempt.answers),
                selectinload(Attempt.assessment)
                .selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions),
            )
        )
        result = await db.execute(stmt)
        attempt = result.scalar_one_or_none()
        if not attempt:
            raise AppException(
                message="Attempt not found",
                code="ATTEMPT_NOT_FOUND",
                status_code=404,
            )

        if not is_admin and not _owns_attempt(
            attempt, user_id=current_user_id, guest_session_id=guest_session_id
        ):
            raise AppException(
                message="You do not have permission to access this attempt",
                code="FORBIDDEN_RESOURCE",
                status_code=403,
            )

        now = timing.now_utc()
        exp = _ensure_utc(attempt.expires_at)
        is_expired = bool(exp and now >= exp)

        if attempt.status == AttemptStatus.STARTED and is_expired:
            await AssessmentService.submit_attempt(
                db=db,
                attempt_id=attempt_id,
                current_user_id=attempt.user_id,
                guest_session_id=attempt.guest_session_id,
            )
            attempt = (
                await db.execute(stmt.execution_options(populate_existing=True))
            ).scalar_one()

        remaining = 0
        if not is_expired and exp and exp > now and attempt.status == AttemptStatus.STARTED:
            remaining = timing.remaining(exp, now)

        answers_map: dict[str, Any] = {}
        for a in attempt.answers:
            if a.response_payload is not None:
                answers_map[str(a.question_id)] = a.response_payload
            elif a.selected_option_id:
                answers_map[str(a.question_id)] = str(a.selected_option_id)
            elif a.selected_option_ids:
                answers_map[str(a.question_id)] = a.selected_option_ids
            elif a.text_response:
                answers_map[str(a.question_id)] = a.text_response

        total_q = (
            len(attempt.form_snapshot["items"])
            if attempt.form_snapshot
            else sum(len(s.questions) for s in attempt.assessment.sections)
            if attempt.assessment
            else 0
        )

        return {
            "attempt_id": attempt.id,
            "current_question_index": attempt.current_question_index,
            "assessment_id": attempt.assessment_id,
            "assessment_version_id": attempt.assessment_version_id,
            "user_id": attempt.user_id,
            "student_id": attempt.user_id,
            "status": attempt.status,
            "started_at": _ensure_utc(attempt.started_at),
            "expires_at": exp,
            "timing_profile": (attempt.timing_snapshot or {}).get("profile", "legacy"),
            "server_time": now,
            "remaining_seconds": remaining,
            "is_expired": is_expired
            or attempt.status in (AttemptStatus.EXPIRED, AttemptStatus.SUBMITTED),
            "answered_count": len(attempt.answers),
            "total_questions": total_q,
            "answers": answers_map,
        }

    @staticmethod
    async def navigate_attempt(
        db: AsyncSession, attempt_id: uuid.UUID, user_id: uuid.UUID, question_index: int
    ) -> None:
        attempt = await db.scalar(
            select(Attempt)
            .where(Attempt.id == attempt_id)
            .options(selectinload(Attempt.assessment))
            .with_for_update()
        )
        if attempt is None:
            raise AppException("Tentative introuvable.", "ATTEMPT_NOT_FOUND", 404)
        if not _owns_attempt(attempt, user_id=user_id, guest_session_id=None):
            raise AppException("Accès refusé.", "FORBIDDEN_RESOURCE", 403)
        exp = _ensure_utc(attempt.expires_at)
        if attempt.status != AttemptStatus.STARTED or (exp and exp <= timing.now_utc()):
            raise AppException("Cette tentative est terminée.", "ATTEMPT_EXPIRED", 409)
        if attempt.assessment.is_diagnostic:
            raise AppException("Utilisez le parcours diagnostic.", "DIAGNOSTIC_NAVIGATION", 409)
        count = (
            await db.scalar(
                select(func.count())
                .select_from(AssessmentSectionQuestion)
                .join(AssessmentSection)
                .where(AssessmentSection.assessment_id == attempt.assessment_id)
            )
            or 0
        )
        if attempt.form_snapshot:
            count = len(attempt.form_snapshot["items"])
        if question_index >= count:
            raise AppException("Question introuvable.", "INVALID_QUESTION", 422)
        if attempt.assessment.navigation_policy.value == "linear" and question_index not in (
            attempt.current_question_index,
            attempt.current_question_index + 1,
        ):
            raise AppException(
                "Avancez une question à la fois, sans retour en arrière.", "QUESTION_LOCKED", 409
            )
        attempt.current_question_index = question_index
        await db.flush()

    @staticmethod
    def _diagnostic_progress(
        *,
        answered_count: int,
        delivered_count: int,
        config: AdaptiveDiagnosticConfig,
    ) -> DiagnosticProgressResponse:
        return DiagnosticProgressResponse(
            answered_count=answered_count,
            delivered_count=delivered_count,
            min_items=config.min_items,
            max_items=config.max_items,
        )

    @staticmethod
    async def diagnostic_next(
        db: AsyncSession,
        attempt_id: uuid.UUID,
        current_user_id: uuid.UUID | None = None,
        guest_session_id: uuid.UUID | None = None,
    ) -> DiagnosticNextResponse:
        """Deliver the next diagnostic question, resume a pending one, or finish.

        Idempotent: while a delivered question is unanswered, repeated calls
        return that same question (a page refresh never skips or repeats items).
        """
        stmt = (
            select(Attempt)
            .where(Attempt.id == attempt_id)
            .options(selectinload(Attempt.answers), selectinload(Attempt.assessment))
            .with_for_update()
        )
        attempt = (await db.execute(stmt)).scalar_one_or_none()
        if not attempt:
            raise AppException(
                message="Attempt not found",
                code="ATTEMPT_NOT_FOUND",
                status_code=404,
            )
        if not _owns_attempt(attempt, user_id=current_user_id, guest_session_id=guest_session_id):
            raise AppException(
                message="You do not have permission to access this attempt",
                code="FORBIDDEN_RESOURCE",
                status_code=403,
            )

        assessment = attempt.assessment
        if assessment is None or not assessment.is_diagnostic:
            raise AppException(
                message="This attempt is not an adaptive diagnostic",
                code="NOT_DIAGNOSTIC",
                status_code=400,
            )

        config = AdaptiveDiagnosticConfig.from_assessment(assessment.adaptive_config)
        delivered = await load_delivered_items(db, attempt.id)
        answer_map = {a.question_id: a for a in attempt.answers}
        answered_count = sum(1 for item in delivered if item.question_id in answer_map)

        modalities = (
            ("reading", "listening") if attempt.diagnostic_format == "ce_co" else ("reading",)
        )
        progress_config = config.model_copy(
            update={
                "min_items": config.min_items * len(modalities),
                "max_items": config.max_items * len(modalities),
            }
        )

        def finished_payload() -> DiagnosticNextResponse:
            return DiagnosticNextResponse(
                finished=True,
                expires_at=attempt.expires_at,
                question=None,
                order_index=None,
                progress=AssessmentService._diagnostic_progress(
                    answered_count=answered_count,
                    delivered_count=len(delivered),
                    config=progress_config,
                ),
            )

        now = timing.now_utc()
        exp = _ensure_utc(attempt.expires_at)
        if attempt.status in (
            AttemptStatus.SUBMITTED,
            AttemptStatus.EXPIRED,
            AttemptStatus.ABANDONED,
        ):
            return finished_payload()
        if exp and now >= exp:
            await AssessmentService.submit_attempt(
                db=db,
                attempt_id=attempt_id,
                current_user_id=current_user_id,
                guest_session_id=guest_session_id,
            )
            return finished_payload()

        def pending_payload(item):
            unit_id = (item.selection_meta or {}).get("unit_id")
            unit = [
                row
                for row in delivered
                if unit_id and (row.selection_meta or {}).get("unit_id") == unit_id
            ] or [item]
            current_question = QuestionStudentResponse.model_validate(
                (item.selection_meta or {}).get("question") or item.question
            )
            # A bank group controls delivery order; only explicit gap sets
            # belong to the same visible interaction.
            unit = (
                [
                    row
                    for row in unit
                    if ((row.selection_meta or {}).get("question") or {}).get("question_set_id")
                    == current_question.question_set_id
                ]
                if current_question.question_set_id
                else [item]
            )
            return DiagnosticNextResponse(
                finished=False,
                expires_at=attempt.expires_at,
                question=current_question,
                questions=[
                    QuestionStudentResponse.model_validate(
                        (row.selection_meta or {}).get("question") or row.question
                    )
                    for row in unit
                ],
                saved_answers={
                    str(row.question_id): str(answer_map[row.question_id].selected_option_id)
                    for row in unit
                    if row.question_id in answer_map
                },
                order_index=unit[0].order_index,
                progress=AssessmentService._diagnostic_progress(
                    answered_count=answered_count,
                    delivered_count=len(delivered),
                    config=progress_config,
                ),
            )

        # Resume the current interaction, including already validated blanks.
        for item in delivered:
            if item.question_id not in answer_map:
                return pending_payload(item)

        from app.modules.assessments.candidate_context import question_context

        excluded = {item.question_id for item in delivered}
        for modality in modalities:
            phase = [
                item
                for item in delivered
                if (item.selection_meta or {}).get("modality", "reading") == modality
            ]
            outcomes = [
                delivered_outcome(item, answer_map[item.question_id].selected_option_id)
                for item in phase
            ]
            theta, se = (
                estimate_ability(outcomes, config)
                if outcomes
                else (config.initial_theta, float("inf"))
            )
            if should_stop(
                answered_count=len(phase), standard_error=se, pool_exhausted=False, config=config
            ):
                continue
            pool = await load_diagnostic_candidates(db, excluded, modality)
            units, contexts = await diagnostic_units(
                db, pool, config.max_items - len(phase), config.min_items - len(phase)
            )
            covered_skills = {
                skill for item in phase for skill in question_skill_ids(item.question)
            }
            chosen = select_next_question(
                [q for unit in units.values() for q in unit],
                delivered_ids={item.question_id for item in phase},
                covered_skills=covered_skills,
                theta=theta,
                config=config,
            )
            if chosen is not None:
                unit = units[assembly_key(chosen, contexts)]
                bundle = contexts.get(str(chosen.id))
                stage = 1 if len(phase) < config.anchor_items else 2
                break
            if len(phase) < config.min_items:
                # An unpublished item may have reduced the pool mid-attempt.
                break
        else:
            chosen = None
        if chosen is None:
            await AssessmentService.submit_attempt(
                db=db,
                attempt_id=attempt_id,
                current_user_id=current_user_id,
                guest_session_id=guest_session_id,
            )
            return finished_payload()

        if bundle:
            positions = {m["id"]: i for i, m in enumerate(bundle["questions"])}
            unit.sort(key=lambda q: positions.get(str(q.id), len(positions)))
        if bundle and bundle.get("_version_id"):
            from app.modules.assessments.bank_models import QuestionGroupVersion

            selected_bundle = await db.get(QuestionGroupVersion, bundle["_version_id"])
            if selected_bundle is None:
                raise AppException("Missing diagnostic bundle", "DIAGNOSTIC_CONTENT_CHANGED", 409)
            for member in unit:
                contexts[str(member.id)] = selected_bundle.snapshot_payload

        # Fetch full documents and grading dependencies only for the chosen unit.
        full_questions = (
            await db.scalars(
                select(Question)
                .where(Question.id.in_([row.id for row in unit]))
                .order_by(Question.id)
                .with_for_update(of=Question)
                .options(
                    selectinload(Question.options),
                    selectinload(Question.skill_tags),
                    selectinload(Question.stimulus),
                )
                .execution_options(populate_existing=True)
            )
        ).all()
        selected = {question.id: question for question in full_questions}
        if any(
            row.id not in selected
            or selected[row.id].version != row.version
            or selected[row.id].status != "published"
            for row in unit
        ):
            raise AppException(
                "Le contenu a changé. Réessayez pour charger la question suivante.",
                "DIAGNOSTIC_CONTENT_CHANGED",
                409,
            )
        for candidate in unit:
            selected_question = selected[candidate.id]
            delivered_question = question_context(
                selected_question, contexts.get(str(selected_question.id))
            )
            version_id = await db.scalar(
                select(QuestionVersion.id).where(
                    QuestionVersion.question_id == selected_question.id,
                    QuestionVersion.version == selected_question.version,
                )
            )
            item = AttemptDeliveredItem(
                attempt_id=attempt.id,
                question_id=selected_question.id,
                order_index=len(delivered),
                stage=stage,
                ability_before=theta,
                delivered_at=now,
                selection_meta={
                    "unit_id": str(chosen.id),
                    "question_group_version_id": str(bundle["_version_id"])
                    if bundle and bundle.get("_version_id")
                    else None,
                    "modality": modality,
                    "target_cefr": selected_question.target_cefr,
                    "difficulty_logit": item_logit(selected_question),
                    "question": delivered_question.model_dump(mode="json"),
                    "question_version_id": str(version_id) if version_id else None,
                    "stimulus_version": selected_question.stimulus.version
                    if selected_question.stimulus
                    else None,
                    "difficulty": selected_question.difficulty,
                    "correct_option_ids": [
                        str(option.id) for option in selected_question.options if option.is_correct
                    ],
                    "theta_before": round(theta, 4),
                    "se_before": round(se, 4) if se != float("inf") else None,
                    "skill_coverage_bonus": bool(
                        question_skill_ids(selected_question) - covered_skills
                    ),
                },
            )
            db.add(item)
            delivered.append(item)
        await db.flush()
        return pending_payload(delivered[-len(unit)])

    @staticmethod
    async def submit_answer(
        db: AsyncSession,
        attempt_id: uuid.UUID,
        current_user_id: uuid.UUID | None,
        question_id: uuid.UUID | AnswerSubmitRequest,
        selected_option_id: uuid.UUID | None = None,
        selected_option_ids: list[uuid.UUID] | None = None,
        text_response: str | None = None,
        response_payload: dict[str, Any] | list[Any] | None = None,
        client_timestamp: datetime.datetime | None = None,
        guest_session_id: uuid.UUID | None = None,
    ) -> AttemptAnswer:
        """Record or update an answer idempotently within an active attempt with stale write protection."""
        if isinstance(question_id, AnswerSubmitRequest):
            req = question_id
            target_question_id = req.question_id
            target_selected_option_id = req.selected_option_id
            target_selected_option_ids = req.selected_option_ids
            target_text_response = req.text_response
            target_response_payload = req.response_payload
            target_client_timestamp = req.client_timestamp
        else:
            target_question_id = question_id
            target_selected_option_id = selected_option_id
            target_selected_option_ids = selected_option_ids or []
            target_text_response = text_response
            target_response_payload = response_payload
            target_client_timestamp = client_timestamp

        stmt = (
            select(Attempt)
            .where(Attempt.id == attempt_id)
            .options(
                selectinload(Attempt.assessment)
                .selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.options)
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        result = await db.execute(stmt)
        attempt = result.scalar_one_or_none()
        if not attempt:
            raise AppException(
                message="Attempt not found",
                code="ATTEMPT_NOT_FOUND",
                status_code=404,
            )

        if not _owns_attempt(attempt, user_id=current_user_id, guest_session_id=guest_session_id):
            raise AppException(
                message="You do not have permission to modify this attempt",
                code="FORBIDDEN_RESOURCE",
                status_code=403,
            )

        # Check attempt state and expiration
        now = timing.now_utc()
        exp = _ensure_utc(attempt.expires_at)
        if attempt.status in (AttemptStatus.SUBMITTED, AttemptStatus.ABANDONED):
            raise AppException(
                message="Cannot modify answers on a submitted attempt",
                code="ATTEMPT_ALREADY_SUBMITTED",
                status_code=400,
            )

        if attempt.status == AttemptStatus.EXPIRED or (exp and now >= exp):
            await AssessmentService.submit_attempt(
                db=db,
                attempt_id=attempt_id,
                current_user_id=current_user_id,
                guest_session_id=guest_session_id,
            )
            raise AppException(
                message="Attempt time has expired",
                code="ATTEMPT_EXPIRED",
                status_code=400,
            )

        # Validate question belongs to this assessment.
        # Diagnostic attempts: membership is the delivery log (pool items are
        # intentionally not linked to assessment sections).
        target_question: Question | None = None
        delivered_row: AttemptDeliveredItem | None = None
        if attempt.assessment and attempt.assessment.is_diagnostic:
            delivered_row = await db.scalar(
                select(AttemptDeliveredItem).where(
                    AttemptDeliveredItem.attempt_id == attempt_id,
                    AttemptDeliveredItem.question_id == target_question_id,
                )
            )
            if delivered_row:
                target_question = await db.scalar(
                    select(Question)
                    .where(Question.id == target_question_id)
                    .options(selectinload(Question.options))
                )
        elif attempt.form_snapshot:
            from .publication_views import fixed_pins

            if target_question_id in await fixed_pins(db, attempt):
                target_question = await db.scalar(
                    select(Question)
                    .where(Question.id == target_question_id)
                    .options(selectinload(Question.options))
                )
        else:
            for section in attempt.assessment.sections:
                for q in section.questions:
                    if q.id == target_question_id:
                        target_question = q
                        break
                if target_question:
                    break

        if not target_question:
            raise AppException(
                message="Question does not belong to this assessment",
                code="INVALID_QUESTION",
                status_code=400,
            )

        if (
            not attempt.assessment.is_diagnostic
            and attempt.assessment.navigation_policy.value == "linear"
        ):
            ordered = [
                q
                for section in sorted(
                    attempt.assessment.sections, key=lambda section: section.order_index
                )
                for q in section.questions
            ]
            links = (
                (
                    await db.execute(
                        select(AssessmentSectionQuestion)
                        .join(AssessmentSection)
                        .where(AssessmentSection.assessment_id == attempt.assessment_id)
                        .order_by(
                            AssessmentSection.order_index, AssessmentSectionQuestion.order_index
                        )
                    )
                )
                .scalars()
                .all()
            )
            ordered_ids = [link.question_id for link in links] or [q.id for q in ordered]
            if attempt.form_snapshot:
                ordered_ids = [uuid.UUID(i["id"]) for i in attempt.form_snapshot["items"]]
            cursor = attempt.current_question_index
            if cursor >= len(ordered_ids) or ordered_ids[cursor] != target_question_id:
                raise AppException(
                    "Cette question est verrouillée. Continuez dans l’ordre de l’épreuve.",
                    "QUESTION_LOCKED",
                    409,
                )

        # Validate selected option if applicable
        standard_version = None
        if not attempt.assessment.is_diagnostic:
            standard_version = await db.scalar(
                select(QuestionVersion)
                .join(
                    AssessmentSectionQuestion,
                    AssessmentSectionQuestion.question_version_id == QuestionVersion.id,
                )
                .join(
                    AssessmentSection,
                    AssessmentSection.id == AssessmentSectionQuestion.assessment_section_id,
                )
                .where(
                    AssessmentSection.assessment_id == attempt.assessment_id,
                    AssessmentSectionQuestion.question_id == target_question_id,
                )
                .limit(1)
            )
            from app.modules.assessments.publication_views import fixed_pins

            pins = await fixed_pins(db, attempt)
            if attempt.form_snapshot:
                standard_version = await db.get(QuestionVersion, pins[target_question_id])
            if pins and (
                not standard_version or pins.get(target_question_id) != standard_version.id
            ):
                raise AppException(
                    "Assessment question pins changed.", "QUESTION_VERSION_MISMATCH", 409
                )
        elif delivered_row is not None:
            pin = delivery_pin(delivered_row)
            if pin:
                standard_version = await db.get(QuestionVersion, pin)
                if not standard_version:
                    raise AppException(
                        "Missing question revision.", "QUESTION_VERSION_MISMATCH", 409
                    )
        if standard_version and standard_version.question_id != target_question_id:
            raise AppException("Incorrect question revision.", "QUESTION_VERSION_MISMATCH", 409)
        delivered_version_id = standard_version.id if standard_version else None
        if not attempt.assessment.is_diagnostic and not delivered_version_id:
            # Retain legacy fixed-test linkage only for pre-schema revisions.
            legacy = await db.scalar(
                select(QuestionVersion).where(
                    QuestionVersion.question_id == target_question_id,
                    QuestionVersion.version == target_question.version,
                )
            )
            if legacy and (legacy.snapshot_payload or {}).get("snapshot_schema_version", 1) == 1:
                delivered_version_id = legacy.id
        if target_selected_option_id:
            delivered_question = (
                (delivered_row.selection_meta or {}).get("question") if delivered_row else None
            )
            valid_opt_ids = (
                {uuid.UUID(option["id"]) for option in delivered_question["options"]}
                if delivered_question
                else {opt.id for opt in target_question.options}
            )
            if standard_version is not None and standard_version.snapshot_payload:
                valid_opt_ids = {
                    uuid.UUID(option["id"])
                    for option in standard_version.snapshot_payload.get("options", [])
                }
            if target_selected_option_id not in valid_opt_ids:
                raise AppException(
                    message="Selected option is not valid for this question",
                    code="INVALID_OPTION",
                    status_code=400,
                )

        # Upsert answer idempotently with stale protection
        existing_answer = await db.scalar(
            select(AttemptAnswer).where(
                AttemptAnswer.attempt_id == attempt_id,
                AttemptAnswer.question_id == target_question_id,
            )
        )

        if (
            existing_answer
            and existing_answer.question_version_id
            and existing_answer.question_version_id != delivered_version_id
        ):
            raise AppException("Answer revision changed.", "QUESTION_VERSION_MISMATCH", 409)
        option_ids_str = [str(opt_id) for opt_id in target_selected_option_ids]

        if delivered_row is not None:
            if (
                target_selected_option_id is None
                or target_selected_option_ids
                or target_text_response
                or target_response_payload
            ):
                raise AppException(
                    "Sélectionnez une seule réponse.", "DIAGNOSTIC_ANSWER_INVALID", 422
                )
            if existing_answer is not None:
                if existing_answer.selected_option_id == target_selected_option_id:
                    return existing_answer
                raise AppException(
                    "Une réponse validée ne peut plus être modifiée.",
                    "DIAGNOSTIC_ANSWER_FINAL",
                    409,
                )

        if existing_answer and target_client_timestamp:
            ans_time = _ensure_utc(existing_answer.answered_at)
            client_time = _ensure_utc(target_client_timestamp)
            if ans_time and client_time and ans_time > client_time:
                logger.info(
                    "ignoring_stale_answer_write",
                    attempt_id=str(attempt_id),
                    question_id=str(target_question_id),
                    existing_time=ans_time.isoformat(),
                    client_time=client_time.isoformat(),
                )
                return existing_answer

        if existing_answer:
            existing_answer.selected_option_id = target_selected_option_id
            existing_answer.selected_option_ids = option_ids_str
            existing_answer.text_response = target_text_response
            if target_response_payload is not None:
                existing_answer.response_payload = target_response_payload
            existing_answer.answered_at = now
            if delivered_version_id and not existing_answer.question_version_id:
                existing_answer.question_version_id = delivered_version_id
            answer = existing_answer
        else:
            answer = AttemptAnswer(
                attempt_id=attempt_id,
                question_id=target_question_id,
                selected_option_id=target_selected_option_id,
                selected_option_ids=option_ids_str,
                text_response=target_text_response,
                response_payload=target_response_payload,
                answered_at=now,
                question_version_id=delivered_version_id,
            )
            db.add(answer)

        # A late answer to an older revision must not mark the current draft as delivered.
        if not target_question.is_live_delivered:
            current_delivery = (
                select(QuestionVersion.version)
                .where(QuestionVersion.id == delivered_version_id)
                .scalar_subquery()
            )
            await db.execute(
                update(Question)
                .where(
                    Question.id == target_question.id,
                    Question.version
                    == (current_delivery if delivered_version_id else target_question.version),
                )
                .values(is_live_delivered=True)
            )

        if delivered_row is not None:
            delivered_row.answered_at = now

        await db.flush()
        return answer

    @staticmethod
    async def submit_attempt(
        db: AsyncSession,
        attempt_id: uuid.UUID,
        current_user_id: uuid.UUID | None,
        guest_session_id: uuid.UUID | None = None,
    ) -> tuple[Attempt, AttemptScore]:
        """Finalize attempt, grade all questions, and save score with concurrency locking."""
        async with AssessmentService._submit_lock:
            # Row-level lock attempt for update to guarantee transaction safety
            stmt = (
                select(Attempt)
                .where(Attempt.id == attempt_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            result = await db.execute(stmt)
            attempt = result.scalar_one_or_none()
            if not attempt:
                raise AppException(
                    message="Attempt not found",
                    code="ATTEMPT_NOT_FOUND",
                    status_code=404,
                )

            if not _owns_attempt(
                attempt, user_id=current_user_id, guest_session_id=guest_session_id
            ):
                raise AppException(
                    message="You do not have permission to submit this attempt",
                    code="FORBIDDEN_RESOURCE",
                    status_code=403,
                )

            # Idempotent return if already submitted
            if attempt.status in (
                AttemptStatus.SUBMITTED,
                AttemptStatus.EXPIRED,
                AttemptStatus.ABANDONED,
            ):
                score = await db.scalar(
                    select(AttemptScore).where(AttemptScore.attempt_id == attempt.id)
                )
                if score:
                    return attempt, score
                if attempt.status == AttemptStatus.ABANDONED:
                    raise AppException("Tentative annulée.", "ATTEMPT_CLOSED", 409)

            # Check server-side time expiration
            now = timing.now_utc()
            exp = _ensure_utc(attempt.expires_at)
            is_late = bool(exp and now >= exp)
            if is_late:
                attempt.status = AttemptStatus.EXPIRED
            else:
                attempt.status = AttemptStatus.SUBMITTED

            attempt.submitted_at = now

            # Load full assessment structure with questions, options, and skill tags
            assessment_stmt = (
                select(Assessment)
                .where(Assessment.id == attempt.assessment_id)
                .options(
                    selectinload(Assessment.sections)
                    .selectinload(AssessmentSection.questions)
                    .selectinload(Question.options),
                    selectinload(Assessment.sections)
                    .selectinload(AssessmentSection.questions)
                    .selectinload(Question.skill_tags),
                )
            )
            assessment_result = await db.execute(assessment_stmt)
            assessment = assessment_result.scalar_one()

            # Load all answers submitted for this attempt with question_version snapshot
            answers_stmt = (
                select(AttemptAnswer)
                .where(AttemptAnswer.attempt_id == attempt_id)
                .options(selectinload(AttemptAnswer.question_version))
            )
            answers_result = await db.execute(answers_stmt)
            answers = list(answers_result.scalars().all())

            # Diagnostic attempts grade only the delivered items; the
            # delivered-only view keeps the scoring engine and learning hooks
            # on the shared path without touching persisted sections.
            grade_view: Any = assessment
            estimated_level_override: str | None = None
            diagnostic_theta: float | None = None
            diagnostic_se: float | None = None
            delivered_items: list[AttemptDeliveredItem] = []
            diagnostic_complete = True
            modality_estimates = None
            if assessment.is_diagnostic:
                delivered_items = await load_delivered_items(db, attempt.id)
                grade_view = delivered_only_view(
                    assessment, await delivered_revision_questions(db, delivered_items)
                )
                config = AdaptiveDiagnosticConfig.from_assessment(assessment.adaptive_config)
                answer_map = {a.question_id: a for a in answers}
                modalities = (
                    ("reading", "listening")
                    if attempt.diagnostic_format == "ce_co"
                    else ("reading",)
                )
                estimates: dict[str, dict[str, Any]] = {}
                for modality in modalities:
                    items = [
                        item
                        for item in delivered_items
                        if (item.selection_meta or {}).get("modality", "reading") == modality
                        and item.question_id in answer_map
                    ]
                    outcomes = [
                        delivered_outcome(item, answer_map[item.question_id].selected_option_id)
                        for item in items
                    ]
                    if len(outcomes) < config.min_items:
                        continue
                    theta, se = estimate_ability(outcomes, config)
                    band = config.theta_to_band(theta)
                    # Do not extrapolate above the hardest band actually answered.
                    observed = [
                        DIAGNOSTIC_BANDS.index(target)
                        for item in items
                        if (
                            target := (item.selection_meta or {}).get(
                                "target_cefr", item.question.target_cefr
                            )
                        )
                        in DIAGNOSTIC_BANDS
                    ]
                    if observed and band in DIAGNOSTIC_BANDS:
                        band = DIAGNOSTIC_BANDS[min(DIAGNOSTIC_BANDS.index(band), max(observed))]
                    if modality == "reading":
                        diagnostic_theta, diagnostic_se = theta, se
                    estimates[modality] = {
                        "band": band,
                        "accuracy": round(
                            100 * sum(correct for _, correct in outcomes) / len(outcomes), 1
                        ),
                        "calculation_version": "diagnostic-adaptive-v2",
                    }
                diagnostic_complete = not is_late and len(estimates) == len(modalities)
                if diagnostic_complete:
                    # Existing reading-baseline consumers continue to receive the CE estimate.
                    estimated_level_override = estimates["reading"]["band"]
                    modality_estimates = estimates
                elif not is_late:
                    attempt.status = AttemptStatus.ABANDONED

            # Grade using isolated scoring engine
            if not assessment.is_diagnostic:
                from app.modules.assessments.publication_views import fixed_grade_view

                grade_view = await fixed_grade_view(db, assessment, attempt)
            score_result = ScoringEngine.calculate_score(assessment=grade_view, answers=answers)
            if estimated_level_override is not None:
                # Diagnostic: theta-band replaces the percentage-based estimate.
                score_result.estimated_level = estimated_level_override

            if assessment.is_diagnostic and delivered_items and diagnostic_theta is not None:
                last_item = delivered_items[-1]
                last_item.selection_meta = {
                    **(last_item.selection_meta or {}),
                    "final_theta": round(diagnostic_theta, 4),
                    "final_se": (
                        round(diagnostic_se, 4)
                        if diagnostic_se is not None and diagnostic_se != float("inf")
                        else None
                    ),
                    "estimated_band": estimated_level_override,
                }

            # Check if score record already exists (safety check)
            existing_score = await db.scalar(
                select(AttemptScore).where(AttemptScore.attempt_id == attempt.id)
            )
            if existing_score:
                score = existing_score
            else:
                if not assessment.is_diagnostic and not is_late and attempt.assessment_version_id:
                    from app.modules.assessments.cefr_calibration import calibrated_modalities

                    version = await db.get(AssessmentVersion, attempt.assessment_version_id)
                    modality_estimates = calibrated_modalities(
                        version, score_result.evaluated_answers
                    )
                score = AttemptScore(
                    attempt_id=attempt.id,
                    total_points=score_result.total_points,
                    max_points=score_result.max_points,
                    percentage=score_result.percentage,
                    is_passed=score_result.is_passed if diagnostic_complete else None,
                    estimated_level=score_result.estimated_level if diagnostic_complete else None,
                    scoring_algorithm_version=getattr(
                        score_result, "scoring_algorithm_version", "v2"
                    ),
                    skill_scores=score_result.skill_scores,
                    modality_estimates=modality_estimates,
                    scored_at=now,
                )
                db.add(score)

            await db.flush()

            if attempt.user_id:
                from app.modules.billing.assessment_usage import record_diagnostic, settle_test

                if assessment.is_diagnostic:
                    if diagnostic_complete:
                        await record_diagnostic(db, attempt)
                else:
                    await settle_test(db, attempt)

            # Trigger learning engine hook for mistake logging, skill tracking & recommendations.
            # Guest-owned attempts (user_id is None) have no registered student to
            # attribute learning rows to; replaying them after account claim is
            # handled by the guest-claim flow in a later phase.
            if attempt.user_id is not None and diagnostic_complete:
                await LearningService.process_assessment_submission(
                    db=db,
                    attempt=attempt,
                    assessment=grade_view,
                    score_result=score_result,
                )

            logger.info(
                "attempt_graded",
                attempt_id=str(attempt.id),
                status=attempt.status.value,
                total_points=score.total_points,
                max_points=score.max_points,
                percentage=score.percentage,
                level=score.estimated_level,
            )

            return attempt, score

    @staticmethod
    async def get_attempt_results(
        db: AsyncSession,
        attempt_id: uuid.UUID,
        current_user_id: uuid.UUID | None = None,
        is_admin: bool = False,
        guest_session_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        """Fetch graded results, correct answers, explanations, mistake analysis, and recommendations."""
        stmt = (
            select(Attempt)
            .where(Attempt.id == attempt_id)
            .options(
                selectinload(Attempt.score),
                selectinload(Attempt.answers),
                selectinload(Attempt.assessment)
                .selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.options),
                selectinload(Attempt.assessment)
                .selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions)
                .selectinload(Question.skill_tags)
                .selectinload(QuestionSkillTag.skill),
            )
        )
        result = await db.execute(stmt)
        attempt = result.scalar_one_or_none()
        if not attempt:
            raise AppException(
                message="Attempt not found",
                code="ATTEMPT_NOT_FOUND",
                status_code=404,
            )

        if not is_admin and not _owns_attempt(
            attempt, user_id=current_user_id, guest_session_id=guest_session_id
        ):
            raise AppException(
                message="You do not have permission to view results for this attempt",
                code="FORBIDDEN_RESOURCE",
                status_code=403,
            )

        if attempt.status in (AttemptStatus.CREATED, AttemptStatus.STARTED):
            now = timing.now_utc()
            exp = _ensure_utc(attempt.expires_at)
            if exp and now >= exp:
                # Expire and score
                await AssessmentService.submit_attempt(
                    db=db,
                    attempt_id=attempt_id,
                    current_user_id=attempt.user_id,
                    guest_session_id=attempt.guest_session_id,
                )
                attempt = (
                    await db.execute(stmt.execution_options(populate_existing=True))
                ).scalar_one()
            else:
                raise AppException(
                    message="Results are only available after submission or expiration",
                    code="ATTEMPT_NOT_SUBMITTED",
                    status_code=400,
                )

        if not attempt.score:
            raise AppException(
                message="Attempt score calculation not found",
                code="SCORE_NOT_FOUND",
                status_code=404,
            )

        # Index user answers by question_id (explicit query guarantees freshness)
        answers_stmt = (
            select(AttemptAnswer)
            .where(AttemptAnswer.attempt_id == attempt_id)
            .options(selectinload(AttemptAnswer.question_version))
        )
        answers_res = await db.execute(answers_stmt)
        answer_map = {ans.question_id: ans for ans in answers_res.scalars().all()}

        sections_data: list[dict[str, Any]] = []
        mistakes_data: list[dict[str, Any]] = []

        # Diagnostic attempts render only the delivered questions (pool items
        # are never linked to assessment sections).
        sections_source: Any = attempt.assessment.sections
        diagnostic_report = None
        if not attempt.assessment.is_diagnostic:
            from app.modules.assessments.publication_views import section_views

            sections_source = await section_views(db, attempt.assessment, attempt=attempt)
        if attempt.assessment.is_diagnostic:
            delivered_questions = await load_diagnostic_result_questions(db, attempt_id, answer_map)
            sections_source = delivered_only_view(attempt.assessment, delivered_questions).sections
            diagnostic_report = build_diagnostic_report(attempt, delivered_questions, answer_map)
            owner_state = await entry_state(
                db,
                assessment_id=attempt.assessment_id,
                user_id=attempt.user_id,
                guest_session_id=attempt.guest_session_id,
            )
            diagnostic_report.attempts_remaining = owner_state["attempts_remaining"]

        for section in sections_source:
            questions_data: list[dict[str, Any]] = []
            for q in section.questions:
                user_ans = answer_map.get(q.id)
                ans_data = None
                is_correct = False
                user_ans_text = "Non répondu"
                correct_ans_text = ""

                for opt in q.options:
                    if opt.is_correct:
                        correct_ans_text = opt.content
                    if user_ans and user_ans.selected_option_id == opt.id:
                        user_ans_text = opt.content

                if user_ans:
                    if user_ans.text_response:
                        user_ans_text = user_ans.text_response
                    is_correct = bool(user_ans.is_correct)
                    ans_data = {
                        "id": user_ans.id,
                        "question_id": user_ans.question_id,
                        "selected_option_id": user_ans.selected_option_id,
                        "selected_option_ids": user_ans.selected_option_ids,
                        "text_response": user_ans.text_response,
                        "is_correct": user_ans.is_correct,
                        "points_awarded": user_ans.points_awarded,
                        "answered_at": user_ans.answered_at,
                        "question_version_id": getattr(user_ans, "question_version_id", None),
                    }

                # Record educational mistake detail if incorrect or unanswered
                if not is_correct:
                    primary_tag = q.skill_tags[0] if q.skill_tags else None
                    tag_name = primary_tag.skill.name if primary_tag and primary_tag.skill else None
                    subtag = primary_tag.subskill if primary_tag else None

                    mistakes_data.append(
                        {
                            "question_id": q.id,
                            "prompt": q.prompt,
                            "level": q.level,
                            "points": q.points,
                            "user_answer": user_ans_text,
                            "correct_answer": correct_ans_text,
                            "explanation": q.explanation
                            or "Consultez les notions méthodologiques et lexicales associées.",
                            "skill_name": tag_name,
                            "subskill": subtag,
                        }
                    )

                options_data = [
                    {
                        "id": opt.id,
                        "content": opt.content,
                        "order_index": opt.order_index,
                        "is_correct": opt.is_correct,
                        "explanation": opt.explanation,
                    }
                    for opt in q.options
                ]

                questions_data.append(
                    {
                        "id": q.id,
                        "section_id": getattr(q, "section_id", None) or section.id,
                        "prompt": q.prompt,
                        "question_type": q.question_type,
                        "order_index": q.order_index,
                        "level": q.level,
                        "difficulty": q.difficulty,
                        "points": q.points,
                        "explanation": q.explanation,
                        "media_url": q.media_url,
                        "options": options_data,
                        "user_answer": ans_data,
                    }
                )

            sections_data.append(
                {
                    "id": section.id,
                    "title": section.title,
                    "instructions": section.instructions,
                    "order_index": section.order_index,
                    "passage_text": section.passage_text,
                    "media_url": section.media_url,
                    "questions": questions_data,
                }
            )

        # Fetch active recommendations for this student first to associate with weaknesses where applicable
        recs_stmt = (
            select(Recommendation)
            .where(
                Recommendation.user_id == attempt.user_id,
                Recommendation.status == RecommendationStatus.ACTIVE,
            )
            .options(
                selectinload(Recommendation.skill),
            )
            .order_by(Recommendation.priority.desc(), desc(Recommendation.generated_at))
            .limit(10)
        )
        recs_result = await db.execute(recs_stmt)
        recs = recs_result.scalars().all()

        # Strengths and weaknesses evaluation
        strengths: list[str] = []
        weaknesses: list[str] = []
        structured_weaknesses: list[dict[str, Any]] = []

        for skill_key, s_data in (attempt.score.skill_scores or {}).items():
            if isinstance(s_data, dict):
                pct = float(s_data.get("percentage", 0.0))
                s_name = s_data.get("name")
            else:
                pct = float(s_data)
                s_name = None

            canonical_skill: Skill | None = None
            try:
                parsed_uuid = uuid.UUID(str(skill_key))
                canonical_skill = await db.get(Skill, parsed_uuid)
            except ValueError, TypeError:
                canonical_skill = (
                    await db.execute(select(Skill).where(Skill.code == str(skill_key)))
                ).scalar_one_or_none()

            final_skill_name = (
                canonical_skill.name if canonical_skill else (s_name or str(skill_key))
            )
            final_skill_code = canonical_skill.code if canonical_skill else str(skill_key)

            if diagnostic_report is not None:
                observation = next(
                    (
                        s
                        for s in diagnostic_report.assessed_skills
                        if str(s.skill_id) == str(skill_key)
                    ),
                    None,
                )
                if (
                    not diagnostic_report.complete
                    or observation is None
                    or observation.independent_documents < 2
                ):
                    continue

            if pct >= 75.0:
                strengths.append(f"{final_skill_name} ({int(pct)}%)")
            elif pct < DIAGNOSTIC_PRACTICE_THRESHOLD:
                weaknesses.append(f"{final_skill_name} ({int(pct)}%)")

                # Extract subskill name if present in skill_scores
                subskill_name = None
                if isinstance(s_data, dict) and s_data.get("subskills"):
                    sub_items = s_data["subskills"]
                    if isinstance(sub_items, dict) and sub_items:
                        sorted_subs = sorted(
                            sub_items.items(),
                            key=lambda item: (
                                float(item[1].get("percentage", 0.0))
                                if isinstance(item[1], dict)
                                else float(item[1])
                            ),
                        )
                        sub_key = sorted_subs[0][0]
                        try:
                            sub_uuid = uuid.UUID(str(sub_key))
                            sub_skill = await db.get(Skill, sub_uuid)
                            subskill_name = sub_skill.name if sub_skill else sub_key
                        except ValueError, TypeError:
                            subskill_name = sub_key

                # Drill lookup: prefer active recommendation for this skill; fallback to published single_choice drill
                matching_drill: Exercise | None = None
                if canonical_skill:
                    for r in recs:
                        if r.entity_type == "exercise" and r.skill_id == canonical_skill.id:
                            candidate = await db.get(Exercise, r.entity_id)
                            if (
                                candidate
                                and candidate.is_published
                                and candidate.response_type == "single_choice"
                            ):
                                matching_drill = candidate
                                break

                    if not matching_drill:
                        drill_stmt = (
                            select(Exercise)
                            .join(ExerciseSkill, ExerciseSkill.exercise_id == Exercise.id)
                            .where(
                                ExerciseSkill.skill_id == canonical_skill.id,
                                Exercise.is_published.is_(True),
                                Exercise.response_type == "single_choice",
                            )
                            .order_by(Exercise.created_at.desc())
                            .limit(1)
                        )
                        matching_drill = (await db.execute(drill_stmt)).scalar_one_or_none()

                structured_weaknesses.append(
                    {
                        "skill_id": canonical_skill.id if canonical_skill else None,
                        "skill_code": final_skill_code,
                        "skill_name": final_skill_name,
                        "score_percentage": pct,
                        "subskill_name": subskill_name,
                        "section_title": None,
                        "task_type": None,
                        "exercise_id": matching_drill.id if matching_drill else None,
                        "exercise_title": matching_drill.title if matching_drill else None,
                    }
                )

        recommended_exercises_data = []
        for r in recs[:5]:
            if r.entity_type != "exercise":
                continue
            if diagnostic_report is not None and (
                not diagnostic_report.complete
                or r.skill_id not in {s.skill_id for s in diagnostic_report.assessed_skills}
            ):
                continue
            ex = await db.get(Exercise, r.entity_id)
            if not ex:
                continue
            if diagnostic_report is not None and (
                not ex.is_published
                or str(getattr(ex.category, "value", ex.category))
                not in (
                    ("reading", "listening")
                    if diagnostic_report.scope == "reading_listening"
                    else ("reading",)
                )
            ):
                continue
            ex_title = ex.title
            ex_level = ex.level
            ex_diff = ex.difficulty
            skill_name = r.skill.name if r.skill else "Compétence ciblée"
            cat = ex.category.value if hasattr(ex.category, "value") else "reading"
            priority_val = (
                "critical" if r.priority >= 80 else "high" if r.priority >= 60 else "medium"
            )
            recommended_exercises_data.append(
                {
                    "id": ex.id,
                    "title": ex_title,
                    "category": cat,
                    "difficulty": ex_diff,
                    "level": ex_level,
                    "target_skill_name": skill_name,
                    "reason": r.reason,
                    "priority": priority_val,
                }
            )

        from app.modules.learning.journey_models import SimulationPart

        simulation_id = await db.scalar(
            select(SimulationPart.simulation_id).where(
                SimulationPart.activity_id == attempt.id, SimulationPart.kind == "comprehension"
            )
        )
        from app.modules.learning.unified import assessment_band

        return {
            "attempt_id": attempt.id,
            "assessment_id": attempt.assessment_id,
            "user_id": attempt.user_id,
            "status": attempt.status,
            "started_at": attempt.started_at,
            "expires_at": attempt.expires_at,
            "submitted_at": attempt.submitted_at,
            "diagnostic": diagnostic_report,
            "simulation_id": simulation_id,
            "score": {
                "id": attempt.score.id,
                "attempt_id": attempt.score.attempt_id,
                "total_points": attempt.score.total_points,
                "max_points": attempt.score.max_points,
                "percentage": attempt.score.percentage,
                "is_passed": attempt.score.is_passed
                if diagnostic_report is None or diagnostic_report.complete
                else None,
                "estimated_level": assessment_band(attempt.score)
                if diagnostic_report is None
                else attempt.score.estimated_level
                if diagnostic_report.complete
                else None,
                "skill_scores": attempt.score.skill_scores,
                "modality_estimates": attempt.score.modality_estimates,
                "scored_at": attempt.score.scored_at,
            },
            "sections": sections_data,
            "disclaimer": (
                "Ce résultat constitue une estimation indicative de performance basée sur notre algorithme de simulation. "
                "Il ne s'agit en aucun cas d'une attestation ou certification officielle TEF délivrée par la CCI Paris Île-de-France."
            ),
            "strengths": strengths,
            "weaknesses": weaknesses,
            "structured_weaknesses": structured_weaknesses,
            "mistakes": mistakes_data,
            "recommended_exercises": recommended_exercises_data,
        }

    @staticmethod
    async def get_active_attempt_summary(
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> dict[str, Any] | None:
        """Fetch ongoing active attempt for student with calculated remaining time."""
        now = timing.now_utc()
        stmt = (
            select(Attempt)
            .join(Assessment)
            .where(
                Attempt.user_id == user_id,
                Attempt.status == AttemptStatus.STARTED,
                Attempt.expires_at > now,
                Assessment.is_diagnostic.is_(False),
            )
            .options(
                selectinload(Attempt.assessment)
                .selectinload(Assessment.sections)
                .selectinload(AssessmentSection.questions),
                selectinload(Attempt.answers),
            )
            .order_by(desc(Attempt.started_at))
        )
        attempt = (await db.execute(stmt)).scalars().first()
        if not attempt:
            return None

        exp = _ensure_utc(attempt.expires_at)
        if not exp or exp <= now:
            return None

        total_q = (
            len(attempt.form_snapshot["items"])
            if attempt.form_snapshot
            else sum(len(s.questions) for s in attempt.assessment.sections)
            if attempt.assessment
            else 0
        )
        remaining = timing.remaining(exp, now)

        return {
            "id": attempt.id,
            "assessment_id": attempt.assessment_id,
            "title": attempt.assessment.title if attempt.assessment else "Simulation TEF",
            "assessment_type": attempt.assessment.assessment_type
            if attempt.assessment
            else AssessmentType.MIXED,
            "level": "B1-C1",
            "duration_seconds": (attempt.timing_snapshot or {}).get(
                "duration_seconds",
                attempt.assessment.duration_seconds if attempt.assessment else 3600,
            ),
            "remaining_seconds": max(0, remaining),
            "started_at": attempt.started_at,
            "expires_at": attempt.expires_at,
            "total_questions": total_q,
            "answered_count": len(attempt.answers),
        }

    @staticmethod
    async def get_assessment_history(
        db: AsyncSession,
        user_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
        assessment_id: uuid.UUID | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch past completed and expired assessment attempts for student history."""
        now = timing.now_utc()
        stmt = (
            select(Attempt)
            .join(Assessment)
            .where(
                Attempt.user_id == user_id,
                Assessment.is_diagnostic.is_(False),
                or_(
                    Attempt.status.in_([AttemptStatus.SUBMITTED, AttemptStatus.EXPIRED]),
                    and_(Attempt.status == AttemptStatus.STARTED, Attempt.expires_at <= now),
                ),
            )
            .options(
                selectinload(Attempt.assessment),
                selectinload(Attempt.score),
            )
            .order_by(desc(Attempt.submitted_at), desc(Attempt.started_at))
            .limit(limit)
            .offset(offset)
        )
        if assessment_id is not None:
            stmt = stmt.where(Attempt.assessment_id == assessment_id)
        attempts = (await db.execute(stmt)).scalars().all()
        items: list[dict[str, Any]] = []
        for a in attempts:
            score_pct = round(a.score.percentage, 1) if a.score else None
            passed = a.score.is_passed if a.score else None
            dur = (
                int((a.submitted_at - a.started_at).total_seconds())
                if (a.submitted_at and a.started_at)
                else None
            )
            from app.modules.learning.unified import assessment_band

            est_level = assessment_band(a.score)

            items.append(
                {
                    "id": a.id,
                    "assessment_id": a.assessment_id,
                    "title": a.assessment.title if a.assessment else "Simulation TEF",
                    "assessment_type": a.assessment.assessment_type
                    if a.assessment
                    else AssessmentType.MIXED,
                    "level": "B1-C1",
                    "score_percentage": score_pct,
                    "passed": passed,
                    "estimated_level": est_level,
                    "status": AttemptStatus.EXPIRED
                    if a.status == AttemptStatus.STARTED
                    else a.status,
                    "started_at": a.started_at,
                    "submitted_at": a.submitted_at,
                    "duration_seconds": dur,
                }
            )
        return items

    @staticmethod
    async def get_recommended_assessment(
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> dict[str, Any] | None:
        """Provide personalized assessment recommendation based on readiness and gaps."""
        assessments, _total = await AssessmentService.list_assessments(
            db, page=1, page_size=10, diagnostic=False
        )
        if not assessments:
            return None

        history_count_stmt = select(func.count(Attempt.id)).where(
            Attempt.user_id == user_id,
            Attempt.status == AttemptStatus.SUBMITTED,
        )
        history_count = await db.scalar(history_count_stmt) or 0

        first_asmt = assessments[0]
        if history_count == 0:
            reason = "Une évaluation initiale vous permettra d'étalonner votre niveau actuel et d'orienter vos priorités de révision."
        else:
            reason = "Une nouvelle évaluation complète vous aidera à mesurer votre progression récente vers le niveau B2."

        return {
            "assessment_id": first_asmt["id"],
            "title": first_asmt["title"],
            "assessment_type": first_asmt["assessment_type"],
            "level": first_asmt["level"],
            "duration_seconds": first_asmt["duration_seconds"],
            "estimated_completion_time_minutes": first_asmt["estimated_completion_time_minutes"],
            "question_count": first_asmt["question_count"],
            "section_count": first_asmt["section_count"],
            "reason": reason,
            "recommendation_type": "simulation",
        }
