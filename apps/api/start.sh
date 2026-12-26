#!/bin/sh
set -e

echo "=================================================="
echo " TEF Platform — Starting Application Container    "
echo "=================================================="

# Alembic owns version-column compatibility and schema upgrades in one connection.
if [ "${AUTO_MIGRATE:-true}" = "true" ]; then
    echo "[STARTUP] Applying database migrations (alembic upgrade head)..."
    alembic upgrade head
    echo "[STARTUP] Database migrations completed successfully."
fi

# Seed database if not explicitly disabled via AUTO_SEED=false
if [ "$AUTO_SEED" != "false" ]; then
    echo "[STARTUP] Verifying initial platform seed data..."
    python -m app.cli.seed || echo "[STARTUP] Warning: Seeding step completed with warnings, continuing startup."
fi

# Opt-in release check. Uses no student data or HTTP administration endpoint.
if [ "${VERIFY_PRIVATE_STORAGE_ON_START:-false}" = "true" ]; then
    python -m app.cli.verify_private_storage
fi

# Start Celery worker in background if REDIS_URL is provided
if [ -n "$REDIS_URL" ] && [ "${EMBEDDED_CELERY_ENABLED:-true}" = "true" ]; then
    echo "[STARTUP] Starting Celery background worker with embedded Beat scheduler..."
    # The non-root container cannot write in /app. Beat only stores scheduling
    # metadata here. The jobs and their results remain in PostgreSQL.
    beat_dir=$(mktemp -d /tmp/tef-beat.XXXXXXXX)
    if [ "$ENVIRONMENT" = "production" ] && [ -z "$CELERY_BEAT_TASKS" ]; then
        export CELERY_BEAT_TASKS='["tasks.process_learning_feedback","tasks.project_student_learning","tasks.purge_speaking_audio","tasks.release_simulation_reservations"]'
    fi
    # Keep the worker separate from HTTP, with one job at a time. Avoid two
    # additional forked Python interpreters on the shared 512 MiB instance.
    TEF_EMBEDDED_BEAT=1 celery -A app.core.celery_app worker --pool=threads \
        --schedule "$beat_dir/schedule" --without-gossip --without-mingle -l INFO -c 1 &
fi

RELOAD_ARGS=""
if [ "$ENVIRONMENT" = "development" ] || [ "$DEV_RELOAD" = "true" ]; then
    echo "[STARTUP] Development mode active: enabling uvicorn hot-reload on /app/app..."
    RELOAD_ARGS="--reload --reload-dir /app/app"
fi

echo "[STARTUP] Starting FastAPI application on port ${PORT:-8000}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" $RELOAD_ARGS --no-access-log

