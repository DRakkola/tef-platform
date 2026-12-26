# TEF Platform — Stepwise Agent Prompt Pack

## How to use

1. Give your coding agent `00_MASTER_AGENT_PROMPT.md` once as the standing rules.
2. Ensure the modular TEF specification files are available in the repository or point the agent to their actual location.
3. Submit `01_REPOSITORY_AUDIT_AND_BASELINE.md` as the first task.
4. Review the agent's handoff and run the checks you care about.
5. Approve the step explicitly. Then submit the next numbered prompt.
6. If a step is BLOCKED, resolve the blocker before advancing. Do not skip ahead just to maintain sequence.
7. Keep each step in its own branch/commit if that matches your workflow; the agent must not commit unless you authorize it.

## Recommended approval phrases

- `Approved. Proceed to Step 02 only.`
- `Revise Step 04: fix these acceptance failures, then stop.`
- `Blocked: answer this decision before implementation continues.`
- `Re-run verification for Step 07 only; do not add scope.`

## Why these steps are separated

The sequence follows the dependency graph: repository reality and decisions → baseline → taxonomy/versioning → assembly and billing → session timing → objective evidence → mastery → productive evaluation/readiness → recommendations/gamification → UI/operations → end-to-end QA.

If the actual codebase proves a dependency order must change, the agent must explain the reason and ask before rearranging major steps. It must not combine steps into a batch.

## Prompt files

- `00_MASTER_AGENT_PROMPT.md`: always-on implementation behavior and acceptance rules.
- `01`–`16`: one independently runnable implementation/verification prompt each.
