# TEF preparation platform

FastAPI modular monolith and React SPA. PostgreSQL stores authoritative business
data, Redis provides ephemeral transport/cache state, and private S3-compatible
storage holds files and audio. Read [AGENTS.md](AGENTS.md) before making changes.

## Local development

The API uses Python 3.14 and uv. From `apps/api`, run `uv sync --all-groups`,
then `uv run uvicorn app.main:app --reload --port 8000`. Create the gitignored
`apps/api/.env` from the appropriate example before starting the API or Compose.

The frontend has its own lockfile. From `apps/web`, run `pnpm install` and
`pnpm dev`. Vite proxies `/api` to `http://127.0.0.1:8000`, configurable through
`VITE_API_PROXY_TARGET`.

For the complete local stack, run from the repository root:

```sh
docker compose --profile local-infra up -d
```

The `local-infra` profile starts PostgreSQL, MinIO, and bucket initialization.
The plain `make up` / `docker compose up -d` paths require external database and
storage services. The frontend is on port 5173 and API on 8000. Health probes are
`/health/live` and `/health/ready`.

## Essential references

| Work | Primary reference |
| --- | --- |
| Engineering, security, commands, and tracking | [AGENTS.md](AGENTS.md) |
| Visual identity and required design guides | [design.md](design.md) and [UI rules](.agents/rules/ui.md) |
| Account entry, public diagnostic, and admin setup | [Reading diagnostic](docs/DIAGNOSTIC_READING_FLOW.md) |
| Student practice, progress, writing, speaking, and bookings | [Learning workflows](docs/LEARNING_ENGINE.md) |
| Assessment composition, attempts, navigation, and results | [Assessment management](docs/ASSESSMENT_MANAGEMENT.md) |
| Subscriptions, entitlements, credits, referrals, and payments | [Billing](docs/BILLING_SYSTEM_GUIDE.md) |
| Anonymous peer audio and signaling | [Practice pool](docs/PRACTICE_POOL.md) |
| Taxonomy, skill identity, and evidence | [Skill system](TEF_SKILL_SYSTEM_REFERENCE.md) |
| Active diagnostic leaves and weighting | [Diagnostic taxonomy](docs/data-standard/DIAGNOSTIC_TAXONOMY_V2.md) |
| Question import, authoring, versions, validation, and scoring | [Question bank](docs/architecture/QUESTION_BANK_FOUNDATION.md) |
| AI question authoring jobs and wizard | [Generation pipeline](docs/architecture/TEF_AI_QUESTION_GENERATION_PIPELINE.md) |
| Portable data preparation and validation | [Data contracts](docs/data-standard/README.md) |
| Exercise-generation prompt | [Gemini exercise prompt](docs/prompts/gemini_tef_question_generator.md) |
| Listening source transcripts and image prompts | [Listening source batch](docs/question-bank/listening/listening-practice-2026-12-04/README.md) |
| Deployment and environments | [Deployment](docs/DEPLOYMENT.md), [Render](docs/RENDER_DEPLOYMENT.md), [Vercel](docs/VERCEL_DEPLOYMENT.md) |
| Monitoring, backup, restore, incident handling, and rollback | [Operations](docs/OPERATIONS.md) |
| Data handling and retention verification | [Privacy](docs/PRIVACY_DATA_MAP.md) |
| Release acceptance and open verification work | [Release checklist](RELEASE_CHECKLIST.md), [Debt register](docs/TECHNICAL_DEBT.md) |
| Cloudflare image worker | [Worker README](infra/cloudflare/image-generation/README.md) |

## Quality checks

Run `make check` for the configured lint, typecheck, test, and audit gates.
Backend pytest uses in-memory SQLite and mocked storage. Frontend commands run
inside `apps/web`. CI additionally builds the frontend and container images and
runs secret scanning. Use the commands and environment details in AGENTS.md.

Keep one primary guide per domain, executable schemas/tests beside the relevant
code, and source-content records with their assets. Record completed work in the
project tracker. Git history retains superseded implementation reports.
