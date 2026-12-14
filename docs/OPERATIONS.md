# Operations, recovery, and verification

Use the committed deployment configuration, current application source, and
measured environment state when operating the platform. Record the environment,
release, operator, commands, results, and follow-up work in the project tracker.
Deployment setup is in [the deployment guide](DEPLOYMENT.md), data handling in
[the privacy guide](PRIVACY_DATA_MAP.md), and release acceptance in
[the release checklist](../RELEASE_CHECKLIST.md).

## Service boundaries and startup

FastAPI owns the API and authenticated signaling. PostgreSQL owns users, content,
attempts, bookings, financial records, jobs and learning evidence. Redis carries
queues, presence, rate limits and ephemeral caches. Private S3-compatible storage
holds media and binary submissions. WebRTC transports live audio.

Run API and Celery workers against compatible configuration and task definitions.
Run one Beat scheduler. Compose assigns Redis database 0 to cache/auth, 1 to the
broker and 2 to results. Check registration and queue routing when jobs stall.
Listening generation/transcription uses `listening_audio` alongside the default
queue. Restart the worker after task-code changes. API development reload does
not reload a separate worker.

Inspect `/health/live` and `/health/ready`, configured connection pools, storage
access and worker state. Read quotas, flags and provider limits from the current
configuration and admin controls. Keep credentials and student content out of logs.

## Migration and release records

Run Alembic commands from `apps/api` with the intended DDL connection. Check
`uv run alembic current`, `heads`, and `history`, then apply the selected release's
upgrade. Supabase DDL uses `DIRECT_DATABASE_URL` through its session pooler.
Runtime uses `DATABASE_URL` through its transaction pooler.

Preserve the release's migration head, image/commit identity, backup reference,
flags and provider configuration. Review downgrade code and customer-data impact
before using it. Keep application and schema versions compatible during recovery.

## Backup and retention

Back up PostgreSQL and private objects with a shared recovery manifest. Record the
timestamp, database revision, object inventory and checksums. Keep encryption keys
recoverable separately from the failed environment and verify restore permissions.
Confirm the actual scheduler, retention settings, off-site replication and last
successful rehearsal for the deployed provider.

A custom-format `pg_dump` supports snapshot restoration using `pg_restore`.
Point-in-time recovery requires a compatible physical base backup and WAL chain.
Database rows and object bytes must be reconciled together before traffic resumes.
Redis recovery rebuilds ephemeral state from the appropriate durable records.
Check retention targets and implementation gaps in the privacy guide.

## Restore rehearsal

1. Choose an isolated restore database and private storage destination. Verify the
   backup identity, integrity, required credentials and recovery keys.
2. Restore the database and corresponding object backup. Initialize private buckets
   and policies before starting dependent services.
3. Compare row counts, stable record checksums, object keys, sizes and hashes with
   the manifest. Inspect the restored Alembic revision and application compatibility.
4. Run `uv run validate-content` from `apps/api` against the isolated environment.
5. Exercise login, assessment save/resume/submit, correction retrieval, teacher
   booking integrity, financial ledger consistency, and private audio access.
6. Record actual recovery time and data-loss window, failures and corrective work.
   Repeat after relevant schema, storage, backup or encryption changes.

## Rollback and incidents

Contain the smallest affected feature using its configured control. For an
application regression, select a previously verified compatible release, pause
writers when required, and redeploy the matching API, worker and frontend.
For schema changes, review downgrade effects and take a recoverable backup before
changing revisions. For disaster recovery, enable maintenance at the edge and
pause writers/workers before following the restore procedure.

Inspect API error/latency trends, database connection usage and locks, Redis
connectivity, private storage, worker queue age, webhook failures, reconciliation,
auth abuse and TLS expiry. Set thresholds from measured baselines and assign
owners. Storage probes themselves can amplify load. Check readiness fan-out and
connection budgets across all processes when diagnosing saturation.

For a database outage, inspect credentials, pool exhaustion, locks and provider
status. For Redis failure, verify reconnect/broker behavior while preserving
PostgreSQL business state. For storage loss, restore missing objects from the
verified backup. For worker backlog, inspect task registration, queue routing,
retries and provider status. Payment-event recovery requires signature checks and
replay-safe reconciliation against authoritative provider state.

Record incident impact, release, owner, timeline, mitigation and recovery checks.
Preserve restricted evidence and escalate according to impact. After recovery,
check health, worker processing, authorization, persisted attempts, billing,
private assets and the affected user flow before reopening traffic. Record root
cause and follow-up work. Privacy incidents follow the privacy guide.

## Capacity, AI providers, and quality

Measure representative student, teacher, admin and worker workloads in an isolated
environment. Record commit, dataset, concurrency, error rate, latency percentiles,
connections, queue age/depth and provider cost. Re-measure after topology or
provider changes before declaring capacity or quality limits.

For AI outage or budget overrun, use feature controls and inspect durable job
state and retries. Verify recovery without duplicate corrections, usage entries or
charges. Keep provider/model/prompt/rubric/calculation provenance on existing
results. Re-evaluation creates a linked new record with audit history.

Review model/prompt changes on a versioned human-reviewed sample for Canadian
French usage, contextual feedback, grading-band compression, mobile transcription
errors, and embedded student instructions. Separate student content from evaluator
instructions and validate structured output. Measure cost, latency and retries.
Review task adherence, coherence, vocabulary, grammar, register, interaction,
fluency and pronunciation with explicit recording-quality limits. Confirm actual
teacher-review/appeal paths before promising them. Label reported levels estimated.

## Telemetry and experiments

Validate event names, versioned properties, ownership and payload size. Store
accepted events in PostgreSQL and use Celery for expensive aggregation. Allowlist
dimensions and exclude secrets and unnecessary PII. Measure activation from
completed work and retention within explicit cohort windows. Financial and AI cost
metrics use authoritative records and current provider prices. Show sample size
and insufficient data when estimates lack support.

Experiment assignment uses a stable user/experiment hash and ordered variant
weights. Read the service for safety-key restrictions and server-side assignment.
Preserve authorization, payment integrity, scoring and retention guarantees.
Record exposure and outcomes with their analysis limitations.

## Maintenance tools

`uv run validate-content` from `apps/api` generates `docs/BETA_CONTENT_AUDIT.md`.
The generated snapshot is ignored by Git. Retain its actual result with release
evidence when needed. Inspect current backup/retention jobs, provider spend,
support queues and unresolved incidents periodically.

The legacy reset utility is `apps/api/scripts/reset_question_taxonomy.py`. It
removes content and derived evidence. Intended use requires an isolated
non-production target, verified backup, explicit reset authorization, inspection
of the current schema, and the script's environment/confirmation gates. Verify
preservation of users, billing, bookings, media and production work against the
intended scope. Schema evolution still uses Alembic.
