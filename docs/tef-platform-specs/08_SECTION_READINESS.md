# 08 — Section Readiness System

**Status:** Draft for implementation  
**Formula authority:** `05_SCORING_AND_FORMULAS.md`.

## 1. Definition

Mastery measures evidence that a skill can be performed on comparable tasks. Readiness measures whether a learner can perform a complete section under relevant examination conditions: content coverage, timing, task requirements, completion and consistency.

A learner can have high skill mastery but low examination readiness.

## 2. Readiness dimensions

- `performance`: independent, section-relevant assessment performance.
- `timing_and_completion`: pacing, completion, omissions, unanswered/not-reached rate and time-limit behavior.
- `consistency`: repeat performance across independent attempts/contexts.
- `coverage`: required skill, task, question-type, stimulus and level coverage.
- `confidence`: evidence sufficiency/diversity.

Coverage and confidence are hard gates, not bonus points in the readiness index.

## 3. Section models

### CE

Performance from independent mixed tests and timed CE simulations. Behavior includes pacing, completion, omissions and navigation/revision behavior. Focused drills improve mastery but do not independently make CE simulation-ready.

### CO

Performance from independent mixed tests and timed CO simulations. Behavior includes sequential completion, unanswered/not-reached rate, response-window control and audio activity/stimulus coverage. A drill-only history is insufficient for simulation readiness.

### EE

Maintain separate `EE_A` and `EE_B` readiness. A measures article continuation; B measures opinion expression/justification. Use task rubric performance, task completion/constraints and consistency across prompts. Complete EE readiness requires both components.

### EO

Maintain separate `EO_A` and `EO_B` readiness. A measures information-seeking interaction; B measures persuasion and response to objections. Use interaction/task criteria, audio-derived language evidence, objective completion and consistency. Complete EO readiness requires both components.

## 4. Index formulas (MVP defaults)

CE/CO:

```text
readiness_index = 0.75 * recent_independent_performance
                + 0.15 * timing_and_completion
                + 0.10 * consistency_across_attempts
```

EE/EO task component:

```text
readiness_index = 0.75 * rubric_performance_excluding_task_fulfilment
                + 0.15 * task_fulfilment
                + 0.10 * consistency_across_submissions
```

All components are normalized to `[0,1]`. The EE/EO rubric-performance component must exclude task fulfilment if that criterion is scored separately. If the implementation cannot separate it, use the full rubric score once and remove the extra task-fulfilment term.

The component weights are pilot defaults, not official TEF weights.

### 4.1 Component definitions

- `recent_independent_performance`: weighted average of the last up to 3 compatible independent checkpoints (variable tests or timed section simulations); suggested recency weights 0.50, 0.30, 0.20 from newest to oldest. Focused drills are excluded.
- `timing_and_completion` (CE/CO): 0.50 × completion ratio + 0.50 × (1 − omission ratio). Completion ratio = answered items / presented scored items. Omission ratio = (presented unanswered + not reached) / total scored items. Technical failures are excluded and create incidents.
- `consistency_across_attempts`: when at least 2 independent checkpoints exist, `clamp(1 − stddev(recent_checkpoint_scores) / 0.25, 0, 1)`. If fewer than 2 exist, readiness remains insufficient rather than substituting an arbitrary neutral value.
- `rubric_performance_excluding_task_fulfilment`: weighted mean of approved rubric criteria except task fulfilment, using the finalized task evaluation.
- `task_fulfilment`: separate normalized task objective measure. Do not include the same criterion in both components.
- `consistency_across_submissions`: computed from independent finalized submissions using the same normalized stability rule; require at least 2 submissions.

## 5. Readiness states

| State | Meaning |
|---|---|
| `INSUFFICIENT_EVIDENCE` | Coverage/confidence gate not met |
| `BUILDING` | Evidence exists; performance below target or inconsistent |
| `APPROACHING_TARGET` | Near target but one or more gates are not met |
| `SIMULATION_READY` | Coverage, independent performance, timing and recency gates pass |
| `TARGET_CONSISTENT` | Index ≥ 0.85 and target-level performance is sustained across at least 2 recent independent contexts |

MVP index bands (configurable):

- `BUILDING`: index < 0.65 after minimum evidence exists.
- `APPROACHING_TARGET`: 0.65 ≤ index < 0.80, or index ≥ 0.80 but a hard gate is missing.
- `SIMULATION_READY`: index ≥ 0.80 and all section/task coverage, independence, timing, evidence and freshness gates pass.
- `TARGET_CONSISTENT`: index ≥ 0.85 and the target is sustained across at least 2 recent independent contexts.

Do not show a readiness percentage when required evidence is missing. Show the state and missing requirements instead. These cutoffs are MVP heuristics and must be calibrated against observed practice outcomes.

## 6. Initial eligibility gates (MVP; configurable)

### Partial CE/CO simulation

- Required skill coverage at least 70% as a preliminary gate.
- All critical skills have minimum evidence; no critical skill below configured floor.
- At least one independent variable-test checkpoint and at least one timed section simulation/checkpoint.
- Readiness index ≥ 0.80.
- Recent timed performance evidence (30-day freshness); drills alone cannot pass.
- CO additionally requires valid audio/task format and SOURCE timing coverage.

### Partial EE/EO simulation

- At least two usable evaluated samples per task component (A and B), across distinct prompts/task variants.
- Overall productive evidence gate (initial generic minimum: 3 finalized submissions across 2 prompts/variants).
- Required rubric criteria covered and evaluator confidence above configured floor.
- Each task component readiness index ≥ 0.80.
- At least one timed/TEF-like task per task component before labelling the complete section `SIMULATION_READY`.
- A and B must independently satisfy their respective gates; neither component can compensate for the other.

### Full TEF simulation

All four sections must have current profiles, sufficient evidence and task coverage. CE/CO need recent timed independent checkpoints; EE/EO need A and B task evidence and timed productive practice. All four section readiness states must be `SIMULATION_READY` or `TARGET_CONSISTENT`, and critical skill gaps must have a documented action plan. Students may manually override the recommendation; the run is then a checkpoint/diagnostic, not proof of readiness.

## 7. Target-aware readiness

Readiness thresholds should be compared with the learner's declared target (CEFR or relevant NCLC goal), not a universal assumption. If no target exists, use a balanced default and prompt the learner to define a goal. A readiness index is not an official TEF score and does not guarantee an immigration outcome.

## 8. Data contract

Store per section/task:

- readiness index and state,
- component values,
- skill/task coverage,
- independent attempt count,
- timing metrics,
- evidence freshness,
- confidence state,
- profile snapshot ID,
- algorithm/config version.

## 9. Required tests

- Ten focused drills do not independently create simulation readiness.
- Strong CE mastery + poor timed CE remains high mastery / low readiness.
- EO-A high and EO-B unassessed does not create full EO readiness.
- EE-B high and EE-A weak does not create full EE readiness.
- Missing coverage returns `INSUFFICIENT_EVIDENCE`, not a misleading index.
- Task fulfilment is not double-counted.
