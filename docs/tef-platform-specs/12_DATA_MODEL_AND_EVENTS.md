# 12 — Data Model, Events and Projections

**Status:** Backend contract  
**Database:** PostgreSQL; Alembic migrations. Redis is not authoritative business storage.

## 1. Data model principles

- Immutable source records; rebuildable projections.
- Version every question, stimulus, task, rubric, blueprint, scoring policy and algorithm.
- Store snapshots on attempts so historical results do not change when content changes.
- One canonical evidence parent event per response/submission, with multiple skill contributions.
- All idempotency keys backed by database unique constraints.

## 2. Core tables

### Content and taxonomy

- `skills`: code, name, section, description, parent, active/version.
- `question_versions`: question ID, version, section, modality, target CEFR, difficulty 1–5, response type, scoring rule, quality status, answer key ref.
- `question_skill_weights`: question version + skill + weight (sum to 1).
- `stimulus_versions`: audio/document/media metadata, duration, transcript ref.
- `question_group_versions`: bundle/KEEP_TOGETHER/MAY_SPLIT/gap-set metadata.
- `rubrics`, `rubric_criteria`, `rubric_criterion_skill_weights`.
- `activities`, `activity_blueprint_versions`.

### Attempts and results

- `activity_attempts`: learner, activity, blueprint version, status, mode, start/submit timestamps, idempotency key.
- `attempt_sections`: section, timing, raw result, completion state, behavior metrics.
- `attempt_items`: pinned question version, order, stimulus, exposure index, presented timestamp.
- `question_responses`: selected response, server correctness, points, response state, duration, hint flag.
- `productive_submissions`: prompt/task version, text/audio/transcript refs, word count, duration, status.
- `evaluations`: submission, evaluator/model version, rubric version, confidence, status, supersedes ID, finalized timestamp.
- `criterion_results`: evaluation criterion, raw rating, normalized score, confidence, observed state, feedback.

### Billing and session

- `simulation_runs` / `exam_sessions`: mode, timing profile, status, selected sections, active part, timestamps, reservation ref, hard deadline.
- `simulation_parts`: kind, position, status, phase, deadlines, phase state.
- `exam_timeline_events`: run/part/phase audit.
- `product_entitlements`, `learning_usage`, reservation/ledger records and diagnostic entitlement records.

### Progress and engagement

- `evidence_events`: parent source event, learner, source type/id/version, event key, policy version, created timestamp, status.
- `evidence_contributions`: parent event, skill, CEFR level, skill weight, final weight, outcome/performance, stimulus/prompt ID, activation state.
- `skill_progress`: learner + skill + CEFR unique key; alpha/beta/effective evidence, diversity counters, mastery band, evidence state, last practice, algorithm version.
- `diagnostic_snapshots`: immutable CE/CO baseline.
- `section_readiness_snapshots`: learner + section/task, index, state, components, coverage, confidence, version.
- `recommendation_decisions`: candidates, selected activity, score, reason codes, input profile snapshot, rule version.
- `xp_transactions`, `achievement_definitions`, `learner_achievements`, `missions`, `mission_steps`.

## 3. Evidence event granularity

Canonical model:

- One parent `EvidenceEvent` per objective response or finalized productive submission/evaluation source.
- One `EvidenceContribution` per mapped skill/criterion.
- A parent event may have multiple contributions; contributions sum to the event's apportioned skill evidence.

Use stable keys:

- Objective: `attempt_item_id + evidence_policy_version`.
- Productive: `final_evaluation_id + rubric_version + evidence_policy_version`.

Human override must supersede/retract prior AI contributions, not add a second independent performance.

## 4. Event catalog

- `AttemptStarted`
- `ResponseSaved`
- `AttemptFinalized`
- `EvaluationFinalized`
- `EvidenceCreated`
- `EvidenceSuperseded` / `EvidenceVoided`
- `SkillProgressUpdated`
- `SectionReadinessUpdated`
- `RecommendationCreated`
- `XPAwarded`
- `MissionStepCompleted`
- `AchievementAwarded`
- `ExamPartActivated`, `ExamPartExpired`, `ExamPartSubmitted`, `ExamSessionClosed`

## 5. Transactional outbox

In the same DB transaction as attempt finalization, write `AttemptFinalized` to an outbox table. Worker consumes at-least-once and idempotently creates evidence/projections/XP. Do not publish events before the source transaction commits.

## 6. Projection rebuild

`SkillProgress`, section readiness, recommendation and dashboard profile are projections. Store algorithm/policy version and source event sequence. For a policy change:

1. create new algorithm version;
2. shadow-rebuild from immutable events;
3. compare old/new outputs;
4. approve migration;
5. atomically publish new projection version;
6. preserve prior projection snapshot for audit.

## 7. Constraints

- CEFR enum A1–C2.
- Difficulty integer 1–5.
- Question/rubric weights >0 and sum to 1 at publish time.
- Unique attempt-item response unless revisions are explicitly supported and versioned.
- Unique evidence source key; unique contribution per parent+skill+source mapping.
- Unique XP idempotency key.
- Unique learner+skill+level projection.
- No active session transition without row lock/state validation.
- UTC timestamps; learner timezone separately stored.
