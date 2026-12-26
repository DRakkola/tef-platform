# Step 07 · Server timing and unattended recovery

26 December 2026 · [Step 07 prompt](../../tef_agent_implementation_prompts/07_TIMING_AND_SESSION_STATE_MACHINE.md) · [Timing rules](../03_TIMING_AND_EXAM_SESSION_ENGINE.md) · [Product vision](../PRODUCT_VISION.md) · [Billing handoff](STEP_06_BILLING.md)

## Where to resume

The checkout started clean at `e0f5eb351b5757049f013883c8fa3f0158c87414`, also the fetched tip of origin/main. Despite the commit title, it contains the Step 06 implementation, migration 0079, most of Step 07 and the matching bank schemas. The notes about uncommitted files in the Step 06 handoff describe an earlier checkout. Use `git show --stat e0f5eb3`, `git diff -- apps/api` and `git status --short` to distinguish those changes from this follow-up. Transfer the untracked handoff with the working diff. No Step 08 work is included.

### Existing behavior in the commit

- `apps/api/app/modules/assessments/timing.py` defines UTC time, whole-second countdown projection and integer millisecond CO budgets. Attempt, writing and speaking services enforce stored deadlines. A write at expiry is late. No client-supplied time, pause or restart extends an attempt.
- `learning/exam_session.py` owns windows and the idempotent event timeline inside the run snapshot. An ordered `exam-v1` plan covers the 15 nonempty section combinations in CE, CO, EE A/B, EO A/B order. Active durations total 10,500 seconds for all four. A late wakeup advances from the original boundaries. The caller supplies an explicit recovery allowance. EO has no preparation interval in that profile.
- Public starts still use `flexible-practice-v1`. They preserve the existing mixed comprehension part, independent writing tasks and speaking session. The pinned practice preparation interval is separate from active speaking time. Existing practice can have overlapping drafts. No official form is enabled.
- `learning/journey_api.py` exposes `POST /api/v1/simulations/quote` and `/start`. The existing full-practice routes share the same orchestrator. Under `/api/v1/exam-sessions/{run_id}` use `GET /state`, `POST /sync`, `POST /parts/{kind}/submit`, `POST /close` and paginated `GET /timeline`. Domain services retain ownership of grading, drafts and turns. Submitting a part does not authorize another part.

### Changes in this follow-up

| Files relative to apps/api | What changed |
|---|---|
| `start.sh`, `app/core/celery_app.py`, `app/workers/tasks.py` | Include the existing recovery and reservation task in the default embedded production allowlist, schedule every 30 seconds and use the learning worker's per-loop database pool. |
| `app/modules/learning/journey_models.py`, `exam_session.py` in the same directory | Schedule the initial wakeup on insert even without a first state read. Wake at oral A expiry. Exclude preparation from active seconds, use its pinned duration, and remove stale deadlines on close. Roll back a failed recovery independently, continue the batch and report grouped errors to Celery. |
| `app/modules/assessments/playback_schedule.py` | Reject missing pinned groups, absent asset lengths and invalid or out-of-range audio segments before delivery. Fixed and generated forms share the check. |
| `tests/test_exam_session.py`, `tests/test_celery.py`, `tests/test_guest_concurrency_postgres.py` | Verify unattended progression, duplicate recovery, failure isolation, oral preparation, invalid audio pins, startup scheduling, registered task execution and a worker racing reconnect. The startup test uses Git's POSIX shell on Windows. |
| `tests/test_learning_journey.py` | Supply the taxonomy release required by the migrated PostgreSQL schema in the shared practice fixture. |

## Operations and verification path

Apply migration `0079_session_timing` before running this API and worker. It adds nullable timing snapshots to attempts, simulations and speaking exams, plus indexed `next_transition_at` on simulations. Legacy null snapshots remain unclassified. Downgrade removes timing history and scheduled boundaries. Use it only on disposable fixtures. Preserve the columns and drain active runs before any populated rollback.

Ensure a single Beat scheduler dispatches `tasks.release_simulation_reservations` and a worker consumes it. If `CELERY_BEAT_TASKS` is explicitly configured, include that name. The startup default does not override custom lists. The worker is a safety net. A request can reconcile immediately. The service locks learner then run and rechecks the due timestamp. Independent objective, writing and oral recovery uses the existing domain finalizers. A failed transition remains eligible for retry. Monitor repeated failures as the queries are bounded.

For a local smoke check, start an eligible practice bundle through the existing quote flow. Start a part, capture its deadline, disconnect and let the deadline pass. Check the stored next transition and timeline before reconnecting. Sync twice, verify unchanged timestamps and inspect the original activity. Close twice and check direct answer/draft/turn routes reject further changes. For short deterministic checks use the fake-clock tests below.

## Limits and decisions

The [decision register](../15_OPEN_DECISIONS_AND_CONFIG.md) still gates official catalog distributions, transition and recovery allowances, incident restoration and playback delivery policy. The internal CO clock authorizes one play per event and gates the response phase in tests. No public official streaming or replay endpoint was activated. Flexible tests do not claim official timing or equated scores. Existing writing expiry locks the draft without creating a paid evaluation. No screen, API payload or database migration was added by this follow-up. Browser rendering, live audio, a deployed Beat process and production data were not tested.

## Verification on Windows

Commands ran from `apps/api` with uv. Counts overlap. Baseline 40 passed. The original embedded shell test could not run with Windows paths, then correctly failed on the missing scheduled task with the POSIX fixture path. The new default passed. Final focused suite 111 passed, one warning. The packaged and documented v2.1 bank schemas have identical file hashes.

```powershell
uv run pytest tests/test_exam_session.py tests/test_student_practice_simulations.py tests/test_assessment_billing.py tests/test_learning_journey_migration.py -q --tb=short --show-capture=no --log-disable=aiosqlite
uv run pytest tests/test_exam_session.py tests/test_student_practice_simulations.py tests/test_assessment_billing.py tests/test_learning_journey_migration.py tests/test_learning_journey.py tests/test_celery.py tests/test_form_assembly.py tests/test_assessments.py tests/test_speaking_exam.py tests/test_writing.py tests/test_bank_importer.py -q --tb=short --show-capture=no --log-disable=aiosqlite
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run bandit -r app
uv run pip-audit
git diff --check
```

Ruff, formatting, mypy, Bandit, dependency audit and whitespace checks passed. Mypy reported two pre-existing notes about untyped functions in admin modules.

**Disposable PostgreSQL 17.** Use separate databases. The concurrency fixture drops and recreates its own schema. Never point `TEST_POSTGRES_URL` at a shared or migrated database. With `ENVIRONMENT=testing` and both application URLs pointing at a fresh loopback database, the migration round trip reached a single 0079 head. For the migrated run, a temporary local pytest plugin called `migrated7` replaced `tests/conftest.py`'s TestingSessionLocal with an asyncpg sessionmaker on an outer transaction per test, with savepoints, autoflush disabled and rollback at teardown. The first run found a missing taxonomy ID in the shared practice fixture. After correcting it, all 32 tests passed. The separate concurrency suite passed all 10 tests.

```powershell
uv run alembic heads
uv run alembic upgrade head
uv run alembic downgrade 0078_assessment_usage
uv run alembic upgrade head
uv run alembic current
uv run pytest -p migrated7 tests/test_exam_session.py tests/test_student_practice_simulations.py -q --tb=short --show-capture=no --log-disable=aiosqlite
uv run pytest tests/test_guest_concurrency_postgres.py -q -rs --tb=short --show-capture=no --log-disable=aiosqlite
```

**Full suite and portability.** The first `uv run pytest -q -rs --tb=short --show-capture=no --log-disable=aiosqlite` run with a disposable concurrency database had 1,307 passes, four skips and one failure. It began before the last recovery and concurrency tests were collected. On Windows, `tests/test_private_release.py::test_private_runtime_refuses_missing_or_privileged_configuration` fails at line 93. After `chmod(0o600)`, the credential file still fails the POSIX permission check at `app/cli/private_release.py:68` before reaching the expected migration-credential rejection. Reproduced with the same interpreter using `python -m pytest tests/test_private_release.py::test_private_runtime_refuses_missing_or_privileged_configuration -q --tb=short --show-capture=no` in a separate archive of the original `e0f5eb3` app, conftest, test and pyproject. No private-release code or checks were changed.

**Frontend regression.** From `apps/web`, `pnpm test tests/AssessmentTaking.test.tsx tests/StudentAssessmentReliability.test.tsx tests/SimulationAccess.test.tsx tests/SpeakingExam.test.tsx tests/WritingWorkspace.test.tsx tests/LearningJourney.test.tsx` passed 60 tests in six files. jsdom reported unsupported media pause and canvas APIs. No UI was modified. The existing writing and speaking clients still use local wall time for some countdown displays. Server enforcement was tested, browser clock skew and accessibility were not.

**Reproducing the migrated subset.** The temporary `migrated7.py` plugin for the isolated database is reproduced below. Use only a fresh local disposable PostgreSQL 17 instance on the indicated loopback port. Put the plugin directory, `apps/api` and `apps/api/tests` on PYTHONPATH for this run. Remove the temporary overrides before the concurrency suite.

```python
import os

import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool


@pytest_asyncio.fixture(autouse=True)
async def migrated_session(monkeypatch):
    import conftest

    url = os.environ["DATABASE_URL"]
    assert url.endswith("@127.0.0.1:52648/postgres")
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.connect() as conn:
        tx = await conn.begin()
        sessions = async_sessionmaker(
            conn, expire_on_commit=False, autoflush=False, join_transaction_mode="create_savepoint"
        )
        monkeypatch.setattr(conftest, "TestingSessionLocal", sessions)
        try:
            yield
        finally:
            await tx.rollback()
    await engine.dispose()
```
