# Step 09 — Global learner mastery projection

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Implement the learner mastery projection using `06_GLOBAL_PROGRESS_AND_MASTERY.md` and the canonical scoring/evidence spec.

Scope:
- Track evidence by learner × skill × CEFR target level as defined by the spec.
- Implement the specified evidence weighting and mastery update formula exactly once in a domain service.
- Preserve evidence provenance, confidence/evidence sufficiency, recency, and status separately from the mastery estimate.
- `NOT_ASSESSED` must remain distinct from a low score or zero mastery.
- Starting diagnostic creates a CE/CO baseline only. It must not assign EE/EO proficiency.
- EE/EO can gain evidence only from appropriate evaluated writing/speaking activity.
- Keep diagnostic baseline immutable; later performance may update current estimates without rewriting the original baseline.
- Add rebuild/recompute from canonical evidence and compare it to incremental projection.

Acceptance:
- Formula tests for no evidence, correct/incorrect observations, multiple weighted skills, recency, and confidence/status boundaries.
- Integration tests: diagnostic affects CE/CO only; EE practice affects EE only; EO practice affects EO only.
- Rebuild equals live projection for the same event history.
- Event replay and duplicate delivery are idempotent.
- UI/API must not turn missing evidence into 0%.

Finish and STOP.
