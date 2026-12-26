# Step 06 — Billing and entitlement reservation lifecycle

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Implement only the billing/entitlement contract needed by the assessment flow, following `10_BILLING_AND_ENTITLEMENTS.md`.

Scope:
- Inspect current plans, credits, free allowances, mock-test history, and reservation logic.
- Implement or complete quote → reserve → settle/release with atomicity and idempotency.
- Handle failures before start, user abandonment, technical failures, retries, duplicate callbacks, and uncertain historical usage according to the approved spec.
- Keep the starting diagnostic entitlement separate from ordinary practice credits if specified.
- Ensure cost derivation is server-side; the client cannot choose a price or bypass an entitlement check.
- Do not perform a production migration or destructive reconciliation.

Acceptance:
- Tests for sufficient/insufficient balance, concurrent reservations, duplicate settlement, release, technical failure, and idempotent retries.
- Transactional boundaries and race behavior are documented.
- Migration/backfill has a dry-run/report mode where applicable.
- Existing entitlement behavior is preserved or a tested compatibility path is provided.
- No charge on failed assembly or failed pre-start validation.

Finish and STOP.
