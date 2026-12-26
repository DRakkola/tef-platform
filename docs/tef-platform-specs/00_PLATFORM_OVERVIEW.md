# 00 — TEF Platform System Overview

**Status:** Draft architecture baseline  
**Scope:** Assessment delivery + Global Learner Progress System (GLPS)  
**Target stack:** Django REST Framework / PostgreSQL / Celery / Redis / React (adapt route conventions to the existing repository).

## 1. Product objective

Build one learner journey that combines assessment delivery, focused learning, TEF simulations, productive-skill practice, evidence-based progress, recommendations, and lightweight gamification.

The system must answer:

1. What has the learner demonstrated for each skill and CEFR target level?
2. How strong and diverse is the evidence supporting that estimate?
3. Can the learner perform a complete TEF section under its timing and task conditions?
4. What activity is most useful next?
5. How can progress be rewarded without confusing XP with proficiency?

## 2. Learning activities in scope

| Activity | Purpose | Evidence role |
|---|---|---|
| Starting diagnostic | Initial placement | CE/CO baseline only |
| CE/CO skill drills | Train one or a small set of skills | Focused mastery evidence |
| Variable tests | Flexible question count, level/difficulty mix | Transfer and checkpoint evidence |
| Partial TEF simulation | One or more complete official sections | Section readiness evidence |
| Full TEF simulation | All four complete sections | Integrated examination readiness |
| EE practice | Writing task(s), guided or exam-like | Rubric-based EE evidence |
| EO practice | Speaking role-play/conversation | Audio/transcript/rubric-based EO evidence |

An individual EE or EO task (A only or B only) is task practice, not a complete TEF section simulation. A complete EE section contains A+B; a complete EO section contains A+B.

## 3. Core architecture

```text
                    Activity / Exam Delivery
                             |
                 Attempt + Response + Submission
                             |
                   Scoring / Evaluation Layer
                             |
                    Immutable Evidence Events
                             |
           +-----------------+------------------+
           |                 |                  |
      Mastery Engine    Readiness Engine   Engagement Ledger
           |                 |                  |
           +-----------------+------------------+
                             |
                    Recommendation Engine
                             |
                    Student Progress UI
```

### 3.1 Five independent result domains

| Domain | Answers | Examples |
|---|---|---|
| Attempt score | How did this activity go? | 8/10 on a test |
| TEF-style raw result | How many objective exam items were correct? | 29/40 CO |
| Skill mastery | What evidence exists for one skill at one CEFR level? | B2 inference mastery estimate |
| Section readiness | Can the learner perform that section under exam conditions? | CO `APPROACHING_TARGET` |
| Engagement | What learning activity has the learner completed? | XP, streak, mission |

Never average these five domains into one global percentage.

## 4. Diagnostic and proficiency model

- The initial diagnostic contains CE and CO only.
- It creates immutable `diagnostic_baseline_level` snapshots for CE and CO.
- EE and EO begin as `NOT_ASSESSED` and become provisional/established through evaluated practice.
- Do not infer EE or EO from CE/CO.
- Skill mastery is maintained per `(learner, skill_code, CEFR_level)`.
- Current section-level CEFR estimation is a separate derived result. MVP must not average skill percentages to create it. Keep the CE/CO diagnostic baseline immutable; expose task/skill estimates for EE/EO until a validated section-level mapping is approved.

## 5. Assessment classification

| Student activity | Classification |
|---|---|
| Flexible 10–30 question practice | `TEST` |
| 40 CE questions under approved CE timing | Partial TEF simulation |
| 40 CO questions under approved CO timing | Partial TEF simulation |
| EE A+B | Complete EE simulation |
| EO A+B | Complete EO simulation |
| EE A only / EE B only | EE task practice |
| EO A only / EO B only | EO task practice |
| All four complete sections | Full TEF simulation |

Only complete sections can be represented as partial TEF simulations. Custom timing, relaxed blueprint, or incomplete section content must be labeled as a test/practice adaptation.

## 6. Key system boundaries

- **Assessment service:** activity definitions, question selection, attempt creation, response capture, raw scoring.
- **Exam session service:** sequencing, deadlines, phase transitions, timer reconciliation, session audit.
- **LOFT assembler:** selects eligible question/stimulus bundles against a frozen blueprint.
- **Billing/access service:** quotes, reserves, consumes, releases and reconciles entitlements.
- **Evaluation service:** EE/EO rubric evaluation, AI/human provenance and override lifecycle.
- **Evidence service:** converts finalized observations into immutable events and per-skill contributions.
- **Mastery projection:** current per-skill/per-level evidence and status.
- **Readiness service:** independent section and task readiness.
- **Recommendation service:** eligibility, candidate ranking and reason codes.
- **Gamification service:** XP ledger, streaks, missions and achievements.

## 7. Cross-system dependencies

```text
Skill taxonomy + metadata (G0)
           |
Objective scoring + evidence events (G1)
           |
Mastery projection (G2)
       /       \
EE/EO eval     CE/CO readiness foundation
  (G3)             (G4)
       \           /
    Full readiness + recommendations
                  |
          Gamification + UI
                  |
       Integration / rollout
```

Assessment delivery has its own dependency chain: billing contract and migration → template/LOFT assembly → session state machine and timing → student flows → CO scheduler / progression UI / admin readiness.

## 8. Official-format boundaries

- CE: 40 single-choice items, 60 minutes, free navigation.
- CO: 40 single-choice items, 40 minutes, forward-only sequential audio activities, one automatic play, no replay.
- EE: A 25 minutes, minimum 80 words; B 35 minutes, minimum 200 words.
- EO: A 5 minutes; B 10 minutes; no preparation interval in the official 15-minute profile.
- Full active examination time: 175 minutes. Administrative transition overhead is not part of the active section clocks.
- Official /699 calibration is not reproduced by a simple raw percentage. The platform shows raw scores and clearly labelled estimates only unless a separately validated/authorized conversion is introduced.

Any optional 60-second EO preparation step must live in a distinct practice timing profile and must not be described as official timing.

## 9. Release principles

1. Immutable source events; rebuildable projections.
2. Server-authoritative timers, answers, scoring, entitlements, and session state.
3. Version every question, stimulus, rubric, blueprint, algorithm and policy.
4. Use idempotent APIs and transactional outbox processing.
5. Block an impossible form before consuming credits.
6. Preserve a manual override path for students to start simulations early, but label the result as a diagnostic/checkpoint when readiness gates are not met.
7. Do not claim psychometric equivalence, official TEF score, or official assessment where the platform has not validated it.

## 10. Learner journey acceptance criteria

The learning cycle in the partner briefing (pp. 2–5, 16) describes available paths. A new learner can start eligible writing or speaking practice before taking the diagnostic. A learner can move from a specific skill to a mixed transfer test and then to a complete section. The catalogue and results use the same activity names, including when a learner starts early. A short mixed test stays a test.

Every completed activity provides practice feedback, independent evidence, or both. Show the learner what was observed, what changed against comparable previous work, what remains uncertain and one useful next action. If a comparison is unavailable, say so. Keep the first CE/CO placement separate. An early simulation may supply later checkpoint evidence without retroactively certifying readiness at start. See 06 §12, 09 §11 and 13 §10.
