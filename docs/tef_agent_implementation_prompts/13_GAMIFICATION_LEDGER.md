# Step 13 — Gamification ledger and progress rewards

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Implement lightweight gamification using `11_GAMIFICATION.md`.

Scope:
- Keep XP as an append-only ledger separate from proficiency and readiness.
- Award XP only for qualifying canonical events; use idempotency keys so event replay cannot double-award.
- Implement the specified activity reward table, milestones, missions, achievements, streaks, and learner timezone handling to the extent defined for MVP.
- Avoid rewarding duplicate attempts or unqualified/technical-failure sessions unless the spec explicitly allows it.
- Ensure gamification cannot alter scoring, mastery, readiness, billing, or recommendation eligibility.
- Add safeguards against easily repeatable reward farming.

Acceptance:
- Tests for XP values, duplicate event delivery, idempotency, mission transitions, streak boundaries/time zones, and non-qualifying activities.
- Ledger totals reconcile with reward entries.
- UI clearly distinguishes XP/engagement from estimated level/mastery.
- No reward is issued twice for the same qualifying event.

Finish and STOP.
