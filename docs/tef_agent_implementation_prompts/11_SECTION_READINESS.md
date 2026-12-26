# Step 11 — Section readiness gates

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Implement section readiness following `08_SECTION_READINESS.md`.

Scope:
- Readiness is separate from mastery and attempt scores.
- Implement CE and CO readiness from independent performance, timing/completion, coverage, consistency, freshness, and evidence gates in the spec.
- Implement EE and EO readiness with independent task A and task B gates. Strong task A cannot compensate for failed or missing task B.
- Drills can contribute to skill mastery but cannot alone establish simulation readiness.
- Require independent checkpoints and timed evidence where specified.
- Return explicit state and missing-requirement reason codes. Do not show a readiness percentage if required evidence is insufficient.
- Use configurable, versioned MVP thresholds; label them as heuristics pending validation.

Acceptance:
- Table-driven tests for every readiness state and each hard gate.
- Tests prove drill-only history cannot pass readiness.
- Tests prove missing task A or B evidence blocks productive-section readiness.
- Tests for stale evidence, low confidence, insufficient attempts, and critical skill floors.
- Deterministic recompute produces the same result from the same evidence.

Finish and STOP.
