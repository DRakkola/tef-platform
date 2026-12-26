# Step 10 — EE/EO evaluation and productive evidence

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Implement or integrate productive-skill evaluation following `07_EE_EO_EVALUATION.md`.

Scope:
- Inspect existing writing correction, speaking/audio capture, transcript, rubric, AI evaluator, and human teacher-review flows.
- Use versioned rubrics and persist evaluator version, criteria, normalized results, confidence, and provenance.
- For EO, use the student's actual submitted audio/recording and approved derived artifacts; do not score a fabricated transcript as if it were the student's audio.
- Keep AI evaluations provisional where the spec requires it; human overrides must supersede/replace evidence rather than count as a second independent performance.
- Attribute rubric criteria to skills using validated mappings/weights.
- Keep EE and EO independent; neither is inferred from CE/CO.
- Support task A and task B as separate components.

Acceptance:
- Tests for missing/invalid submission, evaluator failure/retry, rubric normalization, version pinning, skill attribution, and human override supersession.
- One submission cannot be counted twice after retry or human review.
- EE and EO remain `NOT_ASSESSED` until qualifying evidence exists.
- UI exposes evaluation status and any uncertainty honestly.
- External AI calls are mocked in deterministic tests; do not require paid live calls for the test suite.

Finish and STOP.
