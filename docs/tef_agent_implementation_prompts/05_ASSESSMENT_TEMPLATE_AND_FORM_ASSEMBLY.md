# Step 05 — Assessment templates and deterministic form assembly

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Implement template-driven form assembly using `01_ASSESSMENT_SYSTEM.md` and `04_LOFT_FORM_ASSEMBLY.md`.

Scope:
- Admin configures blueprints/templates, not a fixed list of individual questions.
- Build eligibility filtering and candidate selection against required section, level/difficulty distribution, skill coverage, stimulus/group constraints, and exposure constraints defined by the specs.
- Validate feasibility before an attempt is charged or started.
- Freeze the selected question/stimulus/group versions into an immutable attempt form snapshot.
- Ensure resume/reload/review use the same frozen form.
- Keep flexible tests distinct from official-format section simulations.
- If the existing repository already has an assembler, implement the missing requirements in that path rather than replacing it wholesale.

Acceptance:
- Unit tests for eligibility, hard constraints, coverage, infeasible blueprints, duplicate/exposure rules, and deterministic snapshot behavior.
- Integration test proves refresh/resume does not reshuffle questions.
- Infeasible assembly produces a clear error and no charge/reservation leak.
- A generated attempt can be audited back to the exact content versions.
- Do not claim psychometric equivalence without calibration evidence.

Finish and STOP.
