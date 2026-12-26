# Step 04 — Skill taxonomy and versioned question/task metadata

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Implement the first domain slice for canonical skill and content metadata, following `04_LOFT_FORM_ASSEMBLY.md`, `06_GLOBAL_PROGRESS_AND_MASTERY.md`, `12_DATA_MODEL_AND_EVENTS.md`, and existing repository patterns.

Scope:
- Inspect existing question/task/stimulus/version models first; extend rather than duplicate.
- Ensure each question supports a level, difficulty, and one or more skills with validated weights.
- Validate skill weights (must be valid, positive/non-negative per the spec, and sum to the required total); do not silently normalize invalid author input unless the spec explicitly requires it.
- Represent section/task identity and immutable published metadata/version snapshots where required.
- Preserve old records and provide a migration/backfill strategy if needed.
- Keep official form blueprints distinct from flexible test configurations.

Do not build the full LOFT assembler or progress projection in this step.

Acceptance:
- Model/schema and migration tests cover valid metadata, invalid weights, multiple skills, and legacy records.
- Published/used metadata can be traced to a version.
- API/admin validation returns actionable errors.
- Migration upgrade is tested; downgrade limitations are documented.
- No change to objective raw scoring based on level, difficulty, or skill weights.

Finish and STOP.
