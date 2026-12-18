"""Operational Health Service: deep dependency probes and system status aggregation."""

import asyncio
import datetime
import time

import structlog

from app.core.config import settings
from app.core.database import check_db_health
from app.core.redis import check_redis_health
from app.core.storage import check_storage_health
from app.modules.analytics.schemas import (
    HealthCheckSubsystem,
    HealthDashboardResponse,
)

logger = structlog.get_logger("tef-api.health")


class HealthService:
    """Probes all platform infrastructure components and third-party integrations."""

    @classmethod
    async def check_platform_health(cls, db=None) -> HealthDashboardResponse:
        """Executes active probes across API, PostgreSQL, Redis, MinIO, Celery, AI, and Payment subsystems."""
        now = datetime.datetime.now(datetime.UTC)
        subsystems: list[HealthCheckSubsystem] = []

        # 1. API Core
        subsystems.append(
            HealthCheckSubsystem(
                name="api_core",
                status="healthy",
                latency_ms=None,
                message=f"Environment: {settings.ENVIRONMENT}, Version: {settings.APP_VERSION}",
                last_checked_at=now,
            )
        )

        # 2. Database (PostgreSQL 18)
        t0 = time.perf_counter()
        db_ok = await check_db_health()
        db_latency = round((time.perf_counter() - t0) * 1000, 2)
        subsystems.append(
            HealthCheckSubsystem(
                name="database_postgresql",
                status="healthy" if db_ok else "failed",
                latency_ms=db_latency,
                message="PostgreSQL connection pool responsive"
                if db_ok
                else "Database connection timeout or error",
                last_checked_at=now,
            )
        )

        # 3. Redis 7.4 (Cache & Sessions)
        t0 = time.perf_counter()
        redis_ok = await check_redis_health()
        redis_latency = round((time.perf_counter() - t0) * 1000, 2)
        subsystems.append(
            HealthCheckSubsystem(
                name="redis_cache",
                status="healthy" if redis_ok else "failed",
                latency_ms=redis_latency,
                message="Redis ping PONG received" if redis_ok else "Redis ping failed",
                last_checked_at=now,
            )
        )

        # 4. Storage (MinIO / S3)
        t0 = time.perf_counter()
        storage_ok = await asyncio.to_thread(check_storage_health)
        storage_latency = round((time.perf_counter() - t0) * 1000, 2)
        subsystems.append(
            HealthCheckSubsystem(
                name="storage_minio",
                status="healthy" if storage_ok else "failed",
                latency_ms=storage_latency,
                message="Bucket access verified" if storage_ok else "Object storage unreachable",
                last_checked_at=now,
            )
        )

        from sqlalchemy import select

        from app.modules.billing.learning_access import utc
        from app.modules.billing.models import PaymentWebhookEvent
        from app.modules.costs.models import Control, ProviderAttempt, Receipt

        def add(name, at, ok, max_age, latency=None):
            fresh = at and now - utc(at) < max_age
            subsystems.append(
                HealthCheckSubsystem(
                    name=name,
                    status=("healthy" if ok else "failed") if fresh else "unknown",
                    latency_ms=latency if fresh else None,
                    last_checked_at=utc(at) if at else now,
                    message="Dernière activité observée" if fresh else "Aucune observation récente",
                )
            )

        beat = await db.get(Control, "worker") if db else None
        add(
            "celery_workers",
            datetime.datetime.fromisoformat(beat.value["at"]) if beat else None,
            True,
            datetime.timedelta(minutes=12),
        )
        ai = (
            (
                await db.execute(
                    select(ProviderAttempt.performed_at, Receipt.outcome, Receipt.latency_ms)
                    .join(Receipt, Receipt.attempt_id == ProviderAttempt.id)
                    .order_by(ProviderAttempt.performed_at.desc())
                    .limit(1)
                )
            ).first()
            if db
            else None
        )
        add(
            "ai_provider",
            ai[0] if ai else None,
            ai and ai[1] == "ok",
            datetime.timedelta(hours=1),
            ai[2] if ai else None,
        )
        payment = (
            await db.scalar(
                select(PaymentWebhookEvent)
                .where(PaymentWebhookEvent.provider == "stripe")
                .order_by(PaymentWebhookEvent.received_at.desc())
                .limit(1)
            )
            if db
            else None
        )
        add(
            "payment_gateway",
            payment.received_at if payment else None,
            payment and payment.processed_at,
            datetime.timedelta(days=1),
        )
        add("practice_pool_websockets", None, False, datetime.timedelta())
        add("smtp", None, False, datetime.timedelta())
        if db:
            from sqlalchemy import func, union_all

            from app.modules.admin.enums import AIGenerationJobStatus
            from app.modules.admin.listening_models import ListeningAudioJob
            from app.modules.admin.models import AIGenerationJob
            from app.modules.learning.journey_models import ProductionFeedbackJob

            queue = union_all(
                select(AIGenerationJob.created_at).where(
                    AIGenerationJob.status == AIGenerationJobStatus.QUEUED
                ),
                select(ListeningAudioJob.created_at).where(ListeningAudioJob.status == "queued"),
                select(ProductionFeedbackJob.created_at).where(
                    ProductionFeedbackJob.status == "queued"
                ),
            ).subquery()
            size, oldest = (
                await db.execute(select(func.count(), func.min(queue.c.created_at)))
            ).one()
            minutes = max(0, int((now - utc(oldest)).total_seconds() / 60)) if oldest else 0
            subsystems.append(
                HealthCheckSubsystem(
                    name="ai_queue",
                    status="degraded" if minutes >= 15 else "healthy",
                    latency_ms=None,
                    message=f"{size} en attente · plus ancienne tâche {minutes} min",
                    last_checked_at=now,
                )
            )
        # Determine overall status
        failed_critical = not (db_ok and redis_ok)
        any_failed = any(s.status == "failed" for s in subsystems)
        any_degraded = any(s.status == "degraded" for s in subsystems)

        if failed_critical:
            overall = "failed"
        elif any_failed or any_degraded:
            overall = "degraded"
        else:
            overall = "healthy"

        return HealthDashboardResponse(
            overall_status=overall,
            subsystems=subsystems,
            server_timestamp=now,
        )
