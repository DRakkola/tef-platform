# 09 — Next-Best-Activity Recommendation Engine

**Status:** Draft for implementation  
**Purpose:** Select the next useful learning activity from the learner's mastery, readiness, evidence confidence, goals and available content.

## 1. Design principles

- Recommend a specific next action with an understandable reason.
- Prioritize weak/high-impact skills, uncertainty, transfer validation and readiness.
- Offer EE/EO practice immediately when those sections are not assessed.
- Do not recommend full simulation based on mastery alone.
- Keep student manual override available with a clear explanation.
- Recompute after meaningful evidence, goal change, diagnostic refresh or content change.

## 2. Candidate activity types

- CE/CO focused drill.
- Variable test.
- Partial CE/CO simulation.
- EE practice (A/B or guided).
- EO practice (A/B or guided).
- Partial EE/EO complete-section simulation.
- Full TEF simulation.
- Spaced review drill.

## 3. Eligibility before ranking

Run hard eligibility checks first:

| Candidate | Eligibility |
|---|---|
| First EE sample | EE `NOT_ASSESSED`; available immediately |
| First EO sample | EO `NOT_ASSESSED`; available immediately |
| Focused drill | Skill below target, low confidence, stale, or needs practice |
| Variable test | Drill improvement or uncertainty requires independent transfer validation; blueprint can cover target skills |
| Partial CE/CO | Section readiness gates in `08_SECTION_READINESS.md` pass |
| Partial EE/EO | Both task components pass task-level evidence gates |
| Full TEF simulation | All four section readiness gates pass; recent independent checkpoints; no critical unaddressed gap |
| Spaced review | Skill has stale current evidence or confidence is declining |

Student can manually start a test/simulation if policy permits even when not recommended. Store `manual_override=true` and label its diagnostic/checkpoint role.

## 4. Priority formula

All factors are normalized to `[0,1]`:

```text
priority = 0.35 * target_gap
         + 0.20 * strategic_importance
         + 0.15 * uncertainty
         + 0.15 * staleness
         + 0.15 * readiness_impact
```

Definitions:

- `target_gap`: for a target skill at the learner's target CEFR level, `clamp((target_mastery_floor - mastery_mean) / target_mastery_floor, 0, 1)`. Initial `target_mastery_floor=0.80`. If the target level has no evidence, do not call it weak; set target_gap to a neutral/configured value and raise uncertainty so the engine recommends a checkpoint or diagnostic activity.
- `strategic_importance`: normalized importance assigned in the target section blueprint (0–1).
- `uncertainty`: 1.0 for NOT_ASSESSED; otherwise mapped from evidence-confidence state / internal uncertainty width (LOW higher than MODERATE, HIGH lower).
- `staleness`: `clamp(days_since_last_valid_independent_evidence / freshness_window_days, 0, 1)`.
- `readiness_impact`: normalized shortfall in the weakest required section/task readiness component.

Do not treat a weak confidence estimate as proof of a weak skill. If evidence is insufficient, recommend an assessment/checkpoint rather than remedial drills by default.

## 5. Goal model

```json
{
  "target_exam": "TEF_CANADA",
  "target_cefr": "B2",
  "target_nclc": null,
  "target_exam_date": "2027-06-01",
  "priority_sections": ["CO", "EE"]
}
```

If the learner has no goal, use a balanced provisional pathway and ask them to set a goal. Do not assume the same NCLC requirement for all learners.

## 6. Recommendation selection

1. Read latest learner profile snapshot.
2. Build eligible candidates using readiness, evidence and access rules.
3. Calculate skill priority scores.
4. Map high-priority targets to available content/activity blueprints.
5. Estimate expected value: skill coverage, gap reduction, context novelty, time budget and readiness impact.
6. Apply repetition controls (avoid recommending same prompt/drill repeatedly without reason).
7. Choose one primary and up to two secondary recommendations.
8. Persist the decision, snapshot, rule version, candidate scores and reason codes.

## 7. Initial reason codes

- `WEAK_SKILL`
- `LOW_CONFIDENCE`
- `TRANSFER_CHECK`
- `SECTION_READY`
- `PRODUCTIVE_SKILL_NOT_ASSESSED`
- `STALE_EVIDENCE`
- `FULL_SIMULATION_READY`
- `TIME_MANAGEMENT_GAP`
- `TASK_COMPONENT_MISSING`
- `CONTENT_UNAVAILABLE`

## 8. Freshness defaults

- CE/CO independent checkpoint: 30 days.
- EE/EO practice evidence: 45 days.

Freshness affects current readiness/recommendation, not lifetime achievement or historical raw scores.

## 9. Decision record

```json
{
  "recommendation_id": "rec_0042",
  "learner_id": "stu_001",
  "activity_id": "test_b2_co_mixed_03",
  "activity_type": "variable_test",
  "priority_score": 0.84,
  "reason_codes": ["TRANSFER_CHECK", "WEAK_SKILL"],
  "target_skills": ["infer_speaker_intention@B2"],
  "profile_snapshot_id": "profile_snap_119",
  "rule_version": "recommendation_policy_v1",
  "status": "offered"
}
```

## 10. Do not do this

- Do not use XP as a recommendation input for ability.
- Do not recommend full exam solely because average mastery exceeds a threshold.
- Do not use skill-drill percentages as a substitute for timed section performance.
- Do not infer unassessed EO/EE levels from CE/CO diagnostic results.
- Do not recommend inaccessible or infeasible generated forms.

## 11. Entry, transfer and return paths

Include the starting CE/CO diagnostic as an eligible candidate for learners with no starting profile and an available diagnostic entitlement. Resume an existing attempt first. After successful completion, exclude that first-use candidate. Retakes follow 10 §3 and 15 §2.2. Offer eligible first EE and EO samples without requiring placement (briefing pp. 3–4, 11).

If A has sufficient evidence and B is missing, name B and explain why. If drills improve, offer a compatible fresh mixed test. If current evidence is stale, offer a refresher. If a timed checkpoint is the missing condition, offer an eligible checkpoint test or explain the voluntary early simulation option. An approaching learner may choose a checkpoint without receiving a simulation-ready label. Access, content and timing checks always apply.

After a complete simulation, recompute from finalized observations and explain the next priority. While an evaluator is pending, show the available results and which evidence is outstanding. Do not substitute zero or recommend from unfinished scores.
