# 01 — Assessment System Design

**Status:** Draft for implementation  
**Owner:** Assessment product + backend  
**Companions:** `03_TIMING_AND_EXAM_SESSION_ENGINE.md`, `04_LOFT_FORM_ASSEMBLY.md`, `10_BILLING_AND_ENTITLEMENTS.md`, `13_API_AND_FRONTEND_CONTRACTS.md`.

## 1. Purpose

Define the student-facing assessment catalogue, template model, classification, attempt lifecycle and relationship between ordinary tests, partial TEF simulations and full TEF simulations.

## 2. Student-facing formats

### 2.1 Test

A flexible practice assessment. Admin-defined template with controlled student-visible settings:

- question count (within allowed values/range),
- CEFR target or mixed-level distribution,
- duration or untimed mode,
- selected categories where permitted,
- allowed response/navigation policy for practice.

A test can have relaxed editorial constraints and variable form length. It must not claim official TEF conditions.

### 2.2 Partial TEF simulation

One or more **complete** sections using approved TEF Canada section structure and timing. Allowed sections are CE, CO, EE (A+B), EO (A+B), in any non-empty combination except all four, which routes to a full exam.

### 2.3 Full TEF simulation

All four complete sections in canonical order, with a dedicated `full_exam` entitlement. The run contains six parts: `CE`, `CO`, `EE_A`, `EE_B`, `EO_A`, `EO_B`.

### 2.4 Task practice

EE A, EE B, EO A or EO B individually. These use existing writing/speaking engines and consume applicable task-level AI resources, but are not labelled a partial TEF simulation.

## 3. Classification rules

| Selection | Classification | Access |
|---|---|---|
| CE | Partial TEF simulation | `ce_mock` |
| CO | Partial TEF simulation | `co_mock` |
| CE+CO | Partial TEF simulation | both credits |
| EE A+B | Partial TEF simulation | 2 `ai_writing` or included full-exam resources |
| EO A+B | Partial TEF simulation | up to 15 min oral usage or included full-exam resources |
| EE A or B alone | Task practice | 1 `ai_writing` per selected task |
| EO A or B alone | Task practice | task-specific oral minutes |
| Any combination of 1–3 complete sections | Partial TEF simulation | sum of section resources |
| CE+CO+EE+EO complete | Full TEF simulation | 1 `full_exam` |

Server derives classification. Client cannot select or override it.

## 4. AI dependency

- CE, CO, CE+CO: `ai_independent`.
- Any activity containing EE or EO: `ai_dependent`.
- EE uses writing corrections; EO uses live speaking plus post-session evaluation.

## 5. Template architecture

An `Assessment` is a reusable published template. It does not contain a fixed student-facing question list. An `AssessmentVersion` freezes the template configuration and selected item versions for an attempt.

### 5.1 Template classes

- `TEST_TEMPLATE`: flexible settings and bounded relaxation policy.
- `SIMULATION_SECTION_CONFIG`: approved locked section structure, official timing/navigation/playback profile.
- `FULL_EXAM_CONFIG`: four complete sections, canonical order, dedicated access rule.

### 5.2 Setting policy

Every student-configurable test setting uses:

```json
{
  "default": "B2",
  "allowed_values": ["B1", "B2", "C1"],
  "visible": true
}
```

- Hidden settings are forced to default by the server.
- Visible settings accept only allowed values.
- Difficulty distribution, scoring rules, timing constraints for official simulations and access costs are never client-editable.

### 5.3 Blueprint versioning

Published configuration is immutable. To change a published template, fork a new version, validate, review, and publish it. Existing attempts retain their pinned configuration.

For official-format simulations, structural invariants are locked. Administrators may publish a new reviewed content blueprint only if it continues to satisfy the approved exam profile. If a form departs from that profile, it becomes a custom test.

## 6. Attempt lifecycle

```text
DRAFT/AVAILABLE
   -> QUOTED
   -> RESERVED
   -> ASSEMBLING
   -> IN_PROGRESS
   -> SUBMITTED / EXPIRED / ABANDONED
   -> SCORED
   -> EVIDENCE_PROCESSING
   -> RESULTS_AVAILABLE
```

Assembly failure must not consume credits. An attempt must pin:

- template and blueprint version,
- selected choices,
- assembly algorithm version and seed,
- question/stimulus/task versions and order,
- timing profile and playback events,
- relaxation decisions (tests only),
- scoring policy version and evidence policy version.

## 7. Results contract

Every result has `score_numerator`, `score_denominator`, `scoring_policy_version`, and `completion_state` where relevant. CE/CO reports raw correct/total. EE/EO reports criterion-level feedback and an internal practice assessment. All labels distinguish raw result, estimated proficiency, section readiness and official TEF certification.

## 8. Admin workspace

Tabs:

1. Overview and publication status.
2. Template/configuration.
3. Blueprint coverage and assembly readiness.
4. Versions and review history.
5. Usage/attempt tracking.

Admins do not manually attach/reorder fixed questions in the new template-only flow. Legacy fixed assessments remain read-only for historical attempts.

## 9. Non-negotiable rules

- Never silently relax an official simulation blueprint.
- Never call a single EE/EO task a complete section simulation.
- Never return answer keys to the student client.
- Never change the frozen form after start.
- Never allow a student-supplied classification, score or timing deadline to be authoritative.
