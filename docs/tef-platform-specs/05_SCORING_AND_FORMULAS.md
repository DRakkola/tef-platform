# 05 — Scoring and Formula Catalogue

**Status:** Normative scoring contract  
**Purpose:** One canonical reference for all raw-score, evidence, mastery and readiness formulas. Other documents must refer here rather than redefine formulas.

## 1. Separate result domains

1. **Attempt score** — result under that activity's scoring rule.
2. **TEF-style raw result** — raw correct/total for objective section simulation.
3. **Skill mastery** — internal estimate per skill and CEFR level.
4. **Section readiness** — ability to perform under section/task conditions.
5. **XP** — engagement ledger.

Never merge these values.

## 2. CE/CO objective raw score

For TEF-style single-choice item `i`:

```text
raw_points_i = 1 if answer_i == correct_option_i else 0
section_raw_score = SUM(raw_points_i)
max_raw_score = number_of_scored_items
raw_percentage = section_raw_score / max_raw_score
```

Wrong and unanswered items score zero. No negative marking. `target_cefr_level`, `difficulty` and `skill_weights` do not change raw points.

Generic TEST templates may have their own scoring policies, but policy version and denominator must be recorded. Do not compare arbitrary variable tests solely by overall percent.

## 3. Official calibrated score boundary

The platform does not reproduce the proprietary/official TEF conversion by applying a linear multiplier to raw percentage. A `/699` value may only be stored if it comes from an authorized official process or a separately validated and clearly labelled estimate. A raw 29/40 result is not an official TEF score.

## 4. Objective evidence weight

For an answered objective response:

```text
observation_weight = source_factor
                   * item_quality_factor
                   * exposure_factor

skill_contribution_weight = observation_weight * question_skill_weight
```

Canonical initial source factors (MVP defaults):

| Source | Factor |
|---|---:|
| CE/CO starting diagnostic | 0.45 |
| Focused skill drill | 0.75 |
| Variable test | 0.90 |
| Partial TEF simulation | 1.00 |
| Full TEF simulation | 1.00 |

`item_quality_factor` starts at 1.0 for validated items; reduce or void evidence for invalid items through audited correction events. Difficulty 1–5 is not an evidence multiplier.

### Exposure factor

| Exposure of same immutable item version | Factor |
|---|---:|
| First exposure | 1.00 |
| Second exposure | 0.20 |
| Later exposure within 30 days | 0.05 |
| Spaced refresh after 30 days | Configurable small factor; never a new unseen item |

Exposure is also tracked by stimulus/prompt cluster. Same-audio questions are correlated; apply a shared-stimulus cap.

## 5. Response outcomes

| State | Raw scoring | Mastery update | Behavior/readiness |
|---|---|---|---|
| Correct | +1 | Outcome 1, positive evidence | Positive performance |
| Incorrect | 0 | Outcome 0, negative evidence | Negative performance |
| Presented unanswered/skipped/timed out | 0 for timed MCQ | No mastery update by default | Omission metric |
| Not reached | Activity-rule score, usually 0 | No mastery update | Pacing/coverage metric |
| Technical failure/invalidated | Exclude or void | None | Incident |
| Hint used | Exercise scoring rule | Suppress/reduce independent evidence | Not independent exam evidence |

Crucial: response outcome is **not** multiplied into observation weight. A wrong answer must still carry non-zero evidence weight and update failure evidence.

## 6. Multi-skill attribution

Question skill weights must be positive and sum to 1. Each response creates one parent evidence event and one contribution per mapped skill.

Example:

```text
source = 0.75; quality = 1.0; exposure = 1.0
skill weights: main_idea=0.70, inference=0.30
base observation weight = 0.75
main_idea contribution = 0.75 * 0.70 = 0.525
inference contribution = 0.75 * 0.30 = 0.225
```

A correct response adds positive contributions; an incorrect response adds negative contributions with the same weights. Multi-skill attribution is an authored estimate; focused one-skill activities are preferred for clean diagnosis.

## 7. Beta-Bernoulli mastery heuristic

Per `(learner_id, skill_code, cefr_level)`:

```text
alpha = prior_alpha + SUM(weight_i * outcome_i)
beta  = prior_beta  + SUM(weight_i * (1 - outcome_i))
mastery_mean = alpha / (alpha + beta)
effective_evidence = SUM(weight_i)
```

MVP priors: `prior_alpha=1`, `prior_beta=1`. No evidence means `NOT_ASSESSED`; never display the neutral prior mean as proficiency.

This is a weighted mastery heuristic. Fractional weights, correlated stimuli, repeated exposure and editorial skill attribution mean the posterior interval is not automatically a calibrated statistical confidence interval.

## 8. Productive-skill evidence formula

Each finalized rubric criterion is normalized to `[0,1]`. For initial anchored 0–4 rubrics:

```text
normalized_performance = rating / 4.0
criterion_evidence_weight = source_factor
                           * evaluator_confidence
                           * criterion_skill_weight
                           * exposure_factor
weighted_success = criterion_evidence_weight * normalized_performance
weighted_failure = criterion_evidence_weight * (1 - normalized_performance)
```

Source factors: AI EE/EO practice = 0.60; human-reviewed EE/EO = 0.95. Rubric criterion quality factor is initially 1.0 only for approved rubrics. Do not apply difficulty as a multiplier. This normalization is an MVP approximation because 0–4 levels are ordinal; validate against human-reviewed samples.

Human override does not create a second independent performance. The final human-reviewed evaluation supersedes/retracts the AI evidence contribution, with both records retained for audit.

## 9. Caps and correlation

- Per learner-skill-level per activity attempt cap: 3.0 weighted evidence units (MVP default).
- Shared-stimulus cap: configured maximum across questions dependent on one audio/document.
- One event per attempt item/submission; idempotent contribution keys.
- Replays/retries cannot double count.

## 10. Readiness formulas

Readiness is separate from mastery. Coverage and evidence gates are hard prerequisites, not extra score bonuses.

CE/CO MVP index:

```text
readiness = 0.75 * recent_independent_performance
          + 0.15 * timing_and_completion
          + 0.10 * consistency_across_attempts
```

EE/EO MVP index:

```text
readiness = 0.75 * rubric_performance_excluding_task_fulfilment
          + 0.15 * task_fulfilment
          + 0.10 * consistency_across_submissions
```

All components are normalized to `[0,1]`. The EE/EO formula deliberately excludes task-fulfilment criterion from the first component when it is included separately. If that separation cannot be implemented, use a single complete rubric score + consistency and remove the extra task-fulfilment term.

## 11. Recommendation priority formula

All factors normalized to `[0,1]`:

```text
priority = 0.35 * target_gap
         + 0.20 * strategic_importance
         + 0.15 * uncertainty
         + 0.15 * staleness
         + 0.15 * readiness_impact
```

Hard eligibility gates execute before this ranking. A high priority cannot bypass safety, content availability, evidence coverage or billing access.

## 12. Gamification formula boundary

XP is computed only from verified events under a versioned reward policy. It never enters any scoring, mastery or readiness formula.
