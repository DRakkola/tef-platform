# Deployment and environments

Deploy the existing modular monolith using the committed configuration for the
selected environment. [Render](RENDER_DEPLOYMENT.md) and
[Vercel](VERCEL_DEPLOYMENT.md) contain target-specific setup. The Compose source is
`infra/compose/docker-compose.yml`, included by the repository-root file.

## Configuration and startup

Create the gitignored `apps/api/.env` from the appropriate example. Configure the
PostgreSQL, Redis, private object-storage, authentication, provider, and public
origin settings for the selected environment. Keep secrets in the environment's
secret store. The frontend receives only intended public Vite configuration.

`docker compose --profile local-infra up -d` starts the local database and storage
alongside the application. Plain Compose startup requires those external services.
For a host API, run uv commands from `apps/api`. For frontend work, run pnpm from
`apps/web`, using its lockfile and API proxy setting.

`apps/api/start.sh` upgrades Alembic, seeds unless `AUTO_SEED=false`, and starts the
API with the configured worker behavior. Check auto-seed and migration permissions
before deploying. Supabase DDL uses `DIRECT_DATABASE_URL` through the session
pooler and runtime uses `DATABASE_URL` through the transaction pooler.

## Release sequence

1. Select the release commit, environment, database revision, compatible rollback
   image, and backup. Run the release checklist and review known blockers.
2. Review the committed service/build/health configuration and secret injection.
   Validate the configured domains, CORS/CSRF origins, and auth redirect URLs.
3. Apply the release's Alembic migrations with the intended DDL connection. Read
   `uv run alembic history`, `heads`, and `current` from `apps/api` when checking
   the chain. Schema changes remain Alembic-controlled.
4. Deploy the API, worker, and frontend with compatible contracts. Ensure only one
   Beat scheduler runs and that worker task registrations match the release.
5. Check `/health/live`, `/health/ready`, protected routes, and the actual student
   and admin entry flows. Record which checks used fixtures and which used live data.
6. Enable release flags only after their provider, catalog, and migration
   prerequisites are verified. Record the release and verification in the tracker.

## Proxy, TLS, and network boundaries

Terminate HTTPS/WSS at the selected managed edge or reverse proxy and forward
WebSocket upgrades to FastAPI. Restrict trusted proxy headers and allowed hosts to
the actual deployment. Keep database, broker, and private storage management ports
on their intended network. Frontend `/api` routing must target the deployed API.

Verify certificate renewal, HTTP-to-HTTPS routing, secure cookie attributes,
security headers, request/upload limits, WebSocket timeouts, and private object
access against the committed proxy/application configuration. Inspect provider
settings when diagnosing a different runtime value.

## Recovery

Use the [operations guide](OPERATIONS.md) for maintenance controls, compatible
application rollback, migration review, backup restore, and post-recovery checks.
Keep database changes and the application version compatible throughout recovery.
