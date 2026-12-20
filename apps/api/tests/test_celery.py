"""Tests proving Celery background task execution."""

from app.workers.tasks import health_check_task


def test_celery_health_check_task():
    """Verify that health_check_task can be executed synchronously for testing."""
    result = health_check_task.apply(args=["test-run-123"])
    assert result.successful()
    data = result.result
    assert data["status"] == "healthy"
    assert data["check_id"] == "test-run-123"


def test_worker_import_registers_all_orm_models(tmp_path):
    """Prevent early practice-pool queries from poisoning SQLAlchemy mapper config."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    script = """
import app.workers.tasks
from sqlalchemy import select
from sqlalchemy.orm import configure_mappers
from app.modules.practice_pool.models import PracticeRequest

configure_mappers()
assert select(PracticeRequest) is not None
"""
    subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).parents[1],
        env={
            **os.environ,
            "ENVIRONMENT": "testing",
            "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/worker.db",
        },
        check=True,
        timeout=30,
    )


def test_embedded_production_schedule(tmp_path):
    """Exercise the real startup shell without connecting to Redis or the deployed database."""
    import json
    import os
    import subprocess
    from pathlib import Path

    for name in ("python", "uvicorn"):
        command = tmp_path / name
        command.write_text("#!/bin/sh\nexit 0\n")
        command.chmod(0o700)
    worker = tmp_path / "celery"
    worker.write_text(
        """#!/bin/sh
set -eu
test "$TEF_EMBEDDED_BEAT" = 1
case " $* " in
    *" -B "*) exit 1 ;;
    *" --pool=threads "*) ;;
    *) exit 1 ;;
esac
while [ "$1" != "--schedule" ]; do shift; done
test -w "$(dirname "$2")"
touch "$2"
rm "$2"
rmdir "$(dirname "$2")"
echo "$CELERY_BEAT_TASKS"
"""
    )
    worker.chmod(0o700)
    env = {
        "PATH": str(tmp_path) + os.pathsep + os.defpath,
        "AUTO_MIGRATE": "false",
        "AUTO_SEED": "false",
        "REDIS_URL": "redis://localhost",
        "ENVIRONMENT": "production",
    }
    result = subprocess.run(
        ["sh", "start.sh"],
        cwd=Path(__file__).parents[1],
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    tasks = json.loads(next(line for line in result.stdout.splitlines() if line.startswith('["')))
    assert set(tasks) == {
        "tasks.process_learning_feedback",
        "tasks.project_student_learning",
        "tasks.purge_speaking_audio",
    }


def test_learning_worker_registers_models_and_closes_each_pool(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path

    script = """
from app.workers.tasks import _run_learning_job
from sqlalchemy import text
from sqlalchemy.orm import configure_mappers

pools = []
async def check(sessions):
    configure_mappers()
    engine = sessions.kw['bind']
    pools.append((engine, engine.pool))
    async with sessions() as db:
        assert await db.scalar(text('select 1')) == 1

for _ in range(2):
    _run_learning_job(check)
    engine, old_pool = pools[-1]
    assert engine.pool is not old_pool
assert pools[0][0] is not pools[1][0]
"""
    subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).parents[1],
        env={**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/worker.db"},
        check=True,
        timeout=30,
    )
