# Step 15 — Admin recompute, observability, and operations

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Implement operational controls required to maintain correctness over time.

Scope:
- Add authorized, audited admin recompute/rebuild endpoints or jobs as specified.
- Make recompute idempotent and safe to retry; prevent concurrent rebuilds from corrupting projections.
- Add useful structured logs/metrics for failed event processing, stale projections, evaluator failures, billing reconciliation, and rebuild status without leaking personal content.
- Provide a dry-run or report mode for migration/backfill where appropriate.
- Ensure event outbox retries, dead-letter handling, and operational recovery follow existing infrastructure patterns.
- Do not expose arbitrary learner data or unrestricted recompute endpoints publicly.

Acceptance:
- Tests for authorization, audit log, duplicate/concurrent recompute, retry, and projection equivalence.
- Operator documentation includes commands, preconditions, expected output, and recovery/rollback notes.
- Sensitive text/audio is not written to logs.
- Production execution is not performed.

Finish and STOP.
