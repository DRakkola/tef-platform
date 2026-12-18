"""Celery application configuration with Redis broker and backend."""

import os
import ssl

from celery import Celery, bootsteps
from kombu import Queue

from app.core.config import settings


def redis_tls_options(url: str) -> dict[str, object] | None:
    """Provide the TLS settings required by Celery's rediss broker and backend."""
    if not url.lower().startswith("rediss://"):
        return None
    return {"ssl_cert_reqs": ssl.CERT_REQUIRED, "ssl_check_hostname": True}


celery_app = Celery(
    "tef_worker",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    broker_use_ssl=redis_tls_options(settings.CELERY_BROKER_URL),
    redis_backend_use_ssl=redis_tls_options(settings.CELERY_RESULT_BACKEND),
    task_queues=(
        Queue("celery", routing_key="celery"),
        Queue("listening_audio", routing_key="listening_audio"),
    ),
    task_routes={
        "tasks.run_listening_audio_job": {
            "queue": "listening_audio",
            "routing_key": "listening_audio",
        }
    },
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 5 minutes maximum runtime for worker tasks
    worker_prefetch_multiplier=1,
    task_acks_late=True,  # Only ack task when execution finishes successfully
    task_reject_on_worker_lost=True,  # Re-queue task if worker process is abruptly terminated
    broker_connection_retry_on_startup=True,  # Retry connecting to broker on worker launch
    task_default_retry_delay=30,  # Default retry delay in seconds
    task_max_retries=3,  # Cap default retries
    beat_schedule={
        "monitor-operations": {"task": "tasks.monitor_operations", "schedule": 300.0},
        "import-google-billing": {"task": "tasks.import_google_billing", "schedule": 21600.0},
        "qualify-learning-referrals": {
            "task": "tasks.qualify_learning_referrals",
            "schedule": 300.0,
        },
        "weekly-learning-summaries": {
            "task": "tasks.weekly_learning_summaries",
            "schedule": 300.0,
        },
        "process-learning-feedback": {"task": "tasks.process_learning_feedback", "schedule": 15.0},
        "project-student-learning": {"task": "tasks.project_student_learning", "schedule": 30.0},
        "release-simulation-reservations": {
            "task": "tasks.release_simulation_reservations",
            "schedule": 60.0,
        },
        "cleanup-expired-practice-requests-every-minute": {
            "task": "tasks.cleanup_expired_practice_requests",
            "schedule": 60.0,
        },
        "cleanup-stale-practice-queue-every-minute": {
            "task": "tasks.cleanup_stale_practice_queue",
            "schedule": 60.0,
        },
        "cleanup-expired-practice-sessions-every-minute": {
            "task": "tasks.cleanup_expired_practice_sessions",
            "schedule": 60.0,
        },
        "cleanup-abandoned-practice-sessions-every-5-minutes": {
            "task": "tasks.cleanup_abandoned_practice_sessions",
            "schedule": 300.0,
        },
        "cleanup-expired-booking-reservations-every-5-minutes": {
            "task": "tasks.cleanup_expired_booking_reservations",
            "schedule": 300.0,
        },
        "reconcile-billing-daily": {
            "task": "tasks.reconcile_billing_daily",
            "schedule": 86400.0,  # Once per day
        },
        "cleanup-speaking-audio": {"task": "tasks.purge_speaking_audio", "schedule": 300.0},
        "cleanup-retention-artifacts-daily": {
            "task": "tasks.cleanup_retention_artifacts",
            "schedule": 86400.0,  # Once per day
        },
        "cleanup-expired-guest-sessions-daily": {
            "task": "tasks.cleanup_expired_guest_sessions",
            "schedule": 86400.0,  # Once per day
        },
        "audit-exercise-effectiveness-daily": {
            "task": "tasks.audit_exercise_effectiveness_daily",
            "schedule": 86400.0,  # Once per day
        },
    },
)

if settings.CELERY_BEAT_TASKS:
    celery_app.conf.beat_schedule = {
        name: entry
        for name, entry in celery_app.conf.beat_schedule.items()
        if entry["task"] in settings.CELERY_BEAT_TASKS
    }


if os.getenv("TEF_EMBEDDED_BEAT") == "1":
    from celery.beat import EmbeddedService

    class EmbeddedSchedule(bootsteps.StartStopStep):
        """Use the worker lifecycle to run a single scheduler thread."""

        def create(self, worker):
            if worker.beat:
                raise RuntimeError("Embedded Beat cannot be combined with -B")
            return EmbeddedService(
                worker.app, thread=True, schedule_filename=worker.schedule_filename
            )

    celery_app.steps["worker"].add(EmbeddedSchedule)
