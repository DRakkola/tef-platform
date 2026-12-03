# AGENTS.md — TEF Platform

TEF (French exam) preparation platform: FastAPI modular monolith + React SPA.
PostgreSQL is the system of record; Redis is ephemeral only; MinIO (S3 API) holds binaries/audio.
Never store large files in Postgres, never treat Redis as authoritative business data, never build microservices.

## Project tracking

Always update the [TEF Platform Project Development Tracker](https://docs.google.com/spreadsheets/d/1Xv-InzFCVBIYPyHcrQE_-BbGUFhlXX4y7vouSDRlMIU/edit) before wrapping up project work. Update the relevant existing row or add one for new work. Record what changed, the current status, verification results, and any remaining blockers.

## Repo layout

- `apps/api/` — Python 3.14 / FastAPI backend, managed with **uv** (not pip/poetry). Entry: `app/main.py` (root `main.py` is a re-export shim).
- `apps/api/app/modules/<domain>/` — actual domains: admin, analytics, assessments, auth, billing, bookings, exercises, learning, notifications, practice_pool, speaking, students, system, teachers, users, writing. Add new domains here.
- `apps/web/` — Vite + React 19 + TS + Tailwind v4 + shadcn/ui. Has its **own** `pnpm-lock.yaml`; CI installs inside `apps/web`, not from the root workspace. Run all frontend commands from `apps/web`.
- `infra/compose/docker-compose.yml` — the real compose file (root `docker-compose.yml` only `include`s it).
- `docs/` — extensive specs (deployment, UX, billing, taxonomy, ops). `TEF_SKILL_SYSTEM_REFERENCE.md` at root.

## Commands

Backend (from `apps/api`):
```bash
uv sync --all-groups          # install (CI uses --frozen)
uv run pytest                 # tests
uv run pytest tests/test_auth.py::test_name -v   # single test
uv run ruff check . && uv run ruff format --check .
uv run mypy app
uv run bandit -r app && uv run pip-audit
```

Frontend (from `apps/web`):
```bash
pnpm install                  # CI uses --frozen-lockfile
pnpm test                     # vitest run (watch: pnpm test:watch)
pnpm exec tsc -b              # typecheck (pnpm build runs it too)
pnpm lint                     # oxlint — NOT eslint
pnpm build
```

All quality gates (lint → typecheck → test → audit):
- Linux/macOS: `make check`
- Windows: `powershell -ExecutionPolicy Bypass -File scripts/check.ps1`

Infra: `make up` / `make down` (or `docker compose up -d` — root file includes the real one).

## Setup gotchas

- **Compose profile trap**: `postgres`, `minio`, `minio-init` are gated behind profile `local-infra`.
  `docker compose up -d` starts only redis/api/celery/web — the DB and MinIO are NOT started.
  Full local stack: `docker compose --profile local-infra up -d`.
- `apps/api/.env` must exist for compose (`env_file`) and for local runs (pydantic-settings reads `.env` relative to CWD). It is gitignored — copy from `.env.example` (or `.env.development.example` for local). Never commit it.
- Backend tests are **hermetic**: `tests/conftest.py` uses in-memory SQLite (`aiosqlite`) + mocked storage. pytest needs no Postgres/Redis/MinIO running.
- Frontend dev server (`pnpm dev`) proxies `/api` → `http://127.0.0.1:8000` (override via `VITE_API_PROXY_TARGET`). No CORS config needed in dev.
- Container startup (`apps/api/start.sh`): widens `alembic_version` column, runs `alembic upgrade head`, seeds via `python -m app.cli.seed` (skip with `AUTO_SEED=false`), then runs uvicorn (+ embedded Celery worker if `REDIS_URL` set).
- Alembic (`apps/api/alembic/env.py`) imports every module's models explicitly so autogenerate sees them. **When adding a new model module, add its import to `env.py`** or the migration will silently miss it.
- Supabase deploys: `DIRECT_DATABASE_URL` (session pooler :5432) for Alembic DDL; `DATABASE_URL` (transaction pooler :6543) for runtime/Celery.
- Backend CLI scripts (pyproject `[project.scripts]`): `seed-db`, `validate-content`, `sync-supabase-users`. Extra ad-hoc scripts live in `apps/api/scratch_*.py` and `apps/api/seed_*.py` (not packaged).
- Deploy targets: Render (`render.yaml`: API + Celery worker + Postgres 16 + Redis; `preDeployCommand: alembic upgrade head`) and Vercel (`vercel.json` rewrites `/api/*` to the Render API).

## CI (`.github/workflows/ci.yml`)

Runs on push/PR to main/master: backend gates (uv frozen sync, ruff+format, mypy, bandit, pip-audit, pytest), frontend gates (pnpm frozen install in `apps/web`, oxlint, tsc, vitest, build), Docker image builds, and Gitleaks secret scanning. Do not weaken tests or skip gates to make CI pass.

Pre-commit: ruff (with --fix) + ruff-format + whitespace/yaml/large-file hooks.

## Non-negotiable engineering rules

These override defaults and convenience:

- **Exam timing is server-side.** Browser timers are display-only. Timed attempts need `started_at`/`expires_at`/`status`; reject answers after expiry; page refresh must not reset the clock.
- **Auth/RBAC (student/teacher/admin)**: server-side authorization on every protected resource; ownership checks always. HttpOnly + Secure + SameSite cookies; CSRF for cookie-auth state changes. Never localStorage for long-lived secrets; never trust client timers/authorization.
- **Validate all external input** (Pydantic backend / Zod frontend): bodies, query params, WebSocket messages, uploads (size + MIME + server-generated object keys; never trust client paths).
- **Migrations**: Alembic only, never manual schema edits; reversible where practical.
- **API**: prefix `/api/v1/`; explicit Pydantic schemas (never expose ORM objects); paginate all collections — no unbounded responses.
- **Expensive work goes to Celery** (AI correction, transcription, audio, recommendations, email). HTTP endpoints must not block on it.
- **Storage**: private buckets by default, presigned URLs, code depends on the storage interface not MinIO specifics.
- **Realtime**: WebSocket for signaling, WebRTC for live audio — never pipe audio through HTTP. Authenticate sockets; authorize room joins.
- **Double-booking prevention** for teacher bookings must be transactional/DB-level, not frontend or Redis checks.
- **Secrets**: never hard-code, commit, log, or return them (Gitleaks runs in CI).
- Domain flows to preserve: writing `draft→submitted→queued→processing→corrected→returned` with correction provenance; speaking sessions default 25 min; call estimated levels "estimated" — never claim official TEF scores without validated/licensed methodology; practice pool is anonymous, audio-only.
- Assessment engine is **reusable** across reading/listening — do not fork per-test scoring/attempt logic.

## Frontend conventions

- Feature-based structure under `src/features/` — no monolithic `App.tsx`.
- Server state: TanStack Query. Forms: React Hook Form + Zod.
- **Migrate each page you touch** to the current `design.md` in the same change, covering the page and its visible states. See `.agents/rules/ui.md` for the rollout and verification rule.
- **UI work must follow `.agents/rules/ui.md`**: compose shadcn components from all applicable sub-primitives (never raw `<button>`/`<input>`/div-as-header stand-ins), **`design.md` is the visual source of truth** for all UI work. Read it before designing or changing a screen; do not apply the `apple-ui-designer` skill or substitute Apple/iOS styling.

## Reference docs

- `design.md` — binding visual design system (colors, typography, geometry, layout)
- `.agents/rules/ui.md` — binding UI/component rules
- `docs/DEPLOYMENT.md`, `docs/RENDER_DEPLOYMENT.md`, `docs/VERCEL_DEPLOYMENT.md` — deploy flows
- `docs/LEARNING_ENGINE.md`, `TEF_SKILL_SYSTEM_REFERENCE.md` — skill/assessment domain model
- `RELEASE_CHECKLIST.md` — release process
