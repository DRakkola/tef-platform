# Step 01 · Verification log

26 December 2026 · [Implementation map](IMPLEMENTATION_MAP.md) · [Roadmap gates](../14_IMPLEMENTATION_ROADMAP_AND_QA.md#5-ci-and-quality-gates)

**Audit complete. Baseline failing.** These results belong to this run only. The supplied [test inventory](TEST_INVENTORY.md) describes a different supplementary run. Its 1,231 executed cases and the historical matrix's OpenAPI claims were not reverified here. Counts below overlap.

## Tested state

- `git status --short --branch`, `git rev-parse HEAD` and `git diff --stat -- apps` showed `main...origin/main` at `d16e7f0ce8b4daf1631dcb373429f1e374a55661` with five tracked API edits and seven untracked API files before this audit.
- In `apps/api/`, previous edits covered `alembic/env.py`, `app/modules/learning/service.py`, `tests/conftest.py`, `tests/test_bank_import_scoring.py` and `tests/test_question_tef_sections.py`. Untracked files included migration 0074, `assessments/published_metadata.py`, `learning/evidence_{contracts,models,projection}.py` under `app/modules/`, and the two evidence suites below. The spec and prompt folders, root progress/summary files and .omx state/log changes also predated the audit. No clean-HEAD comparison was performed.
- Windows PowerShell environment, uv 0.8.11, Python 3.14.0rc2, pytest 9.1.1, pnpm 10.4.0, Node 22.22.2 (CI uses 24), Docker Engine 27.5.1. Existing environments were available. `scripts/check.ps1` is absent. Individual gates were run directly. No clean dependency install, Linux CI, image builds, Gitleaks, live provider calls, production migration or app browser QA. This step changes documentation only. No new behavior or tests.

## Backend

Run in `apps/api`. The default fixtures use in-memory SQLite and mock storage. Test failures below occurred before the documentation changes.

| Command | Exit | Observation |
|---|---:|---|
| `uv run pytest tests/test_bank_import_scoring.py -q` | 0 | 21 passed, including malformed portable contracts. |
| `uv run pytest tests/test_assessments.py tests/test_assessment_targeted_drills.py tests/test_question_tef_sections.py tests/test_glps_evidence_contracts.py tests/test_evidence_persistence_integration.py -q` | 1 | 42 passed, 13 failed, 7 warnings. |
| `uv run pytest` (twice) | 2 | Both runs collected 1,231 items plus one collection error. No tests executed. `tests/test_private_release.py:13` imports `app/cli/private_release.py:4`, which requires Unix-only `fcntl`. |
| `uv run pytest tests/test_glps_evidence_contracts.py tests/test_evidence_persistence_integration.py -q --tb=short` | 1 | 31 passed, 6 failed, 6 warnings. |
| `uv run ruff check .` | 1 | 7 errors. F823 at `learning/service.py:140`, five I001 import blocks and one RUF022 export order. |
| `uv run ruff format --check .` | 1 | 515 formatted, four require formatting. Learning service, evidence models, evidence projection and persistence integration tests. |
| `uv run mypy app` | 1 | 6 errors across 315 files. Five Windows `fcntl` attributes in private_release and one missing `EvidenceContribution.stimulus_id` at `learning/service.py:533`. |
| `uv run bandit -r app` | 0 | No reported issues, one existing suppression. |
| `uv run pip-audit` | 0 | No known vulnerabilities reported for the audited environment. |

**Supplementary coverage** — 104 passed, 13 failed, 8 warnings, exit 1. A temporary loopback Redis removed connection delays. This did not replace the full gate. These commands used a new, empty instance and process-local environment variables.

```powershell
$id = docker run -d --rm -p 127.0.0.1:52643:6379 redis:7-alpine
$env:REDIS_URL = "redis://127.0.0.1:52643/0"
$env:CELERY_BROKER_URL = "redis://127.0.0.1:52643/1"
$env:CELERY_RESULT_BACKEND = "redis://127.0.0.1:52643/2"
$env:PYTHONUNBUFFERED = "1"
uv run pytest tests/test_assessments.py tests/test_assessment_targeted_drills.py tests/test_question_tef_sections.py tests/test_glps_evidence_contracts.py tests/test_evidence_persistence_integration.py tests/test_student_practice_simulations.py tests/test_learning_access.py tests/test_readiness_engine.py tests/test_speaking_evidence.py tests/test_writing.py tests/test_question_v2_scoring.py -q --tb=short
docker stop $id
```

Both multi-module runs had the same failures. Four assessment cases (submit, retry, concurrency and post-submit edits) and three targeted-drill results cases fail during submission with `UnboundLocalError` for `uuid`. Six persistence cases fail in the test helper while binding a dict as SQL parameter 16 (`policy_snapshot`). Assertions about persistence, negative evidence, omissions, rebuilds, voiding and supersession therefore remain unproven by those tests. The PostgreSQL control below distinguishes a binding defect from SQLite-specific behavior.

## PostgreSQL

Only a disposable local Docker database with synthetic fixtures was used for migration and service checks. The first upgrade attempt on the reproducer's default port 59679 failed authentication before DDL. The port was already in use. After checking that 52642 was free, a fresh `postgres:17-alpine` container ran PostgreSQL 17.11 on loopback with a temporary data directory. Both database settings were checked against the generated URL in testing mode. The [existing probe](POSTGRES_PROBES.md) was extracted to a temporary file and only its port guard changed to 52642. No repository script was changed.

Commands from `apps/api` in a separate PowerShell process. Use an unused port and a new container only. The runner checked startup, connection settings and migration exits before continuing and stopped the container in a finally block. `$d` points to the temporary directory containing the probe.

```powershell
if (Get-NetTCPConnection -LocalPort 52642 -ErrorAction SilentlyContinue) {throw 'port busy'}
$env:ENVIRONMENT = "testing"
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString("N")
$env:DATABASE_URL = "postgresql+asyncpg://audit:$($env:POSTGRES_PASSWORD)@127.0.0.1:52642/postgres"
$env:DIRECT_DATABASE_URL = $env:DATABASE_URL
$env:PYTHONPATH = "$PWD;$PWD\tests"
$id = docker run -d --rm --tmpfs /var/lib/postgresql/data -p 127.0.0.1:52642:5432 -e POSTGRES_USER=audit -e POSTGRES_PASSWORD -e POSTGRES_DB=postgres postgres:17-alpine
if ($LASTEXITCODE -ne 0 -or $id -notmatch '^[0-9a-f]{64}$') { throw 'Cluster unavailable' }
try {
    for ($i=0; $i -lt 25; $i++) {
        Start-Sleep -Seconds 1
        docker exec $id pg_isready -h 127.0.0.1 -U audit -d postgres
        if ($LASTEXITCODE -eq 0) { break }
    }
    if ($LASTEXITCODE -ne 0) { throw 'Not ready' }
    uv run python -c "from app.core.config import settings; import os; assert settings.DIRECT_DATABASE_URL==settings.DATABASE_URL==os.environ['DATABASE_URL']"
    if ($LASTEXITCODE -ne 0) { throw 'Unexpected settings' }
    uv run alembic heads
    uv run alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Upgrade failed' }
    uv run alembic downgrade 0073_question_tef_section
    if ($LASTEXITCODE -ne 0) { throw 'Downgrade failed' }
    uv run alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Re-upgrade failed' }
    uv run alembic current
    uv run python "$d/probe.py"
    uv run python "$d/probe.py" expiry
    uv run python "$d/probe.py" faults
    uv run python "$d/probe.py" control
} finally { docker stop $id }
```

- **DDL passed.** Single head `0074_evidence_events_and_contributions`, fresh upgrade, downgrade to 0073, re-upgrade and current all exited 0. Rollback was before seeding. Dropping both evidence tables destroys their data. Populated rollback, older downgrades, restricted runtime grants and production reconciliation were not tested.
- **Service probes completed with caught failures.** Each script exited 0. Direct service submit and two concurrent retries per fixture hit the local `uuid` error at line 225 (correct) or 140 (wrong and blank). Each remained STARTED with zero scores, skill assessments, events, contributions and completions. Expiring a started fixture and committing the state read left EXPIRED with counts `[1,0,0,0,0]`. Retrying preserved that inconsistency.
- **Fault controls.** Replacing the learning hook with an unsigned spaced-refresh case, invalid child or post-insert exception rolled each ordinary submit back. Separate SQL conflict tests kept one child for identical mappings, but allowed two distinct children for the same event (total weight 1.8). Unique keys alone do not validate identical retry payloads.
- **Typed control.** Direct ORM fixtures rebuilt identically twice. Incorrect answers added failure weight. Voiding only the parent did not change the projection. Deactivating both children yielded NOT_ASSESSED. A zero-quality fixture produced PROVISIONAL at zero effective evidence. The test helper independently failed with asyncpg DataError on the dict at parameter 16. These controls bypass the application's failing writer.

## Frontend

Run in `apps/web`.

| Command | Exit | Observation |
|---|---:|---|
| `pnpm test tests/AssessmentTaking.test.tsx tests/StudentProgressAndRecommendations.test.tsx` | 0 | 14 passed in 2 files. |
| `pnpm lint` | 0 | 217 warning lines from oxlint. |
| `pnpm exec tsc -b` | 0 | No type errors. |
| `pnpm test` | 1 | 608 passed, 1 failed in 73 files, 1 unhandled error. |
| `pnpm test tests/QuestionCreateRedesign.test.tsx` | 1 | 4 passed, 1 failed and 1 unhandled error. The create-and-navigate case could not find the CE1 option. jsdom reported `candidate?.scrollIntoView is not a function` in both runs. Browser behavior remains unverified. |
| `pnpm build` | 0 | Production build succeeded with a minified chunk size warning (>500 kB). |
