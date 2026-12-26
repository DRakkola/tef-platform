# 04 — LOFT Form Assembly and Bank Readiness

**Status:** Draft implementation specification  
**Scope:** Template-driven Linear-on-the-Fly Testing for CE/CO and task/scenario selection for EE/EO.

## 1. Objectives and boundaries

LOFT assembles a form from a curated question bank at attempt start. It reduces the need to manually maintain many fixed forms and creates varied attempts under a common blueprint.

**Important:** Blueprint-constrained forms are not psychometrically equated. The same count, nominal CEFR distribution and editorial difficulty distribution do not prove equal measurement difficulty. Do not market generated forms as statistically equivalent until item calibration and form-equating have been validated.

## 2. Content candidate is a bundle

A selection candidate must include all required dependencies:

- Published `QuestionVersion` and pinned stimulus/document revision.
- Correct section/modality and response type.
- Valid target CEFR, difficulty and skill mappings.
- For CO exam conditions: playable private audio and complete `playback_events` with `timing_basis=SOURCE`, non-null preview/response durations and audio duration.
- `QuestionGroupVersion`, gap sets and `KEEP_TOGETHER`/`MAY_SPLIT` policy.
- Shared stimulus/audio relationship and `assembly_key`.
- Enemy-item restrictions across sections/runs.

Never duplicate a playback event for questions sharing one recording. Never split a `KEEP_TOGETHER` bundle or gap set.

## 3. Template blueprints

A blueprint freezes:

- question count (40 CE / 40 CO for approved section simulation),
- CEFR distribution,
- editorial difficulty distribution,
- categories/section quotas (CE1–CE5, CO1–CO4 where defined),
- item type mix,
- skill coverage targets,
- stimulus/group constraints,
- timing/playback policy,
- exposure policy,
- selection algorithm version.

Regular tests may have allowed setting values. Official-format simulation blueprints must preserve the approved structural profile. A new approved blueprint version may change editorial selection quotas only through review and only if the official structure remains satisfied. Any custom relaxation that departs from the approved simulation profile results in `TEST`, not TEF simulation.

## 4. Selection algorithm

For each section blueprint:

1. Build eligible candidate bundles from approved, active revisions.
2. Apply hard constraints: item count, section structure, duration, response type, navigation, playback, task presence, no duplicates, no enemy items, group integrity.
3. Apply recent exposure exclusion to both questions and shared stimuli.
4. Compute exposure-aware selection weights.
5. Fill blueprint cells with constrained selection and bounded backtracking.
6. Verify the finished form and CO schedule budget.
7. Freeze every selected version and ordering.

### 4.1 Exposure window semantics

Use a precise rule: exclude a question/stimulus if it appeared in either of the learner's last 10 delivered attempts **or** within the last 30 calendar days. This is the union of exclusions, not the smaller set. An explicit policy version records the rule.

### 4.2 Exposure score

Initial selection weight:

```text
selection_weight = (1 / (1 + bank_exposure_count))
                 * level_match_factor
                 * diversity_bonus
```

Avoid reusing a document/stimulus cluster already selected in the current form. This formula is for selection, not mastery evidence.

### 4.3 Seeded variation and reproducibility

- Generate a server-side cryptographically strong seed per assembly.
- Use a deterministic seeded PRNG for tie-breaking/weighted selection.
- Persist seed, algorithm version, blueprint version, candidate eligibility snapshot/version, exposure-policy version, selected bundle IDs, selected immutable revisions and order.
- Replaying same seed + same candidate snapshot + same versions must reproduce the same form.
- Different seeds should vary forms when the eligible pool permits; uniqueness is not guaranteed when constraints are tight.
- The frozen `AssessmentVersion` is authoritative for the delivered attempt; seed replay is an audit/test tool.

## 5. Relaxation policy

Only ordinary TEST templates may relax editorial constraints. Example ladder:

1. Drop exact taxonomy leaf/subskill filter.
2. Relax difficulty mix to uniform.
3. Widen CEFR by one adjacent level, if allowed by the template.
4. Relax editorial category quota.

Never relax count, duration, navigation, playback, task presence or exam-condition rules. Record every relaxation and show a notice before start. If a simulation blueprint cannot be assembled, return `ASSEMBLY_INFEASIBLE` (409) with no credit consumption.

## 6. Publish-time readiness

Run 100 synthetic assemblies as a smoke test, not a proof of real-world sufficiency. Also compute the intersection of all constraints:

- hard eligibility,
- CEFR/difficulty/category quotas,
- SOURCE timing coverage,
- recent-exposure exclusions,
- enemy-item rules,
- shared-stimulus/group integrity,
- per-cell bundle coverage.

Initial planning heuristics: at least 3× eligible bundles per required simulation cell and 5× for a full exam. These multipliers do not replace intersection-based availability.

### Required worst-case fixtures

- Scarce CEFR/difficulty/category cells.
- High-exposure learner (last 10 attempts + 30-day window).
- Shared audio with multiple questions.
- `KEEP_TOGETHER` bundle and enemy-item collision.
- Empty/depleted pool.
- Concurrent assembly attempts.
- Same seed/same snapshot determinism.
- Different seed form variation when feasible.
- CO aggregate schedule over 2,400,000 ms.

## 7. Item quality and future calibration

Track per item version:

- facility (correct-response rate),
- discrimination (item performance relationship to a defensible ability measure),
- distractor effectiveness,
- exposure count,
- performance by target CEFR group,
- content validity/reviewer status,
- invalidation history.

Negative discrimination, ambiguous keys, ineffective distractors and extreme facility trigger review. Future IRT/item calibration and form-equating are separate workstreams. Until then, show raw scores and internal estimates only; do not claim equivalent forms or official /699 conversion.

## 8. Data to freeze

`AssessmentVersion` must include template snapshot, blueprint snapshot, question/stimulus/group versions, answer keys, option order, playback events, timing profile, selected order, assembly seed/algorithm version, exposure policy, relaxations and scoring policy version.
