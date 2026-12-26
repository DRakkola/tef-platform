# Step 03 — Fix baseline blockers and establish test harness

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Address only the concrete baseline blockers that prevent safe incremental development.

Scope:
- Fix confirmed import/syntax/configuration defects that block tests or application startup.
- Establish or repair focused test fixtures/factories for the relevant domains.
- Preserve existing semantics; do not start implementing the full TEF feature set.
- Add regression tests for each confirmed bug fixed.

Acceptance:
- Application/test environment starts using repository conventions.
- Relevant baseline tests run reproducibly.
- Each bug fix has a failing-before/passing-after test where practical.
- No broad unrelated refactor or dependency upgrade.
- Report unresolved pre-existing failures separately.

Finish and STOP.
