# 07 — EE/EO Productive-Skill Evaluation

**Status:** Draft for implementation  
**Scope:** Writing practice, speaking practice, productive evidence and task-level readiness.

## 1. Product rule

There is no starting EE/EO diagnostic. Students can practise immediately. The first usable evaluation creates a provisional estimate; repeated varied samples establish stronger evidence. AI practice assessment is not the official TEF double-human evaluation.

## 2. Task components

| Section | Component | Communicative objective |
|---|---|---|
| EE | A | Continue an article (minimum 80 words, 25 minutes in official profile) |
| EE | B | Express and justify a point of view (minimum 200 words, 35 minutes) |
| EO | A | Obtain information through interaction (5 minutes) |
| EO | B | Convince/persuade an interlocutor (10 minutes) |

A single task practice updates only its own component and observed skills. It cannot establish complete section readiness.

## 3. Rubric design

Rubrics are task-specific and versioned. Each criterion has:

- stable criterion code,
- observable descriptor anchors (initial scale 0–4),
- section/task applicability,
- one or more mapped skill codes with weights summing to 1,
- normalized performance mapping,
- evaluator confidence.

### Starter EE criteria

- Task fulfilment and instruction compliance.
- Organization/coherence/cohesion.
- Argument development and justification (especially EE B).
- Vocabulary range and precision.
- Grammar and syntax.
- Spelling and orthography.

### Starter EO criteria

- Task fulfilment and role-play objective.
- Interaction, turn-taking and spontaneous response.
- Question formulation/information seeking (EO A).
- Argumentation and response to objections (EO B).
- Vocabulary.
- Grammar and syntax.
- Fluency/coherence.
- Pronunciation/intelligibility (audio required).

These are internal pedagogical criteria, not a claim to reproduce proprietary official TEF weights.

## 4. Evaluator pipeline

```text
SUBMITTED
 -> QUEUED
 -> PROCESSING
 -> EVALUATED
 -> (optional HUMAN_REVIEW)
 -> FINALIZED
```

Store `evaluator_type`, `evaluator_version`, `rubric_version`, prompt version, model version, confidence, criterion results and feedback. A failed evaluation does not silently mark the practice complete or consume a second writing correction.

## 5. EE processing

1. Save exact submitted text and task version.
2. Count words with a documented language-aware rule; preserve the count shown to student.
3. Evaluate task compliance and criterion descriptors.
4. Produce criterion-level scores, normalized performance, skill mappings and confidence.
5. Generate feedback: strengths, priority improvements and a next action.
6. Finalize one evaluation version and emit `EvaluationFinalized`.

Do not require a fixed number of arguments unless the selected practice prompt explicitly does so. The official EE-B task is to express and justify a point of view; it is not obligatorily a newspaper letter with a prescribed number of arguments.

## 6. EO processing

1. Obtain explicit recording consent and start WebRTC session.
2. Record audio and capture turns with speaker identity.
3. Separate learner speech from AI/instructor speech.
4. Transcribe for lexical/grammatical analysis.
5. Analyze actual audio for pronunciation, fluency, intelligibility and prosody.
6. Evaluate task objective, interaction and criteria actually observed.
7. Store audio reference, transcript reference, timestamps, evaluator version and confidence.
8. Finalize one evaluation version and emit `EvaluationFinalized`.

Transcript-only output must never claim to score pronunciation or acoustic fluency.

## 7. Evidence formula

For each criterion:

```text
normalized_performance = rating / 4.0
weight = source_factor * evaluator_confidence
       * criterion_skill_weight * exposure_factor
S += weight * normalized_performance
F += weight * (1 - normalized_performance)
```

AI practice source factor = 0.60; human-reviewed = 0.95. These are pilot defaults. The rating/4 normalization assumes equal interval spacing across an ordinal rubric; validate it against human-reviewed samples.

## 8. Evaluation uniqueness and human override

A single submission must not create two independent mastery observations when AI is later replaced by human review.

Required lifecycle:

1. AI evaluation finalized; AI evidence contribution activated.
2. Human review creates a new immutable evaluation record with `supersedes_evaluation_id`.
3. In one transaction, mark AI contribution `SUPERSEDED` (or append a retraction event) and activate human contribution.
4. Projection rebuild replaces AI contribution rather than adding human and AI as separate samples.
5. Preserve both records, reviewer, timestamp and reason.

A repeated AI run over identical content is a new technical evaluation record only if needed for audit; it is not a new independent student performance. It must not add evidence again.

## 9. Evidence gates

- `NOT_ASSESSED`: no finalized usable criterion evidence.
- `PROVISIONAL`: one or more finalized submissions with usable coverage.
- `ESTABLISHED`: initially at least 3 finalized submissions across at least 2 distinct prompts/task variants, adequate rubric coverage and sufficient evaluator confidence.
- `NEEDS_REVIEW`: conflict, low confidence, technical issue, suspected evaluator drift or human-review trigger.

For complete EE/EO readiness, apply gates independently to A and B. MVP recommendation gate should require at least two usable samples per component across distinct prompts, plus required overall minimum and at least one timed/TEF-like task when claiming exam readiness. Exact gates are configurable and must be validated.

## 10. Task-level readiness output

Store separate readiness for `EE_A`, `EE_B`, `EO_A`, `EO_B`. Complete EE/EO section readiness is available only when both task components satisfy their gates. A strong A result cannot compensate for absent B evidence.

## 11. Privacy and retention

Store private audio/text with access control, short-lived media URLs, retention period and deletion/export policy. Do not use learner submissions for model training without consent/policy basis. Restrict staff access and audit downloads/reviews.
