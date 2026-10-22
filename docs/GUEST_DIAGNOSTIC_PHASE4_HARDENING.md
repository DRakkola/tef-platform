# Guest Diagnostic — Phase 4 Hardening Report

Phase 4 hardens the guest diagnostic backend built in Phases 1–3 (guest
session foundation, public guest diagnostic, guest→account claim). No frontend
changes, no retake-policy changes, and no new migrations were made.

## Scope delivered

1. **Single eligibility policy** for diagnostic attempts.
2. **Concurrency hardening** with a dialect-aware, transaction-scoped
   per-owner advisory lock.
3. **Retention cleanup** Celery task with configurable TTL and bounded batches.
4. **Concurrency tests** requiring real PostgreSQL (opt-in, skip cleanly.
   otherwise).
5. **SQLite-safe regression tests** for cleanup behaviour.
6. Expired-attempt, commit/rollback, learning-idempotency, and security reviews.

## 1. Diagnostic eligibility policy

`apps/api/app/modules/assessments/service.py`

- `_DIAGNOSTIC_QUOTA_STATUSES = (STARTED, SUBMITTED, EXPIRED)` — the statuses
  that consume a diagnostic attempt quota. `ABANDONED` is deliberately excluded
  because it is used for claim-history stubs, not finished attempts.
- `_diagnostic_has_authoritative_result(attempt)` — a diagnostic counts as
  *completed* only when `status == SUBMITTED` **and** a stored
  `AttemptScore` (`attempt.score is not None`) exists. This prevents an
  unscored submission from being treated as a usable diagnostic result.
- `create_attempt` applies the quota `status IN (...)` filter **only** when
  `assessment.is_diagnostic`, leaving non-diagnostic attempt semantics unchanged.
- `claim_guest_attempts` now uses `_diagnostic_has_authoritative_result` for
  both the account-completed and guest-completed checks (both rows already
  eager-load `score`), so a claim never decodes an incomplete submission as a
  finished diagnostic.

## 2. Concurrency hardening

`apps/api/app/modules/assessments/service.py`

- `_owner_lock_key(namespace, owner_id)` derives a stable signed 64-bit key
  (BLAKE2b over the owner UUID, namespace folded into the high bits).
- `_acquire_owner_lock(db, namespace=..., owner_id=...)` issues
  `pg_advisory_xact_lock(key)` on PostgreSQL and is a **no-op on any other
  dialect** (SQLite tests). It is transaction-scoped, so it releases on
  commit/rollback.
- Wired into `create_attempt` (namespace 1) so two workers cannot both decide
  "no active attempt" and both insert, and into `claim_guest_attempts`
  (namespace 2) so a claim is serialized against concurrent starts/completions
  for the same account. `claim_guest_attempts` additionally keeps its
  `SELECT ... FOR UPDATE` row lock on the guest session.
- Existing `IntegrityError` recovery in `create_attempt` is retained as the
  last-resort backstop: on a partial-unique-index conflict it rolls back and
  returns the canonical winning attempt, re-raising only if no winner exists.

## 3. Retention cleanup

- `apps/api/app/core/config.py`: `GUEST_SESSION_TTL_HOURS = 24` (session
  validity) plus new `GUEST_SESSION_RETENTION_DAYS = 30` (cleanup horizon) and
  `GUEST_SESSION_CLEANUP_BATCH_SIZE = 500`.
- `apps/api/app/workers/tasks.py`:
  `cleanup_expired_guest_sessions_core(db)` selects expired session ids older
  than the retention horizon in bounded batches, row-locks them with
  `FOR UPDATE SKIP LOCKED` **on PostgreSQL only**, deletes them, and relies on
  `ON DELETE CASCADE` to remove only still-attached attempts (and their
  answers/scores/delivered items). Claimed attempts survive because claiming
  nulls `attempts.guest_session_id`. The operation is idempotent, timezone-aware,
  and logs only aggregate counts.
- `cleanup_expired_guest_sessions` Celery task registered and scheduled daily
  in `apps/api/app/core/celery_app.py` (`cleanup-expired-guest-sessions-daily`).

## 4. Tests

| File | Coverage | Result |
| --- | --- | --- |
| `tests/test_guest_concurrency_postgres.py` | Real-PG concurrency: concurrent guest/user starts, concurrent claims, distinct-session claims vs existing active, claim racing completion, learning replay idempotency, retention cascade | 7 tests, **skipped** unless `TEST_POSTGRES_URL` is set |
| `tests/test_guest_session_cleanup.py` | SQLite-safe retention: only long-expired removed, claimed attempt preserved, bounded batching | **3 passed** |
| `tests/test_guest_claim.py`, `test_guest_diagnostic.py`, `test_guest_sessions_schema.py` | Phase 2/3 suites (unchanged) | pass |

### PostgreSQL concurrency tests (opt-in)

```bash
set TEST_POSTGRES_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/tef_test
uv run python -m pytest tests/test_guest_concurrency_postgres.py
```

They create/drop the schema on the target database and must be pointed at a
throwaway database.

## Verification

- Targeted guest suites: **90 passed, 8 skipped**.
- Full backend suite (excluding 5 pre-existing `SubSkill` collection-error
  files): **773 passed, 8 skipped** (was 770 passed, 1 skipped at baseline).
- `ruff check` / `ruff format --check` clean on all touched files.
- `mypy app`: 92 errors / 34 files — **unchanged** from baseline (none in
  touched files).
- `bandit -r app`: 40 Low / 5 Medium / 0 High — **unchanged** from baseline.

## What remains PostgreSQL-only (not provable on SQLite)

- `SELECT ... FOR UPDATE` / `FOR UPDATE SKIP LOCKED` semantics.
- `pg_advisory_xact_lock` serialization.
- Transaction isolation between independent connections.
- `ON DELETE CASCADE` foreign-key enforcement.

These are the subject of `test_guest_concurrency_postgres.py`. The SQLite suite
covers ordering/eligibility invariants and the portable subset of retention
behaviour; it cannot and does not claim to verify the above.

## Explicitly out of scope

- Frontend / guest-results gating.
- Retake policy.
- Global auth dependencies.
- New migrations (none required — the existing schema already supports every
  guarantee above).
