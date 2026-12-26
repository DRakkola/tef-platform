# Step 12 — Next-best-activity recommendations

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Implement the recommendation engine using `09_RECOMMENDATION_ENGINE.md`.

Scope:
- Generate candidate activities from the actual available catalog and the learner's current evidence/readiness state.
- Enforce eligibility before ranking; never recommend an unavailable or invalid assessment.
- Use the spec's target gap, strategic importance, uncertainty, staleness, and readiness impact inputs/formulas.
- Provide stable reason codes and a human-readable explanation for each recommendation.
- Recommend skill drills, variable tests, partial simulations, full simulations, EE practice, or EO practice only when relevant conditions are met.
- A full simulation recommendation must obey all four section readiness/evidence gates.
- When evidence is insufficient, recommend a diagnostic/checkpoint rather than falsely claiming a skill is weak.
- Make ranking deterministic for identical inputs unless the spec explicitly requires randomness.

Acceptance:
- Unit tests for eligibility, scoring/ranking, tie-breaks, unavailable content, missing evidence, stale evidence, and full-simulation gates.
- Integration tests prove recommendations change after evidence/readiness updates.
- Every recommendation has a reason code and actionable explanation.
- No hard-coded recommendation that bypasses the catalog or eligibility checks.

Finish and STOP.
