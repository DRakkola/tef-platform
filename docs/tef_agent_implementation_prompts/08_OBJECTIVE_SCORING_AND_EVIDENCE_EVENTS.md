# Step 08 — Objective scoring and immutable evidence events

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Implement objective CE/CO scoring and evidence-event creation, using `05_SCORING_AND_FORMULAS.md` and `12_DATA_MODEL_AND_EVENTS.md`.

Scope:
- Keep attempt score, official-format raw correct count, skill evidence, mastery, readiness, and XP as distinct outputs.
- For objective TEF-style single-choice items, apply the specified raw correctness rule; question level/difficulty/skill weights must not change whether the answer is correct or the raw correct count.
- Convert each finalized response into one canonical parent observation/event and weighted skill contributions as specified.
- Handle correct, incorrect, unanswered, not reached, and technical failure distinctly.
- Exclude invalid/technical-failure observations from learning evidence according to the spec.
- Use transactional outbox or the repository's equivalent reliable event delivery pattern; ensure consumer idempotency.
- Avoid duplicate evidence from retries or repeated finalization.

Acceptance:
- Formula unit tests with known examples, multi-skill weighting, and invalid metadata.
- Invariant test: changing level/difficulty/skill weights never changes raw correctness.
- Tests for unanswered/not-reached/technical-failure policies.
- Duplicate event delivery does not duplicate evidence.
- Attempt finalization and event creation are transactionally safe.
- Do not present raw counts as official CCI scores.

Finish and STOP.
