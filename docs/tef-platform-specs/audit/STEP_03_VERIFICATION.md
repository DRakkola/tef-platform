# Step 03 · Baseline and harness verification

26 December 2026 · macOS · Python 3.14.10 · Node 24.23.0 · [Decision boundary](../15_OPEN_DECISIONS_AND_CONFIG.md#101-step-03--attempt-finalization)

The checkout was clean at `0d9588f`. The files described as local in the [original audit](VERIFICATION_LOG.md) were already tracked. No dependency, public schema, endpoint, migration, production configuration or historical data changed.

## Results

**PASS** · Final backend run with PostgreSQL concurrency enabled recorded **1,241 passed, 4 skipped, 14 warnings**. Two live Supabase boundary checks require explicit opt-in. One SQLite foreign-key case passed separately on migrated PostgreSQL. The existing recommendation test skipped because its fixture generated no recommendation. No skips were added. The frontend recorded **609 passed**.

Commands below use Bash in `apps/api` unless indicated. Counts overlap.

- The focused baseline used a fresh, disposable redis:7-alpine on loopback via REDIS_URL. It reproduced **15 failures and 88 passes**. Seven submissions hit the shadowed UUID import, six persistence cases failed JSON binding, and two question fixtures lacked a TEF section. After repair **108 passed** including four new conflict checks and one import regression. Python 3.14 passed all 21 portable scoring cases. The scorer is unchanged.
- A separate pre-fix run with the first rollback tests and simulated missing fcntl had 12 failures and 26 passes. The failure paths included an expiry state read swallowing the learning exception. The final tests force a fault after a real completion insert. Separate sessions verify rollback, retry and two concurrent resubmissions for submit, detail, state and results. The late-answer API retains its 400 response. A rejected request rolls back under get_db, leaving the stored deadline in force for the next request.
- Two more Content Studio fixtures returned 422 before their assertions. Both passed after supplying the reading categories (11/11). The validation endpoint needed a category too. The metadata gate now expects both 0074 tables by name, the Alembic import and exactly 146 tables. The final combined validation, release, readiness and transaction subset passed 37/37.
- A new guest-claim assertion caught ordinary assessment attribution on the diagnostic-only view. The view now carries the diagnostic flag. Guest completion is deferred until claim. The repeated claim and racing PostgreSQL claims each leave one diagnostic completion.
- Ruff went from seven findings and four files needing formatting to clean. Native mypy went from one error to clean. The initial platform check exposed five Windows lock errors. Windows-targeted mypy also passed for the full app. Bandit reported zero findings with one existing suppression. pip-audit found no known vulnerabilities. Native Windows execution was unavailable. A local file probe confirmed an exclusive lock blocks the nonblocking check until the owner closes the file.
- A FastAPI TestClient lifespan with only bucket initialization mocked returned HTTP 200 and live status. No provider calls were needed.
- In `apps/web`, Node 20 failed to initialize jsdom. With CI's Node 24, CE1 selection reproduced four passes, one failure and one unhandled scrollIntoView error. The test-only layout stub restored 5/5 and 609/609 across 73 files. Lint exited successfully with 217 warning lines. TypeScript and build passed with the existing chunk size warning. Only test setup changed on the frontend. Browser visual QA was outside this harness repair.

```bash
uv run pytest tests/test_{bank_import_scoring,private_release,assessments,assessment_targeted_drills,question_tef_sections,canonical_tagging,glps_evidence_contracts,evidence_persistence_integration}.py -q --tb=short
uv run pytest tests/test_attempt_finalization.py tests/test_private_release.py tests/test_canonical_tagging.py tests/test_evidence_persistence_integration.py -q --tb=short
uv run pytest tests/test_content_studio.py -q --tb=short --show-capture=no
uv run pytest tests/test_production_readiness.py tests/test_question_validation_engine.py tests/test_private_release.py tests/test_attempt_finalization.py -q --tb=short --show-capture=no
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run mypy --platform win32 app/cli/private_release.py
uv run mypy --platform win32 app
uv run bandit -r app
uv run pip-audit
uv run python - <<'PY'
from fastapi.testclient import TestClient
from unittest.mock import patch
from app.main import app
with patch('app.main.storage_service.ensure_bucket_exists'), TestClient(app) as client:
    r=client.get('/health/live')
    assert r.status_code == 200 and r.json()['status']=='live'
    print('startup and liveness passed')
PY

# apps/web
cd ../web
export PATH=$HOME/.nvm/versions/node/v24.23.0/bin:$PATH
pnpm test tests/QuestionCreateRedesign.test.tsx
pnpm test
pnpm lint
pnpm exec tsc -b
pnpm build
```

## Disposable PostgreSQL and full suite

Use a fresh Docker container only. The opt-in concurrency suite drops and rebuilds its schema, so it gets a separate database. The migrated suite commits test users and attempts. The temporary pytest fixture substitutes the session factory only for those tests. Do not point it at existing data.

A PostgreSQL late-answer probe also preloaded the attempt before the next state request. That exposed an async lazy load after the locked re-read. With the cached lookup added to the regression test, state and results failed with MissingGreenlet. Both now re-run their eager queries. All four transaction cases passed again on both databases. The probe verified that rejecting a late answer left no answer, score or completion, retained the original deadline and allowed the next state read to commit exactly one score and completion.

The initial broad run inherited the disposable database URLs, which interfered with four production configuration tests. Restrict those settings to migration checks. A second run had collected the old metadata and question-validation tests before their fixture edits. Both passed on rerun. The final invocation below uses the opt-in concurrency URL alone. The log flag suppresses the aiosqlite driver logger only.

```bash
# apps/api, in a new Bash process
set -eu
d=$(mktemp -d)
export POSTGRES_PASSWORD=$(openssl rand -hex 22)
id=$(docker run -d --rm --tmpfs /var/lib/postgresql/data -p 127.0.0.1::5432 -e POSTGRES_PASSWORD postgres:17-alpine)
trap 'docker stop "$id" >/dev/null' EXIT
until docker exec "$id" pg_isready -h 127.0.0.1 -U postgres; do sleep 1; done
docker exec "$id" createdb -U postgres concurrency
export ENVIRONMENT=testing
export DATABASE_URL="postgresql+asyncpg://postgres:${POSTGRES_PASSWORD}@$(docker port "$id" 5432)/postgres"
export DIRECT_DATABASE_URL="$DATABASE_URL" TEST_POSTGRES_URL="${DATABASE_URL%/*}/concurrency"
unset POSTGRES_PASSWORD
uv run alembic heads
uv run alembic upgrade head
uv run alembic downgrade 0073_question_tef_section
uv run alembic upgrade head
uv run alembic current
cat > "$d/migrated.py" <<'PY'
import os
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.engine import make_url

@pytest_asyncio.fixture(autouse=True)
async def migrated(monkeypatch):
    import conftest
    url=os.environ["DATABASE_URL"]
    assert make_url(url).host=="127.0.0.1" and make_url(url).database=="postgres"
    assert os.environ["ENVIRONMENT"]=="testing" and url==os.environ["DIRECT_DATABASE_URL"]
    engine=create_async_engine(url)
    monkeypatch.setattr(conftest, "TestingSessionLocal", async_sessionmaker(engine,expire_on_commit=False,autoflush=False))
    try:
        yield
    finally:
        await engine.dispose()
PY
PYTHONPATH="$d:$PWD:$PWD/tests" uv run pytest -p migrated tests/test_attempt_finalization.py tests/test_evidence_persistence_integration.py tests/test_guest_sessions_schema.py::test_attempt_rejects_unknown_guest_session -q --tb=short --show-capture=no
unset DATABASE_URL DIRECT_DATABASE_URL
uv run pytest -q -rs --tb=short --show-capture=no --log-disable=aiosqlite
```

The [Step 01 probe](POSTGRES_PROBES.md) was also rerun before unsetting the database URLs. Only its disposable port and username guards were adapted. With the extracted script in /tmp/tef03, `PYTHONPATH=$PWD:$PWD/tests uv run python /tmp/tef03/probe.py` committed correct, wrong and blank submissions plus two concurrent retries each. Each case added one score, seven skill snapshots and one completion. None created unverified 0074 rows.

Single head 0074, upgrade, empty downgrade to 0073 and re-upgrade passed. All 16 migrated tests passed. Downgrade drops both evidence tables. Keep populated history and use forward fixes.

## Reconciliation boundary

Legacy grading still writes the established skill history and eligible completion. The 0074 writer accepts versioned ObjectiveResponse fixtures with explicit source, exposure, item and revision. Current delivery lacks verified exposure. Do not infer it, a B2 level, a drill source or an item identity from an answer. The writer has no live producer yet. No outbox, replay or policy selection was added.

The following read-only check returned zero rows on the disposable fixtures. It flags possible gaps for review, including incorrectly classified diagnostic completions. It cannot establish historical eligibility by itself. No production inventory or automatic correction was run.

```sql
SELECT a.id, a.status, s.scored_at
FROM attempts a
JOIN assessments x ON x.id = a.assessment_id
JOIN attempt_scores s ON s.attempt_id = a.id
WHERE a.user_id IS NOT NULL
  AND (a.status = 'SUBMITTED' OR (a.status = 'EXPIRED' AND NOT x.is_diagnostic))
  AND NOT EXISTS (
    SELECT 1 FROM learning_completions c
    WHERE c.user_id = a.user_id AND c.source_id = a.id
      AND c.source_type = CASE WHEN x.is_diagnostic THEN 'diagnostic' ELSE 'assessment' END
  )
ORDER BY s.scored_at, a.id
LIMIT 100;
```
