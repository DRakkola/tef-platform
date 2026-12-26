"""Background tasks managed by Celery."""

import asyncio
import concurrent.futures
import datetime
import uuid
from collections.abc import Coroutine
from typing import Any

import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.celery_app import celery_app
from app.core.database import async_session_factory
from app.modules.billing.enums import ReservationStatus
from app.modules.billing.models import BookingReservation
from app.modules.practice_pool.enums import (
    PracticeQueueStatus,
    PracticeRequestStatus,
    PracticeSessionStatus,
)
from app.modules.practice_pool.models import (
    PracticeQueueEntry,
    PracticeRequest,
    PracticeSession,
)
from app.modules.practice_pool.presence import get_presence_manager
from app.modules.practice_pool.transport import get_practice_media_transport
from app.workers.model_registry import register_domain_models

logger = structlog.get_logger("tef-api.workers")

register_domain_models()


def run_async(coro: Coroutine[Any, Any, Any]) -> Any:
    """Helper to run async coroutines in synchronous Celery worker threads or active test loops."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, coro).result()


@celery_app.task(name="tasks.health_check", bind=True)
def health_check_task(self, check_id: str = "health-check") -> dict[str, str]:
    """Trivial health check task proving Celery worker connectivity."""
    logger.info("celery_health_check_executing", task_id=self.request.id, check_id=check_id)
    return {
        "status": "healthy",
        "task_id": str(self.request.id),
        "check_id": check_id,
    }


@celery_app.task(name="tasks.run_ai_question_generation_job", bind=True)
def run_ai_question_generation_job_task(self, job_id: str) -> dict[str, Any]:
    """Execute an AI question-generation batch outside the HTTP request.

    Generation is slow and billable, so it never runs inline. The job row is the
    source of truth: it is marked RUNNING before work starts and reaches a
    terminal state whether generation succeeds or fails, so the admin client can
    always stop polling.
    """

    async def _run() -> dict[str, Any]:
        async with async_session_factory() as db:
            # Imported lazily: the service imports worker-facing config and this
            # keeps module import order acyclic.
            from app.modules.admin.ai_question_service import AIQuestionGenerationService

            job = await AIQuestionGenerationService.run_generation_job(
                db=db, job_id=uuid.UUID(job_id), task_id=self.request.id
            )
            return {"status": "success", "job_status": job.status}

    result = run_async(_run())
    result["task_id"] = str(self.request.id)
    return result


@celery_app.task(name="tasks.run_listening_audio_job", bind=True, time_limit=720)
def run_listening_audio_job_task(self, job_id: str) -> dict[str, Any]:
    """Process listening audio outside HTTP and persist the terminal state in SQL."""

    async def _run() -> dict[str, Any]:
        from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
        from sqlalchemy.pool import NullPool

        from app.core.config import settings
        from app.core.database import connect_args
        from app.core.storage import get_storage
        from app.modules.admin.listening_service import run_audio_job
        from app.workers.model_registry import register_domain_models

        register_domain_models()
        # Celery calls asyncio.run separately for each task. Never reuse asyncpg
        # connections from the event loop of an earlier task in this process.
        worker_engine = create_async_engine(
            settings.DATABASE_URL, connect_args=connect_args, poolclass=NullPool
        )
        try:
            factory = async_sessionmaker(worker_engine, expire_on_commit=False, autoflush=False)
            from app.modules.costs import meter

            meter.sessions.set(factory)
            async with factory() as db:
                job = await run_audio_job(db, uuid.UUID(job_id), get_storage())
                return {"job_id": str(job.id), "status": job.status}
        finally:
            await worker_engine.dispose()

    return run_async(_run())


@celery_app.task(name="tasks.run_exercise_import_taxonomy_resolution_job", bind=True)
def run_exercise_import_taxonomy_resolution_job_task(
    self, job_id: str, force_reclassify: bool = False, include_ai: bool = True
) -> dict[str, Any]:
    """Execute taxonomy resolution and AI classification batch for an exercise import job."""

    async def _run() -> dict[str, Any]:
        async with async_session_factory() as db:
            from app.modules.admin.exercise_taxonomy_service import ExerciseTaxonomyService

            job = await ExerciseTaxonomyService.resolve_job_taxonomy(
                db=db,
                job_id=uuid.UUID(job_id),
                force_reclassify=force_reclassify,
                include_ai=include_ai,
            )
            return {"status": "success", "job_id": str(job.id)}

    result = run_async(_run())
    result["task_id"] = str(self.request.id)
    return result


async def cleanup_expired_practice_requests_core(db: AsyncSession) -> int:
    """Core logic to expire lapsed practice requests."""
    now_utc = datetime.datetime.now(datetime.UTC)
    stmt = select(PracticeRequest).where(
        PracticeRequest.status == PracticeRequestStatus.PENDING,
        PracticeRequest.expires_at <= now_utc,
    )
    expired_requests = (await db.execute(stmt)).scalars().all()
    count = len(expired_requests)
    for req in expired_requests:
        req.status = PracticeRequestStatus.EXPIRED
    if count > 0:
        await db.commit()
        logger.info("celery_expired_practice_requests_cleaned", count=count)
    return count


async def cleanup_stale_practice_queue_core(db: AsyncSession) -> int:
    """Core logic to prune stale queue entries whose Redis presence expired."""
    presence = get_presence_manager()
    await presence.cleanup_expired_presence()

    now_utc = datetime.datetime.now(datetime.UTC)
    stmt = select(PracticeQueueEntry).where(
        PracticeQueueEntry.status == PracticeQueueStatus.WAITING,
    )
    waiting_entries = (await db.execute(stmt)).scalars().all()
    pruned_count = 0
    for entry in waiting_entries:
        item = await presence.get_queue_entry(entry.user_id)
        if item is None:
            entry.status = PracticeQueueStatus.EXPIRED
            entry.left_at = now_utc
            pruned_count += 1

    if pruned_count > 0:
        await db.commit()
        logger.info("celery_stale_queue_entries_pruned", count=pruned_count)
    return pruned_count


async def cleanup_expired_practice_sessions_core(db: AsyncSession) -> int:
    """Core logic to expire lapsed active sessions and release media rooms."""
    now_utc = datetime.datetime.now(datetime.UTC)
    stmt = select(PracticeSession).where(
        PracticeSession.status == PracticeSessionStatus.ACTIVE,
        PracticeSession.expires_at <= now_utc,
    )
    expired_sessions = (await db.execute(stmt)).scalars().all()
    count = len(expired_sessions)
    for session in expired_sessions:
        session.status = PracticeSessionStatus.EXPIRED
        try:
            get_practice_media_transport().close_room(session.room_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "celery_failed_to_close_media_room",
                room_id=session.room_id,
                error=str(exc),
            )

    if count > 0:
        await db.commit()
        logger.info("celery_expired_practice_sessions_cleaned", count=count)
    return count


async def cleanup_abandoned_practice_sessions_core(db: AsyncSession) -> int:
    """Core logic to mark unjoined waiting sessions as abandoned."""
    now_utc = datetime.datetime.now(datetime.UTC)
    cutoff = now_utc - datetime.timedelta(minutes=10)
    stmt = select(PracticeSession).where(
        PracticeSession.status == PracticeSessionStatus.WAITING,
        PracticeSession.created_at <= cutoff,
    )
    abandoned_sessions = (await db.execute(stmt)).scalars().all()
    count = len(abandoned_sessions)
    for session in abandoned_sessions:
        session.status = PracticeSessionStatus.ABANDONED
        try:
            get_practice_media_transport().close_room(session.room_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "celery_failed_to_close_abandoned_room",
                room_id=session.room_id,
                error=str(exc),
            )

    if count > 0:
        await db.commit()
        logger.info("celery_abandoned_practice_sessions_cleaned", count=count)
    return count


@celery_app.task(name="tasks.cleanup_expired_practice_requests", bind=True)
def cleanup_expired_practice_requests(self) -> dict[str, Any]:
    """Cancel and expire practice requests older than their expiration timestamp (60s)."""

    async def _cleanup() -> int:
        async with async_session_factory() as db:
            return await cleanup_expired_practice_requests_core(db)

    count = run_async(_cleanup())
    return {"status": "success", "expired_requests_count": count}


@celery_app.task(name="tasks.cleanup_stale_practice_queue", bind=True)
def cleanup_stale_practice_queue(self) -> dict[str, Any]:
    """Prune queue entries whose heartbeat TTL has lapsed in Redis."""

    async def _cleanup() -> int:
        async with async_session_factory() as db:
            return await cleanup_stale_practice_queue_core(db)

    count = run_async(_cleanup())
    return {"status": "success", "pruned_queue_entries_count": count}


@celery_app.task(name="tasks.cleanup_expired_practice_sessions", bind=True)
def cleanup_expired_practice_sessions(self) -> dict[str, Any]:
    """Transition completed 25-minute practice sessions to EXPIRED and release media room."""

    async def _cleanup() -> int:
        async with async_session_factory() as db:
            return await cleanup_expired_practice_sessions_core(db)

    count = run_async(_cleanup())
    return {"status": "success", "expired_sessions_count": count}


@celery_app.task(name="tasks.cleanup_abandoned_practice_sessions", bind=True)
def cleanup_abandoned_practice_sessions(self) -> dict[str, Any]:
    """Transition waiting practice sessions that were never joined (> 10m) to ABANDONED."""

    async def _cleanup() -> int:
        async with async_session_factory() as db:
            return await cleanup_abandoned_practice_sessions_core(db)

    count = run_async(_cleanup())
    return {"status": "success", "abandoned_sessions_count": count}


async def cleanup_expired_booking_reservations_core(db: AsyncSession) -> int:
    """Expire temporary held booking reservations past their expiration timestamp."""
    now_utc = datetime.datetime.now(datetime.UTC)
    stmt = (
        select(BookingReservation)
        .where(
            BookingReservation.status == ReservationStatus.HELD,
            BookingReservation.expires_at <= now_utc,
        )
        .with_for_update()
    )
    expired_reservations = list((await db.execute(stmt)).scalars().all())
    count = len(expired_reservations)
    for res in expired_reservations:
        res.status = ReservationStatus.EXPIRED

    if count > 0:
        await db.commit()
        logger.info("celery_expired_booking_reservations_cleaned", count=count)
    return count


@celery_app.task(name="tasks.cleanup_expired_booking_reservations", bind=True)
def cleanup_expired_booking_reservations(self) -> dict[str, Any]:
    """Release held teacher booking slots that were not paid within 15 minutes."""

    async def _cleanup() -> int:
        async with async_session_factory() as db:
            return await cleanup_expired_booking_reservations_core(db)

    count = run_async(_cleanup())
    return {"status": "success", "expired_reservations_count": count}


async def reconcile_billing_daily_core(db: AsyncSession) -> dict[str, Any]:
    """Execute daily financial reconciliation check."""
    from app.modules.billing.reconciliation import BillingReconciliationService

    report = await BillingReconciliationService.reconcile(db)
    logger.info(
        "celery_billing_reconciliation_completed",
        total_findings=report.total_findings,
        healthy=report.healthy,
    )
    return {
        "total_findings": report.total_findings,
        "healthy": report.healthy,
    }


@celery_app.task(name="tasks.reconcile_billing_daily", bind=True)
def reconcile_billing_daily(self) -> dict[str, Any]:
    """Execute daily scheduled financial audit."""

    async def _reconcile() -> dict[str, Any]:
        async with async_session_factory() as db:
            return await reconcile_billing_daily_core(db)

    result = run_async(_reconcile())
    return {"status": "success", "report": result}


@celery_app.task(name="tasks.process_payment_webhook_event", bind=True)
def process_payment_webhook_event(
    self, provider: str, raw_body_str: str, signature: str
) -> dict[str, Any]:
    """Asynchronous processor for queued payment webhooks."""
    from app.modules.billing.service import BillingService

    async def _process() -> dict[str, Any]:
        async with async_session_factory() as db:
            return await BillingService.process_webhook(
                db=db,
                provider_name=provider,
                raw_body=raw_body_str.encode("utf-8"),
                signature_header=signature,
            )

    result = run_async(_process())
    return {"status": "success", "result": result}


async def cleanup_expired_guest_sessions_core(db: AsyncSession) -> dict[str, int]:
    """Delete expired, unclaimed guest sessions in bounded batches.

    A guest session is removable only once it has been expired for at least
    ``GUEST_SESSION_RETENTION_DAYS``; the session's own ``expires_at`` remains
    the authoritative expiration timestamp. Deleting the session relies on the
    database ``ON DELETE CASCADE`` foreign key to remove only the attempts still
    attached to that session (and their answers/scores/delivered items).

    Claimed attempts survive automatically: claiming nulls out
    ``attempts.guest_session_id``, so they are no longer reachable from the
    cascade. Unclaimed but still-valid sessions are never touched. The operation
    is idempotent and safe to rerun.
    """
    from app.core.config import settings
    from app.modules.assessments.models import GuestSession

    now_utc = datetime.datetime.now(datetime.UTC)
    retention = datetime.timedelta(days=settings.GUEST_SESSION_RETENTION_DAYS)
    cutoff = now_utc - retention
    batch_size = max(1, settings.GUEST_SESSION_CLEANUP_BATCH_SIZE)

    # Row locks are only meaningful (and syntactically supported) on
    # PostgreSQL; skip_locked lets a concurrent claim on a locked row proceed
    # instead of blocking cleanup.
    bind = db.get_bind()
    supports_for_update = bind is not None and bind.dialect.name == "postgresql"

    deleted_sessions = 0
    batches = 0
    while True:
        id_stmt = (
            select(GuestSession.id)
            .where(GuestSession.expires_at <= cutoff)
            .order_by(GuestSession.expires_at)
            .limit(batch_size)
        )
        if supports_for_update:
            id_stmt = id_stmt.with_for_update(skip_locked=True)
        session_ids = list((await db.execute(id_stmt)).scalars().all())
        if not session_ids:
            break

        result = await db.execute(delete(GuestSession).where(GuestSession.id.in_(session_ids)))
        batch_deleted = (
            result.rowcount if hasattr(result, "rowcount") and result.rowcount is not None else 0
        )
        deleted_sessions += batch_deleted
        batches += 1
        await db.commit()

        if len(session_ids) < batch_size:
            break

    if deleted_sessions:
        logger.info(
            "celery_expired_guest_sessions_cleaned",
            deleted_sessions=deleted_sessions,
            retention_days=settings.GUEST_SESSION_RETENTION_DAYS,
            batches=batches,
        )
    return {"deleted_sessions_count": deleted_sessions, "batches": batches}


@celery_app.task(name="tasks.cleanup_expired_guest_sessions", bind=True)
def cleanup_expired_guest_sessions(self) -> dict[str, Any]:
    """Delete expired unclaimed guest sessions and their dependent attempts."""

    async def _cleanup() -> dict[str, int]:
        async with async_session_factory() as db:
            return await cleanup_expired_guest_sessions_core(db)

    results = run_async(_cleanup())
    return {"status": "success", "results": results}


def _run_learning_job(drain):
    """Keep asyncpg connections on the event loop that created them."""
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.core.config import settings
    from app.core.database import connect_args
    from app.workers.model_registry import register_domain_models

    async def run():
        register_domain_models()
        engine = create_async_engine(
            settings.DATABASE_URL, connect_args=connect_args, pool_size=2, max_overflow=2
        )
        try:
            sessions = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
            from app.modules.costs import meter

            meter.sessions.set(sessions)
            return await drain(sessions)
        finally:
            await engine.dispose()

    return run_async(run())


@celery_app.task(name="tasks.purge_speaking_audio")
def purge_speaking_audio():
    """Drain revoked, expired and failed temporary recordings without waiting for daily maintenance."""
    from app.modules.speaking.grading import purge

    async def drain(sessions):
        from app.modules.speaking.incidents import purge_incidents

        async with sessions() as db:
            from app.modules.students.learning_privacy import purge_files

            await purge_files(db)
            await purge_incidents(db)
            await purge(db)

    _run_learning_job(drain)


async def cleanup_retention_artifacts_core(db: AsyncSession) -> dict[str, int]:
    now_utc = datetime.datetime.now(datetime.UTC)
    from app.modules.admin.models import AuditEvent
    from app.modules.writing.models import WritingDraftRevision

    # 1. Purge draft revisions older than 7 days
    cutoff_7d = now_utc - datetime.timedelta(days=7)
    stmt_drafts = delete(WritingDraftRevision).where(WritingDraftRevision.created_at <= cutoff_7d)
    draft_res = await db.execute(stmt_drafts)
    purged_drafts = (
        draft_res.rowcount
        if hasattr(draft_res, "rowcount") and draft_res.rowcount is not None
        else 0
    )

    # 2. Anonymize/truncate audit log IP addresses older than 90 days
    cutoff_90d = now_utc - datetime.timedelta(days=90)
    stmt_audit = (
        update(AuditEvent)
        .where(AuditEvent.created_at <= cutoff_90d, AuditEvent.ip_address.isnot(None))
        .values(ip_address="0.0.0.0/0_redacted")
    )
    audit_res = await db.execute(stmt_audit)
    anonymized_ips = (
        audit_res.rowcount
        if hasattr(audit_res, "rowcount") and audit_res.rowcount is not None
        else 0
    )

    await db.commit()
    logger.info(
        "celery_retention_artifacts_cleaned",
        purged_drafts=purged_drafts,
        anonymized_ips=anonymized_ips,
    )
    return {
        "purged_drafts_count": purged_drafts,
        "anonymized_ips_count": anonymized_ips,
    }


@celery_app.task(name="tasks.cleanup_retention_artifacts", bind=True)
def cleanup_retention_artifacts(self) -> dict[str, Any]:
    """Execute periodic GDPR and data retention minimization job."""

    async def _cleanup() -> dict[str, int]:
        async with async_session_factory() as db:
            return await cleanup_retention_artifacts_core(db)

    results = run_async(_cleanup())
    return {"status": "success", "results": results}


async def recalculate_student_readiness_core(
    db: AsyncSession, student_id_str: str
) -> dict[str, Any]:
    """Recalculate student readiness and generate immutable snapshot."""
    import uuid

    from app.modules.learning.readiness_engine import ReadinessEngine

    student_id = uuid.UUID(student_id_str)
    profile = await ReadinessEngine.recalculate_student_readiness(db, student_id)
    return {
        "student_id": student_id_str,
        "overall_estimate": profile.overall_estimate,
        "readiness_band": profile.readiness_band.value
        if hasattr(profile.readiness_band, "value")
        else str(profile.readiness_band),
        "confidence": profile.confidence,
    }


@celery_app.task(name="tasks.recalculate_student_readiness", bind=True)
def recalculate_student_readiness_task(self, student_id: str) -> dict[str, Any]:
    """Background task to recalculate a student's readiness profile and snapshot."""

    async def _recalc() -> dict[str, Any]:
        async with async_session_factory() as db:
            return await recalculate_student_readiness_core(db, student_id)

    res = run_async(_recalc())
    return {"status": "success", "data": res}


async def audit_exercise_effectiveness_core(db: AsyncSession) -> int:
    """Compute aggregate pre/post scores and observed improvement for exercises."""
    from app.modules.learning.models import (
        Exercise,
        ExerciseAttempt,
        ExerciseEffectiveness,
        ExerciseSkill,
    )

    # Query exercises with attempts
    stmt = select(Exercise).where(Exercise.is_published.is_(True))
    exercises = (await db.execute(stmt)).scalars().all()
    updated_count = 0

    for ex in exercises:
        attempts_stmt = select(ExerciseAttempt).where(ExerciseAttempt.exercise_id == ex.id)
        attempts = (await db.execute(attempts_stmt)).scalars().all()
        if not attempts:
            continue

        attempts_count = len(attempts)
        correct_count = sum(1 for a in attempts if a.is_correct)
        completion_rate = round(correct_count / attempts_count, 2)

        # Average score on attempts
        avg_score = (
            round(sum(a.points_awarded for a in attempts) / attempts_count * 100.0, 1)
            if attempts_count > 0
            else 0.0
        )

        # Link to skills
        skills_stmt = select(ExerciseSkill.skill_id).where(ExerciseSkill.exercise_id == ex.id)
        skill_ids = (await db.execute(skills_stmt)).scalars().all()

        for s_id in skill_ids:
            eff = await db.scalar(
                select(ExerciseEffectiveness).where(
                    ExerciseEffectiveness.exercise_id == ex.id,
                    ExerciseEffectiveness.skill_id == s_id,
                )
            )
            if not eff:
                eff = ExerciseEffectiveness(
                    exercise_id=ex.id,
                    skill_id=s_id,
                    attempts=attempts_count,
                    completion_rate=completion_rate,
                    average_pre_score=50.0,
                    average_post_score=avg_score,
                    observed_improvement=round(max(0.0, avg_score - 50.0), 1),
                )
                db.add(eff)
            else:
                eff.attempts = attempts_count
                eff.completion_rate = completion_rate
                eff.average_post_score = avg_score
                eff.observed_improvement = round(max(0.0, avg_score - eff.average_pre_score), 1)

            updated_count += 1

    if updated_count > 0:
        await db.commit()
        logger.info("celery_exercise_effectiveness_audited", count=updated_count)
    return updated_count


@celery_app.task(name="tasks.audit_exercise_effectiveness_daily", bind=True)
def audit_exercise_effectiveness_daily_task(self) -> dict[str, Any]:
    """Periodic task calculating observed improvement after practice for exercises."""

    async def _audit() -> int:
        async with async_session_factory() as db:
            return await audit_exercise_effectiveness_core(db)

    count = run_async(_audit())
    return {"status": "success", "exercises_audited": count}


async def generate_daily_beta_report_core(db: AsyncSession) -> dict[str, Any]:
    """Aggregates executive beta metrics for the daily operations briefing."""
    from app.modules.analytics.service import AnalyticsService

    overview = await AnalyticsService.get_overview_metrics(db=db, date_range="last_24_hours")
    report = {
        "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
        "total_registered": overview.total_registered_users,
        "active_users": overview.active_users,
        "activated_users": overview.activated_users,
        "activation_rate": overview.activation_rate,
        "ai_cost_usd": overview.ai_estimated_cost,
        "total_revenue_usd": overview.total_revenue,
        "assessments_completed": overview.assessments_completed,
    }
    logger.info("celery_daily_beta_report_generated", **report)
    return report


@celery_app.task(name="tasks.generate_daily_beta_report", bind=True)
def generate_daily_beta_report_task(self) -> dict[str, Any]:
    """Generates daily executive summary of private beta metrics."""

    async def _run() -> dict[str, Any]:
        async with async_session_factory() as db:
            return await generate_daily_beta_report_core(db)

    report = run_async(_run())
    return {"status": "success", "report": report}


async def detect_operational_anomalies_core(db: AsyncSession) -> list[dict[str, Any]]:
    """Scans telemetry for operational anomalies such as payment drops, AI failure spikes, or stalled queues."""
    from app.modules.analytics.service import AnalyticsService

    anomalies: list[dict[str, Any]] = []

    # 1. Check AI failure rates
    ai_analytics = await AnalyticsService.get_ai_analytics(db=db)
    if ai_analytics.ai_failure_rate > 0.05:
        anomalies.append(
            {
                "severity": "high",
                "type": "ai_failure_spike",
                "message": f"AI failure rate elevated at {ai_analytics.ai_failure_rate * 100:.1f}%",
            }
        )

    # 2. Check billing failure rates
    billing = await AnalyticsService.get_billing_analytics(db=db)
    if billing.failed_payments > 5 and billing.successful_payments == 0:
        anomalies.append(
            {
                "severity": "critical",
                "type": "payment_failure_anomaly",
                "message": f"Consecutive failed payments ({billing.failed_payments}) with zero successes",
            }
        )

    # 3. Check content expiration rate
    content = await AnalyticsService.get_content_analytics(db=db)
    if content.average_expiration_rate > 0.40:
        anomalies.append(
            {
                "severity": "medium",
                "type": "assessment_abandonment_spike",
                "message": f"Assessment expiration rate is high ({content.average_expiration_rate * 100:.1f}%)",
            }
        )

    if anomalies:
        logger.warning(
            "operational_anomalies_detected", anomaly_count=len(anomalies), anomalies=anomalies
        )
    else:
        logger.info("operational_anomalies_scan_clean")

    return anomalies


@celery_app.task(name="tasks.detect_operational_anomalies", bind=True)
def detect_operational_anomalies_task(self) -> dict[str, Any]:
    """Scans platform telemetry for operational degradation and automated alerts."""

    async def _run() -> list[dict[str, Any]]:
        async with async_session_factory() as db:
            return await detect_operational_anomalies_core(db)

    anomalies = run_async(_run())
    return {"status": "success", "anomalies_detected": len(anomalies), "anomalies": anomalies}


async def evaluate_speaking_exam_core(db: AsyncSession, exam_id: Any) -> dict[str, Any]:
    """Evaluates a completed TEF speaking exam using all recorded turns from PostgreSQL."""
    import uuid

    from sqlalchemy.orm import selectinload

    from app.core.config import settings
    from app.modules.speaking.enums import (
        SpeakingEvaluatorType,
        SpeakingExamState,
        SpeakingSessionState,
        SpeakingTurnSpeaker,
    )
    from app.modules.speaking.models import (
        SpeakingEvaluation,
        SpeakingExam,
        SpeakingSection,
    )
    from app.modules.speaking.providers.gemini_live import GeminiSpeakingEvaluator

    if isinstance(exam_id, str):
        exam_uuid = uuid.UUID(exam_id)
    else:
        exam_uuid = exam_id

    db.expire_all()

    stmt = (
        select(SpeakingExam)
        .where(SpeakingExam.id == exam_uuid)
        .options(
            selectinload(SpeakingExam.sections).selectinload(SpeakingSection.turns),
            selectinload(SpeakingExam.session),
        )
        .with_for_update()
    )
    res = await db.execute(stmt)
    exam = res.scalar_one_or_none()
    if not exam:
        logger.error("evaluate_speaking_exam_not_found", exam_id=str(exam_uuid))
        return {"status": "error", "message": f"Exam {exam_uuid} not found"}

    # Idempotency check: if already evaluated and has evaluation_id, return existing evaluation
    if exam.status == SpeakingExamState.EVALUATED and exam.evaluation_id is not None:
        logger.info(
            "speaking_exam_already_evaluated",
            exam_id=str(exam_uuid),
            evaluation_id=str(exam.evaluation_id),
        )
        return {
            "status": "already_evaluated",
            "exam_id": str(exam_uuid),
            "evaluation_id": str(exam.evaluation_id),
        }

    # Mark as evaluating
    exam.status = SpeakingExamState.EVALUATING
    await db.commit()

    # Re-fetch after commit with locks and fresh state
    res = await db.execute(stmt)
    exam = res.scalar_one_or_none()
    if not exam:
        return {"status": "error", "message": f"Exam {exam_uuid} not found"}

    if exam.voice_plan:
        if not exam.consent_at:
            raise ValueError("Missing audio processing consent")
        from app.modules.speaking.grading import grade
        from app.modules.speaking.incidents import record_verification_privacy

        result = await grade(exam)
        record_verification_privacy(db, exam)
        if exam.voice_plan.get("mode") == "free":
            from app.modules.speaking.progress import record_progress

            await record_progress(db, exam, result)
        evaluation = SpeakingEvaluation(
            session_id=exam.session_id,
            exam_id=exam.id,
            student_id=exam.student_id,
            evaluator_type=SpeakingEvaluatorType.AI,
            evaluator_model=settings.GEMINI_EVAL_MODEL,
            evaluation_version="v2",
            is_official_tef=False,
            **result,
        )
    else:
        # Assemble evidence snapshot preserving exact chronological turns
        evidence_snapshot = {
            "exam_id": str(exam.id),
            "student_id": str(exam.student_id),
            "target_level": exam.target_level,
            "sections": [
                {
                    "section_type": sec.section_type.value,
                    "sequence": sec.sequence,
                    "title": sec.title,
                    "prompt_topic": sec.prompt_topic,
                    "duration_seconds": sec.duration_seconds,
                    "turns": [
                        {
                            "turn_number": turn.turn_number,
                            "speaker": turn.speaker.value,
                            "content_text": turn.content_text,
                            "transcript_status": turn.transcript_status.value,
                            "audio_storage_key": turn.audio_storage_key,
                            "audio_duration_seconds": turn.audio_duration_seconds,
                            "interrupted": turn.interrupted,
                            "interruption_reason": turn.interruption_reason,
                            "transcription_confidence": turn.transcription_confidence,
                            "started_at": turn.started_at.isoformat() if turn.started_at else None,
                            "completed_at": turn.completed_at.isoformat()
                            if turn.completed_at
                            else None,
                        }
                        for turn in sorted(sec.turns, key=lambda t: t.turn_number)
                    ],
                }
                for sec in sorted(exam.sections, key=lambda s: s.sequence)
            ],
        }

        # Format transcript for evaluation
        all_turns_text: list[str] = []
        for sec in sorted(exam.sections, key=lambda s: s.sequence):
            all_turns_text.append(f"\n=== {sec.title.upper()} ({sec.prompt_topic}) ===")
            for turn in sorted(sec.turns, key=lambda t: t.turn_number):
                role_label = (
                    "EXAMINATEUR" if turn.speaker == SpeakingTurnSpeaker.EXAMINER else "CANDIDAT"
                )
                all_turns_text.append(f"{role_label}: {turn.content_text or '[aucun texte]'}")
        full_transcript = "\n".join(all_turns_text) if len(all_turns_text) > 2 else None

        # Call evaluator
        evaluator = GeminiSpeakingEvaluator()
        eval_model_name = "gemini-2.5-flash" if settings.GEMINI_API_KEY else "mock"
        evaluator_type = (
            SpeakingEvaluatorType.AI if settings.GEMINI_API_KEY else SpeakingEvaluatorType.MOCK
        )

        from app.modules.costs import meter

        meter.identify("student", exam.student_id, exam.session_id)
        eval_result = await evaluator.evaluate_session(
            topic=exam.topic,
            level=exam.target_level,
            duration_seconds=exam.total_duration_minutes * 60,
            transcript=full_transcript,
        )

        evaluation = SpeakingEvaluation(
            session_id=exam.session_id,
            exam_id=exam.id,
            student_id=exam.student_id,
            evaluator_user_id=None,
            evaluator_type=evaluator_type,
            evaluator_model=eval_model_name,
            evaluation_version="v1",
            evaluation_prompt=full_transcript,
            evidence_snapshot=evidence_snapshot,
            estimated_level=eval_result.estimated_level,
            fluency=eval_result.fluency,
            vocabulary=eval_result.vocabulary,
            grammar=eval_result.grammar,
            coherence=eval_result.coherence,
            pronunciation=eval_result.pronunciation,
            overall_score=eval_result.overall_score,
            strengths=eval_result.strengths,
            weaknesses=eval_result.weaknesses,
            recommendations=eval_result.recommendations,
            detailed_feedback=eval_result.detailed_feedback,
            is_official_tef=False,
        )
    db.add(evaluation)
    await db.flush()

    # Link to exam
    exam.evaluation_id = evaluation.id
    exam.status = SpeakingExamState.EVALUATED
    now = datetime.datetime.now(datetime.UTC)
    exam.completed_at = exam.completed_at or now

    # Also link to session if present
    if exam.session:
        exam.session.status = SpeakingSessionState.COMPLETED
        exam.session.evaluation = evaluation

    # Skills attachment and ReadinessEngine ingestion via canonical taxonomy
    from app.modules.learning.evaluation_mapper import EvaluationSkillMapper

    if evaluation.overall_score is not None and evaluation.estimated_level != "N/D":
        await EvaluationSkillMapper.apply_speaking_evaluation_evidence(
            db=db,
            evaluation=evaluation,
            student_id=exam.student_id,
            section_context="both",
        )
    elif exam.voice_plan:
        # A short or guided conversation may still contain verified practice.
        from app.modules.learning.journey_service import JourneyService

        await JourneyService.complete(
            db,
            exam.student_id,
            "feedback",
            evaluation.id,
            exam.session_id or evaluation.id,
            "speaking",
        )

    await db.commit()
    if exam.consent_at:
        from app.modules.speaking.grading import purge

        await purge(db, exam.id)
    logger.info(
        "speaking_exam_evaluated_successfully",
        exam_id=str(exam.id),
        evaluation_id=str(evaluation.id),
        overall_score=evaluation.overall_score,
        estimated_level=evaluation.estimated_level,
    )
    return {
        "status": "success",
        "exam_id": str(exam.id),
        "evaluation_id": str(evaluation.id),
        "overall_score": evaluation.overall_score,
        "estimated_level": evaluation.estimated_level,
    }


@celery_app.task(name="tasks.evaluate_speaking_exam", bind=True)
def evaluate_speaking_exam_task(self, exam_id: str) -> dict[str, Any]:
    """Celery background task evaluating a completed TEF speaking exam with Gemini AI."""

    async def _run() -> dict[str, Any]:
        async with async_session_factory() as db:
            from app.modules.billing.learning_access import LearningAccess
            from app.modules.billing.learning_access_models import LearningUsage
            from app.modules.speaking.enums import SpeakingExamState
            from app.modules.speaking.models import SpeakingExam

            try:
                result = await evaluate_speaking_exam_core(db, exam_id)
                exam = await db.get(SpeakingExam, uuid.UUID(exam_id))
                usage = (
                    await db.scalar(
                        select(LearningUsage).where(
                            LearningUsage.feature == "ai_speaking",
                            LearningUsage.target_id == exam.session_id,
                        )
                    )
                    if exam
                    else None
                )
                if usage:
                    usage.status = "consumed"
                await db.commit()
                return result
            except Exception:
                await db.rollback()
                exam = await db.get(SpeakingExam, uuid.UUID(exam_id))
                if exam:
                    exam.status = SpeakingExamState.FAILED
                    usage = await db.scalar(
                        select(LearningUsage).where(
                            LearningUsage.feature == "ai_speaking",
                            LearningUsage.target_id == exam.session_id,
                        )
                    )
                    if usage:
                        await LearningAccess.release(
                            db, usage.user_id, "ai_speaking", usage.reference
                        )
                    await db.commit()
                logger.exception("speaking_feedback_failed", exam_id=exam_id)
                return {"status": "failed", "exam_id": exam_id}

    return run_async(_run())


@celery_app.task(name="tasks.project_student_learning")
def project_student_learning_task():
    """Drain PostgreSQL completion outbox; failed transactions remain pending for retry."""

    async def drain(sessions):
        from sqlalchemy import or_

        from app.modules.billing.learning_referrals import ReferralService
        from app.modules.learning.journey_models import LearningCompletion
        from app.modules.learning.journey_projection import project_student

        async with sessions() as db:
            user_ids = list(
                (
                    await db.scalars(
                        select(LearningCompletion.user_id)
                        .where(
                            LearningCompletion.projected_at.is_(None),
                            or_(
                                LearningCompletion.next_retry_at.is_(None),
                                LearningCompletion.next_retry_at
                                <= datetime.datetime.now(datetime.UTC),
                            ),
                        )
                        .distinct()
                        .limit(50)
                    )
                ).all()
            )
        for user_id in user_ids:
            try:
                async with sessions() as db:
                    await project_student(db, user_id)
                    await db.commit()
                if "qualify-learning-referrals" in celery_app.conf.beat_schedule:
                    async with sessions() as db:
                        await ReferralService.qualify(db, user_id)
                        await db.commit()
            except Exception:
                async with sessions() as db:
                    failed = (
                        await db.scalars(
                            select(LearningCompletion)
                            .where(
                                LearningCompletion.user_id == user_id,
                                LearningCompletion.projected_at.is_(None),
                            )
                            .limit(500)
                        )
                    ).all()
                    for event in failed:
                        event.retry_count += 1
                        event.next_retry_at = datetime.datetime.now(
                            datetime.UTC
                        ) + datetime.timedelta(
                            seconds=min(3600, 30 * 2 ** min(event.retry_count, 7))
                        )
                    await db.commit()
                logger.exception("learning_projection_failed", user_id=str(user_id))
        from app.modules.learning.unified import refresh_due

        async with sessions() as db:
            await refresh_due(db)
        return {"students": len(user_ids)}

    return _run_learning_job(drain)


@celery_app.task(name="tasks.process_learning_feedback")
def process_learning_feedback_task():
    async def drain(sessions):
        from sqlalchemy import or_

        from app.core.exceptions import AppException
        from app.core.storage import storage_service
        from app.modules.learning.journey_models import ProductionFeedbackJob
        from app.modules.learning.production_feedback import FeedbackService

        async with sessions() as db:
            jobs = list(
                (
                    await db.scalars(
                        select(ProductionFeedbackJob.id)
                        .where(
                            or_(
                                ProductionFeedbackJob.status == "queued",
                                (ProductionFeedbackJob.status == "processing")
                                & (
                                    ProductionFeedbackJob.updated_at
                                    < datetime.datetime.now(datetime.UTC)
                                    - datetime.timedelta(minutes=10)
                                ),
                            )
                        )
                        .limit(2)
                    )
                ).all()
            )
        for job_id in jobs:
            async with sessions() as db:
                job = await db.scalar(
                    select(ProductionFeedbackJob)
                    .where(ProductionFeedbackJob.id == job_id)
                    .with_for_update(skip_locked=True)
                )
                if (
                    not job
                    or job.status not in ("queued", "processing")
                    or (
                        job.status == "processing"
                        and (
                            job.updated_at
                            if job.updated_at.tzinfo
                            else job.updated_at.replace(tzinfo=datetime.UTC)
                        )
                        > datetime.datetime.now(datetime.UTC) - datetime.timedelta(minutes=10)
                    )
                ):
                    continue
                try:
                    job.status = "processing"
                    await db.commit()
                    await FeedbackService.process(db, job, storage_service)
                    await db.commit()
                except Exception as exc:
                    await db.rollback()
                    job = await db.get(ProductionFeedbackJob, job_id)
                    await FeedbackService.fail(db, job)
                    await db.commit()
                    if job.feature == "ai_speaking":
                        # Model validation errors may contain transcript fragments.
                        logger.warning(
                            "speaking_feedback_failed",
                            job_id=str(job_id),
                            error_type=type(exc).__name__,
                            reason=exc.code if isinstance(exc, AppException) else None,
                        )
                    else:
                        logger.exception("learning_feedback_failed", job_id=str(job_id))
        return {"jobs": len(jobs)}

    return _run_learning_job(drain)


@celery_app.task(name="tasks.release_simulation_reservations")
def release_simulation_reservations_task():
    async def drain(sessions):
        from app.modules.billing.assessment_usage import settle_elapsed_holds
        from app.modules.learning.exam_session import recover_elapsed
        from app.modules.learning.simulations import release_expired_runs

        async with sessions() as db:
            runs = await release_expired_runs(db)
            holds = await settle_elapsed_holds(db)
            await db.commit()
            recovered = await recover_elapsed(db)
            return {"runs": runs, "test_holds": holds, "recovered": recovered}

    return _run_learning_job(drain)


@celery_app.task(name="tasks.weekly_learning_summaries")
def weekly_learning_summaries_task():
    from app.core.config import settings

    if not (settings.LEARNING_REMINDERS_ENABLED and settings.SMTP_HOST and settings.SMTP_FROM):
        return {"sent": 0}

    async def send():
        from app.modules.learning.journey_models import WeeklyReminderDelivery
        from app.modules.learning.reminders import SMTPReminderProvider, send_weekly_summary

        now = datetime.datetime.now(datetime.UTC).date()
        week = now - datetime.timedelta(days=now.weekday())
        from app.modules.users.models import StudentProfile, User

        async with async_session_factory() as db:
            ids = list(
                (
                    await db.scalars(
                        select(User.id)
                        .join(StudentProfile)
                        .where(
                            User.is_verified.is_(True),
                            User.is_active.is_(True),
                            ~select(WeeklyReminderDelivery.id)
                            .where(
                                WeeklyReminderDelivery.user_id == User.id,
                                WeeklyReminderDelivery.week_start == week,
                                WeeklyReminderDelivery.status == "sent",
                            )
                            .exists(),
                            StudentProfile.learning_preferences["email_reminders"]
                            .as_boolean()
                            .is_(True),
                        )
                        .order_by(User.id)
                        .limit(5)
                    )
                ).all()
            )
        sent = 0
        for user_id in ids:
            async with async_session_factory() as db:
                try:
                    user = await db.get(User, user_id)
                    sent += int(await send_weekly_summary(db, user, SMTPReminderProvider()))
                    await db.commit()
                except Exception:
                    await db.rollback()
                    logger.exception("weekly_learning_summary_failed", user_id=str(user_id))
        return {"sent": sent}

    return run_async(send())


@celery_app.task(name="tasks.qualify_learning_referrals")
def qualify_learning_referrals_task():
    async def qualify():
        from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

        from app.core.config import settings
        from app.core.database import connect_args
        from app.modules.billing.learning_access_models import LearningReferral
        from app.modules.billing.learning_referrals import ReferralService
        from app.workers.model_registry import register_domain_models

        if not ReferralService.enabled():
            return {"checked": 0}
        register_domain_models()
        # Each Celery run gets its own event loop. Limit this pool to that run.
        engine = create_async_engine(
            settings.DATABASE_URL, connect_args=connect_args, pool_size=1, max_overflow=0
        )
        sessions = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        try:
            async with sessions() as db:
                users = (
                    await db.scalars(
                        select(LearningReferral.invitee_id)
                        .where(LearningReferral.status == "qualifying")
                        .order_by(LearningReferral.updated_at, LearningReferral.id)
                        .limit(200)
                    )
                ).all()
            for user_id in users:
                async with sessions() as db:
                    await ReferralService.qualify(db, user_id)
                    await db.commit()
            return {"checked": len(users)}
        finally:
            await engine.dispose()

    return run_async(qualify())


@celery_app.task(name="tasks.monitor_operations")
def monitor_operations():
    from app.modules.costs.tasks import monitor

    return _run_learning_job(monitor)


@celery_app.task(name="tasks.import_google_billing")
def import_google_billing():
    from app.modules.costs.tasks import sync

    return _run_learning_job(sync)
