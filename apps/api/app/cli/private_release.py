"""Linux entry point for the private TEF release. Each container owns one process."""

import asyncio
import os
import socket
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, TextIO

from dotenv import dotenv_values

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection

RUNTIME = Path("/run/tef")


def check_schema(connection: Connection) -> None:
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.script import ScriptDirectory

    expected = set(ScriptDirectory.from_config(Config("alembic.ini")).get_heads())
    current = set(MigrationContext.configure(connection).get_current_heads())
    if current != expected:
        raise SystemExit(
            f"Database revision {sorted(current)} differs from image revision {sorted(expected)}. "
            "Verify the selected image and apply pending migrations before starting this release."
        )


async def verify_database_revision() -> None:
    from app.core.database import engine

    try:
        async with engine.connect() as connection:
            await connection.run_sync(check_schema)
    finally:
        await engine.dispose()


def _beat_lock(*, probe: bool) -> Callable[[TextIO], None]:
    if sys.platform == "win32":
        raise SystemExit("Beat requires Unix fcntl locking")
    try:
        import fcntl
    except ImportError as exc:
        raise SystemExit("Beat requires Unix fcntl locking") from exc

    flags = fcntl.LOCK_EX | (fcntl.LOCK_NB if probe else 0)
    return lambda lock: fcntl.flock(lock, flags)


def main(role: str) -> None:
    if role in {"beat", "check-beat"}:
        acquire = _beat_lock(probe=role == "check-beat")
    if role == "check-beat":
        with Path("/var/lib/tef-beat/scheduler.lock").open("r") as lock:
            try:
                acquire(lock)
            except BlockingIOError:
                return
        raise SystemExit("Beat does not hold the scheduler lock")
    if role not in {"api", "worker", "beat", "migrate", "check-worker"}:
        raise SystemExit("Unknown TEF process")
    credentials = RUNTIME / ("migration.env" if role == "migrate" else "runtime.env")
    if not credentials.is_file() or credentials.stat().st_mode & 0o077:
        raise SystemExit("Missing or insecure TEF credential file")
    values = dotenv_values(credentials, interpolate=False)
    if not all(values.get(key) for key in ("DATABASE_URL", "SECRET_KEY", "REDIS_URL")):
        raise SystemExit("Incomplete TEF runtime configuration")
    if role != "migrate" and values.get("DIRECT_DATABASE_URL"):
        raise SystemExit("Migration credentials present in runtime configuration")
    os.environ.update({k: v for k, v in values.items() if v is not None})
    os.environ.update(
        ENVIRONMENT="production",
        STORAGE_PROVIDER="supabase",
        AUTO_SEED="false",
        AUTO_MIGRATE="false",
        EMBEDDED_CELERY_ENABLED="false",
        TEF_EMBEDDED_BEAT="0",
    )
    from app.core.config import settings

    if role in {"api", "worker", "beat"}:
        asyncio.run(verify_database_revision())

    if role == "api":
        import uvicorn

        uvicorn.run("app.main:app", host=settings.HOST, port=8000, access_log=False)
        return
    if role == "migrate":
        from alembic.config import Config

        from alembic import command

        if not values.get("DIRECT_DATABASE_URL"):
            raise SystemExit("Missing direct migration connection")
        command.upgrade(Config("alembic.ini"), "head")
        return

    from app.core.celery_app import celery_app

    if role == "check-worker":
        name = f"celery@{socket.gethostname()}"
        replies = celery_app.control.inspect(destination=[name], timeout=5).ping()
        if not replies or replies.get(name, {}).get("ok") != "pong":
            raise SystemExit("Worker did not reply")
        return

    if role == "worker":
        raise SystemExit(
            celery_app.start(
                argv=[
                    "worker",
                    "--queues=celery,listening_audio",
                    "--concurrency=1",
                    "--loglevel=INFO",
                ]
            )
        )

    # Share the lock across releases. The kernel releases it if Beat exits.
    with Path("/var/lib/tef-beat/scheduler.lock").open("a") as lock:
        acquire(lock)
        raise SystemExit(
            celery_app.start(
                argv=[
                    "beat",
                    "--schedule=/var/lib/tef-beat/schedule",
                    "--pidfile=",
                    "--loglevel=INFO",
                ]
            )
        )


if __name__ == "__main__":
    main(sys.argv[1])
