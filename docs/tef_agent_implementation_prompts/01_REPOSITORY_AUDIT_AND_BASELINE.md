# Step 01 — Repository audit and implementation baseline

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Audit the repository before implementing features.

Scope:
- Read `AGENTS.md` and the modular TEF specs, especially the overview, roadmap, open decisions, and assessment implementation plan.
- Map the current assessment, question metadata, attempts/responses, timing, billing/entitlements, evaluation, progress/learning, API, frontend, migrations, workers, and tests.
- Identify existing implementations that should be extended rather than duplicated.
- Run the repository's documented baseline checks where feasible.
- Identify the highest-risk blockers, spec/code mismatches, open decisions that block implementation, and likely migration concerns.

Do not implement product features in this step. Do not refactor.

Acceptance:
- Add a concise repository implementation map in the project's appropriate docs location, unless an equivalent current document exists; if updating one, preserve its useful content.
- Include a spec-to-code table with `implemented`, `partial`, `missing`, or `conflicting` status and evidence paths.
- Record exact baseline test commands/results and environment limitations.
- Recommend the first implementation slice based on the actual codebase, aligned with the documented roadmap.
- If the repository lacks the specs, stop and report that rather than fabricating the map.

Finish using the master handoff format and STOP.
