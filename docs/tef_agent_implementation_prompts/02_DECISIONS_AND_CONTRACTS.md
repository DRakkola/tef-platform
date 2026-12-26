# Step 02 — Resolve blocking decisions and freeze contracts

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Prepare the minimum implementation contracts needed before schema and service changes.

Scope:
- Review `15_OPEN_DECISIONS_AND_CONFIG.md` and conflicts discovered in Step 01.
- Identify only decisions that block the next one or two implementation slices; do not try to resolve every future product question.
- Define canonical names/enums, source-of-truth ownership, versioning rules, error semantics, and event boundaries needed for the first slices.
- Confirm which rules are decided, MVP defaults, or still open.

Do not implement the feature system yet. Do not invent official TEF scores or calibrations. Do not mark product decisions as approved without user authorization.

Acceptance:
- Create/update a decision register with decision, status, owner, impact, and dependent step.
- Document the smallest necessary contracts and any backward-compatibility strategy.
- Ask the user for explicit choices only where an unresolved decision materially blocks safe implementation. Otherwise leave it open and isolate it behind configuration.
- Provide a proposed implementation sequence based on repository reality.

Finish with PASS / PARTIAL / BLOCKED and STOP. If user decisions are required, do not proceed to Step 03 until answered.
