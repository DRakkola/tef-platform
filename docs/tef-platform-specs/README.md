# TEF Platform — Modular System Documentation

**Documentation set version:** 1.0  
**Purpose:** Replace the previous monolithic planning documents with one overview and focused, implementation-oriented specifications.

## How to use this documentation

Start with the [product vision](PRODUCT_VISION.md) for the learner journey and the purpose of each implementation stage.

This folder is the intended documentation structure for the TEF assessment and Global Learner Progress System. Each document owns a defined domain. Cross-document rules should be referenced, not copied with slightly different wording.

### Document map

| File | Owns | Primary readers |
|---|---|---|
| `00_PLATFORM_OVERVIEW.md` | Product scope, architecture, system boundaries, dependencies | Everyone |
| `01_ASSESSMENT_SYSTEM.md` | Student-facing tests, simulations, classification, assessment lifecycle | Product, backend, frontend |
| `02_ASSESSMENT_IMPLEMENTATION_PLAN.md` | Build phases and existing-code integration for assessments | Engineering |
| `03_TIMING_AND_EXAM_SESSION_ENGINE.md` | Official timing profiles, session state machine, deadlines, CO scheduler | Backend, frontend, QA |
| `04_LOFT_FORM_ASSEMBLY.md` | Template blueprints, candidate bundles, selection, exposure, readiness | Backend, content, QA |
| `05_SCORING_AND_FORMULAS.md` | Raw scoring, evidence formulas, Bayesian update, rubric normalization | Backend, data, QA |
| `06_GLOBAL_PROGRESS_AND_MASTERY.md` | Learner profile, diagnostic baseline, skill-level progress and status | Backend, product, frontend |
| `07_EE_EO_EVALUATION.md` | Writing/speaking rubrics, evaluator lifecycle, productive-skill evidence | AI, backend, content, QA |
| `08_SECTION_READINESS.md` | CE/CO/EE/EO readiness model and task-component gates | Product, backend, data |
| `09_RECOMMENDATION_ENGINE.md` | Next-best-activity selection and eligibility rules | Product, backend, data |
| `10_BILLING_AND_ENTITLEMENTS.md` | Allowances, quote/reservation/settlement, diagnostic entitlement, migration | Backend, product, finance |
| `11_GAMIFICATION.md` | XP, streaks, missions, achievements | Product, backend, frontend |
| `12_DATA_MODEL_AND_EVENTS.md` | Canonical entities, evidence/event model, outbox, idempotency | Backend, data |
| `13_API_AND_FRONTEND_CONTRACTS.md` | REST contracts, screen responsibilities, payloads | Backend, frontend |
| `14_IMPLEMENTATION_ROADMAP_AND_QA.md` | Dependency order, milestones, tests, release gates | Engineering, QA, delivery |
| `15_OPEN_DECISIONS_AND_CONFIG.md` | Explicit decisions, defaults, unresolved sign-offs | Product, engineering leads |

## Authority and conflict resolution

1. **Domain specification owns its rules.** For example, timing rules live in `03_TIMING_AND_EXAM_SESSION_ENGINE.md`; a summary elsewhere must link to them.
2. `00_PLATFORM_OVERVIEW.md` defines the architecture and dependency map. It does not override a domain specification.
3. `15_OPEN_DECISIONS_AND_CONFIG.md` is the only place where an unresolved choice is allowed to remain open. A rule marked `DECIDED` must be implemented exactly as written in its owning domain document.
4. The latest published question, rubric, template, timing, evidence-policy, and scoring-policy versions are immutable once used in an attempt.
5. The prior planning files should be treated as source material, not parallel authoritative specifications. Once this set is accepted, update or archive the old files to avoid two sources of truth.

## Status convention

- **DECIDED** — normative implementation requirement.
- **MVP DEFAULT** — selected initial value; configurable and subject to pilot validation.
- **OPEN** — requires named owner sign-off before dependent implementation.
- **FUTURE** — intentionally outside the first release.

## Product constraints that every document preserves

- The starting diagnostic covers **CE and CO only**. It does not assign EE/EO levels.
- EE/EO estimates emerge progressively from evaluated writing/speaking practice.
- Tests are flexible practice assessments; TEF simulations use approved complete-section profiles.
- One response produces an assessment result and may produce one or more weighted learning-evidence contributions. These are different records.
- CE/CO metadata (CEFR level, difficulty, skill weights) never changes the one-point-correct raw scoring rule for the TEF-style single-choice item.
- Internal mastery, readiness, AI evaluation, XP, and estimated CEFR are not official TEF results.
- The official-format timing profile is 60 min CE, 40 min CO, 25 + 35 min EE, and 5 + 10 min EO: 175 active examination minutes. Any platform-specific preparation must be a separately labelled practice adaptation.
- Blueprint-constrained forms are not described as psychometrically equivalent until calibrated item/form-equating evidence exists.

## Implementation recommendation

Start with metadata/versioning and the attempt/evidence foundations. Do not begin a large scoring/readiness integration while the open contracts in `15_OPEN_DECISIONS_AND_CONFIG.md` remain unsigned.

## Product vision and audit boundary

The 25 December 2026 *TEF Platform Partner Briefing* defines the intended learner experience. Use [the page-by-page alignment review](PRODUCT_VISION.md#briefing-alignment) to trace it to these domain contracts. Version 1.0 remains the audit baseline. The appended learner journey clarifications are draft specifications. They confer no commercial, assessment or release approval. Apply the authority rules above and record decisions in [15](15_OPEN_DECISIONS_AND_CONFIG.md).
