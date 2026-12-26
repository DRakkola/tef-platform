# Step 16 — End-to-end integration and release gate

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Run the integration stage only after the user has approved all preceding steps.

Scope:
- Exercise the complete path: activity start → frozen form/session → responses/submission → scoring/evaluation → evidence/outbox → mastery → readiness → recommendations → XP.
- Cover the CE/CO-only diagnostic; CE/CO drills; variable tests; partial TEF sections; full four-section simulation; EE practice; EO practice; retries, refresh, timeouts, and technical failures.
- Validate billing reservation/settlement and no-charge-on-failed-start behavior.
- Run migrations in a disposable test database and verify upgrade/downgrade or document irreversible constraints.
- Run backend lint/type/security/tests and frontend lint/type/tests/build according to repository instructions.
- Run browser visual QA on key screen sizes where tooling is available.
- Review feature flags, rollout compatibility, event replay, observability, and rollback plan.

Do not fix unrelated failures without reporting scope. Do not deploy or run destructive production operations.

Acceptance:
- Provide a test matrix with pass/fail/not-run and evidence for each critical journey.
- Verify projection rebuild matches incremental state.
- Verify duplicate events cannot duplicate evidence or XP.
- Verify timing and scoring contracts remain intact.
- Record remaining risks, rollout order, and rollback steps.
- Do not call the system production-ready if any critical gate is failing or unverified.

Finish and STOP. Do not deploy.
