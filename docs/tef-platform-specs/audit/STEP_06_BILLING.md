# Step 06 · Billing and entitlement safety

26 December 2026 · [Product vision](../PRODUCT_VISION.md) · [Step 05](STEP_05_ASSEMBLY.md) · [Billing contract](../10_BILLING_AND_ENTITLEMENTS.md) · [Decisions awaiting approval](../15_OPEN_DECISIONS_AND_CONFIG.md#2-open-productfinance-decisions)

## Pick up here

The inspected checkout was clean on main at `6cddc0e`. It contained Step 05 at `e3e08e2` and the first quote confirmation changes, including 0077. This handoff covers the subsequent **uncommitted** edits. On another machine, verify that `0078_assessment_usage.py`, the new billing modules, CLI, tests and this file have travelled with the tracked diff. A pull of the starting commit alone cannot include these files.

Use an isolated development database. Apply Alembic head before starting the updated API and worker. The existing web client can read the additive fields. Old quotes may require a fresh confirmation. Use the same signing configuration across API workers. Test the learner journey with fixture accounts only.

1. Open a published practice assessment with one allowance left. Review the current cost and expiry. Confirm, reload, and check for one attempt and one reserved usage. A second assessment cannot spend the same unit.
2. Submit or allow the server deadline to pass. Verify one consumed row, including after a retried submission. Refreshing a page or losing connectivity alone never triggers a refund.
3. For a generated form, exhaust the eligible pool. Check for `ASSEMBLY_INFEASIBLE` with unchanged balances, attempts and delivery records. A quote cannot guarantee bank supply.
4. On the existing full practice flow, review each component, the speaking cap and any pack contribution. Close unused components. Check balances and the original ledger rows before making another reservation.

## Contract and ownership

| Operation | Behavior |
|---|---|
| `GET /api/v1/assessments/{id}/access` | Resolves the account's current allowance and published version. The ordinary lookup reads the ledger. The full practice quote runs component reservations in a rolled-back savepoint. |
| `POST /api/v1/assessments/{id}/attempts` | Accepts `{"quote_key":"<64 hex characters>"}`. Extra price fields fail validation. Bindings include owner, policy, terms, assessment and blueprint. A matching accepted digest replays the original attempt even after settlement. Stale confirmations return 409 `SIMULATION_QUOTE_CHANGED`. |
| `GET /api/v1/students/me/simulations/full/quote` and `POST /api/v1/students/me/simulations/full` | Confirm with the returned key and a request UUID. An identical retry returns the same run. A conflicting pair fails. The current practice bundle uses component allowances. Official-format publication stays gated. |
| Quote response | `quote_expires_at` is separate from the reservation deadline. Each line includes `reserved_units`, `unit` and `period_basis`. The response model omits internal entitlement identities. The shared French cost panel accepts old responses and shows the oral cap in seconds. |

The existing key lifetime is five minutes, bounded by an earlier reservation deadline. A legacy bodyless start remains available for free included and unlimited practice. A finite paid billing-period use, pack, wallet or converted referral requires confirmation. Every new start checks access server-side. The client cannot set the policy, amount or funding source.

## Transaction boundaries and retries

- **Practice tests.** The API transaction locks the learner row, reads the assessment under a shared lock and serializes the owner decision. The accepted digest and active attempt prevent duplicate starts. Validate quota and assemble first. The attempt, delivery rows and LearningUsage hold share one savepoint. A nested insert savepoint handles a concurrent active-attempt conflict without discarding unrelated work. Errors roll back the affected start. An included hold and its consumed state count exactly once in the same allowance period.
- **Close.** Submission locks the attempt then its usage. Settling alongside the score and learning hook relies on the outer request transaction. The existing simulation cleanup task processes up to 100 elapsed test holds with skip-locked rows. It leaves scores, clocks and attempt status to the assessment service. The compatibility policy still spends one delivered test on expiry or voluntary abandonment. The standalone service has no new public abandon endpoint.
- **Verified failure.** Internal `restore_failed_test` locks owner, attempt and usage in that order. A verified incident UUID releases an open standalone test, records the incident and excludes the failed delivery from the attempt limit. Matching retries are harmless. Conflicts and settled records fail closed. No client-controlled refund endpoint, automatic fault classification or authority to reverse settled charges was added.
- **Diagnostic.** A resumable attempt holds the place. Only a submitted result with an estimate consumes a diagnostic slot. The first account completion records `diagnostic_ce_co_baseline` with its attempt, version and format. The existing second opportunity uses `diagnostic_legacy_retake`. Guest history follows the existing owner and claim rules. Quota checks still include older completed attempts. No ordinary mock allowance is used.
- **Full practice.** Under the learner lock, rerun the quote and reserve components in one savepoint with run creation, scenario selection and task pins. The mixed part requires its own matching open run, owner, content version and reference. It consumes its existing hold at part start. Unused components follow the existing close path. Writing reservations keep their existing job references. No simultaneous dedicated full-exam debit is enabled.
- **Speaking.** Finite accounts hold up to 900 seconds from included time and then packs. Unlimited accounts reuse the session marker. Child connections carry zero quota units. Existing server-measured elapsed time is clamped per connection and across reconnects. Close returns the unused balance once. An in-flight connection defers final release until its callback. A permanently missing callback needs operational review. The code does not infer provider cost, billable downtime or a refund from a disconnect.

## Compatibility, migration and open decisions

0077 supplies nullable unique confirmation hashes. Only import ordering and formatting changed in that file. New revision 0078 adds nullable JSON `learning_usage.assessment_terms`. Old rows stay untouched. Read aggregate counts using the CLI below. It has no write mode. A matching frozen assessment version permits CE or CO classification. Mixed versions require item review and missing or conflicting identities remain unknown. Legacy AI counters are listed separately to avoid silently double-counting. The report is an inventory, not a migration instruction.

Keep the existing combined `mock_tests` pool, grants, referral eligibility and legacy history until the split and grandfathering policy are approved. No price, reset anchor, new diagnostic retake rule, exercise allowance, official full-exam policy or incident authority was set here. Dedicated `ce_mock`, `co_mock` and `full_exam` activation, short-test pricing, full-exam abandonment and AI economics remain open. The existing practice reservation window and eligibility checks remain in force. No new hard-deadline or recovery engine was introduced.

For rollback on populated databases retain both columns and compatible readers. Drain or reconcile active holds before switching writers. Dropping 0078 loses settlement and connection details. Dropping 0077 loses replay identity. A downgrade does not reverse any debit. Never run the destructive concurrency fixture or downgrade on a shared database.

## Verification

Start in `apps/api`. Commands use Bash. The focused baseline passed 88 tests with one warning. Ruff found two import ordering errors and seven files required formatting. Mypy passed. The first full run found three expired ORM relationship failures and a frozen migration comparison missing the new column. The fix refreshes only scalar fields and tests 0078 separately. The expanded suite passed 134 tests. The final full backend run passed **1,280 tests**, with 15 warnings and the four existing skips for two live provider checks, SQLite FK behavior and a conditional recommendation.

```bash
uv run pytest tests/test_{learning_access,student_practice_simulations,assessments,guest_diagnostic,billing}.py -q --tb=short --show-capture=no --log-disable=aiosqlite
uv run pytest tests/test_{assessment_billing,learning_access,student_practice_simulations,assessments,guest_diagnostic,billing,form_assembly,guest_claim,attempt_finalization,learning_journey_migration}.py -q --tb=short --show-capture=no --log-disable=aiosqlite
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run bandit -r app
uv run pip-audit
git diff --check
```

All final checks passed. Ruff checked formatting on 535 files. Mypy checked 323 files with two existing notes. Bandit and the dependency audit returned no findings.

The following paths were local to this run. The temporary environment selected a loopback PostgreSQL 17 container, with DATABASE_URL and DIRECT_DATABASE_URL pointing at a disposable database and TEST_POSTGRES_URL at a separate empty concurrency database. On another machine supply isolated equivalents. The full suite includes a two-session race over one credit. Exactly one attempt and one hold survived.

```bash
source /tmp/tef06/pgenv
uv run alembic heads
uv run alembic upgrade head
uv run alembic downgrade 0076_assessment_forms
uv run alembic upgrade head
uv run alembic current
uv run python -m app.cli.assessment_usage_report --dry-run
uv run python -m app.cli.assessment_usage_report --dry-run
unset DATABASE_URL DIRECT_DATABASE_URL
uv run pytest -q -rs --tb=short --show-capture=no --log-disable=aiosqlite
```

The round trip ended at the single 0078 head. Two report runs gave identical totals and preserved an unattributed active fixture reservation. SQLite also exercised two 0078 round trips over an existing reservation. An initial shared PostgreSQL test fixture accumulated rows across tests. A fresh migrated database with per-test rollback and savepoint-backed sessions isolated the counts. All 12 selected checks passed. The local `migrated06` pytest plugin replaced `conftest.TestingSessionLocal` with an async session factory bound to a fresh outer transaction per test, with `join_transaction_mode="create_savepoint"`, autoflush and expire-on-commit disabled.

```bash
source /tmp/tef06/db
uv run alembic upgrade head
PYTHONPATH=/tmp/tef06:$PWD:$PWD/tests uv run pytest -p migrated06 tests/test_assessment_billing.py tests/test_student_practice_simulations.py::test_simulation_quote_and_confirm_are_atomic tests/test_guest_diagnostic.py::test_diagnostic_entitlement_first_use_and_legacy_retake -q --tb=short --show-capture=no
```

Run frontend commands from `apps/web` with Node 24. The two focused files passed 14 tests. All 611 tests across 74 files passed with jsdom media and canvas notices. Lint passed with 217 warning lines and the build passed with a chunk-size warning.

```bash
pnpm test tests/SimulationAccess.test.tsx tests/AssessmentDetail.test.tsx
pnpm lint
pnpm build
pnpm test
pnpm exec vite --host 127.0.0.1 --port 5196 --strictPort
# In a second terminal in apps/web
BILLING_QA=1 ASSESSMENT_QA_URL=http://127.0.0.1:5196 ASSESSMENT_QA_OUTPUT=/tmp/tef06 node tests/student-assessment.browser.mjs
```

The Chromium fixture checked assessment and full-practice confirmations at 1440 and 390 px, including mobile dark theme, keyboard opening, horizontal overflow, focus, Escape and return to the trigger. An example hold showed 600 included seconds and 300 pack seconds. The browser test sends no paid start. Screenshots were inspected locally. Live payment and voice providers, real learner histories, screen-reader output, Windows execution and production deployment were outside this run.

## Files for the next agent

- API under `apps/api` · `alembic/versions/{0077_assessment_confirmations,0078_assessment_usage}.py`, `app/cli/assessment_usage_report.py`, `app/workers/tasks.py`.
- Under `apps/api/app/modules` · `assessments/{models,router,service}.py`, `billing/{assessment_quotes,assessment_usage,learning_access,learning_access_models,simulation_access,simulation_seconds}.py`, `learning/{journey_models,journey_schemas,simulations}.py`.
- Under `apps/api/tests` · `test_{assessment_billing,guest_concurrency_postgres,guest_diagnostic,learning_journey_migration,student_practice_simulations}.py`.
- Under `apps/web` · `src/features/learning/SimulationAccess.tsx`, `tests/SimulationAccess.test.tsx`, `tests/student-assessment.browser.mjs`.
- This handoff. No subsequent implementation step was started.
