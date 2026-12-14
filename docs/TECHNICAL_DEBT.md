# TEF Platform — Technical Debt Register

Reconciled on 12 December 2026 during documentation cleanup. Entries preserve
engineering work from earlier reports. The evidence column distinguishes source
inspection from findings that still require reproduction. Historical cohort
figures and release approvals provide no current acceptance evidence.

## Current implementation findings

| ID | Area | Finding and evidence | Follow-up |
| --- | --- | --- | --- |
| DEBT-01 | Data integrity | Confirmed source gap. The earlier planned `scripts/validate_data.py` is absent. `apps/api/app/cli/validate_content.py` checks content, with a narrower purpose than the proposed cross-domain integrity audit. | Review current integrity coverage before adding checks for orphaned attempts, impossible transitions, and readiness consistency. |
| DEBT-02 | Readiness | Confirmed implementation has advanced to `v3.0.0-learning-journey` in `readiness_engine.py`, including variance handling. Earlier claims that V2 was still missing are superseded. | Reproduce sparse and contradictory evidence cases against the current engine. Preserve historical calculation versions. |
| DEBT-03 | Recommendations | Confirmed dismissal and feedback endpoints exist in `learning/router.py`. | Verify exclusion windows, stale-item reranking, and resolution of blocking competencies end to end before proposing new endpoints. |
| DEBT-05 | Engagement | Confirmed `students/segmentation_service.py` exists. | Verify segment definitions, notification cooldowns, consent, and operational visibility against current behavior. |
| DEBT-08 | Speaking signaling | Confirmed `speaking/signaling.py` holds connections and rooms in process-local dictionaries. Practice-pool presence also has a Redis implementation and needs separate assessment. | Verify deployment routing and cross-worker room behavior before scaling speaking signaling across processes. |
| DOC-01 | Audio retention | Confirmed the general retention worker deletes old writing draft revisions and redacts audit IPs. It contains no audio-object deletion. Earlier documents gave conflicting 30-day and 90-day audio policies. | Confirm the deployed bucket lifecycle or separate audio cleanup, settle the policy with its owner, and verify object and metadata deletion together. See the privacy data map. |
| DOC-02 | Recovery evidence | Earlier reports asserted successful drills, load limits, encryption settings, and an automated weekly DR workflow. These assertions were removed from current guidance without a fresh deployment rehearsal. | Record the deployed scheduler, backup manifest, encryption-key recovery, measured RPO/RTO, and capacity results using the operations guide. |

## Findings requiring verification

| ID | Area | Preserved concern | Verification required |
| --- | --- | --- | --- |
| DEBT-04 | AI jobs | Earlier reports claimed an implemented submission lock and bounded provider retries. | Trace current job ownership, retry fencing, duplicate corrections, usage records, and billing under timeout/concurrent retry. Do not treat an ephemeral lock alone as durable idempotency. |
| DEBT-06 | Student copy | Earlier reports claimed all unsupported official-score and guaranteed-pass wording was removed. | Review current public, onboarding, assessment, and readiness copy. Keep estimated levels explicit. |
| DEBT-07 | Teacher availability | Sequential availability queries may increase latency as teacher counts grow. | Profile representative rules, exceptions, overrides, and booking concurrency before choosing an optimization. |
| DEBT-09 | Analytics | Earlier dwell-time instrumentation may rely on `beforeunload` and miss mobile sessions. | Inspect current instrumentation and measure delivery before selecting a heartbeat or beacon change. |
| DEBT-10 | Frontend bundle | Earlier vendor-bundle size and mobile timing figures are stale. | Measure the current production bundle and loading behavior before splitting dependencies. |
| DEBT-11 | Migrations | Earlier migration counts and timing figures are stale. | Exercise the current Alembic chain and deployment upgrade path. Preserve existing database histories when considering consolidation. |
| VERIFY-01 | AI quality | Canadian French false positives, repetitive advice, compressed grading bands, mobile STT errors, and embedded student instructions require current review. | Use a versioned human-reviewed sample and the operations guide's AI review procedure. Verify correction provenance and teacher escalation/appeal paths. |
| VERIFY-02 | Practice pool | Earlier reports proposed adaptive tolerance, a wait-time fallback, and scheduled practice hours for off-peak liquidity. | Measure the current queue and acceptance flow. Confirm consent, anonymity, audio-only behavior, and product scope before implementing proposals. |
| VERIFY-03 | Mobile and bookings | Earlier support reports described iOS microphone recovery, hidden prompts, ambiguous save status, and timezone confusion. | Reproduce on supported browsers and verify current timezone display, autosave, and permission recovery. Use the visual QA checklist. |
| VERIFY-04 | Privacy and providers | Provider retention/training terms, processing locations, encryption at rest, export response times, and deletion completion were previously asserted as approved. | Verify deployed providers, contracts, lifecycle settings, access/export workflows, and deletion retries with the privacy owner. |
| VERIFY-05 | Operational safeguards | Earlier reports described AI/upload/practice quotas, cost ceilings, kill switches, WebSocket reconnect limits, and readiness-probe caching. | Read configured limits and exercise failure/recovery paths. Re-measure storage probe fan-out, database connection budgets, and queue saturation. |
| VERIFY-06 | Deferred product work | Earlier launch reports proposed teacher review queues, live speaking/provider integration, booking checkout, persistent notifications, and richer progress/mistake views. | Compare current routes and services with the intended journey before scheduling work. SMS/push, feedback PDF export, and practice scheduling remain proposals requiring review. |

## Working rules

- Confirm a current problem and its user or operational impact before refactoring.
- Reconcile proposed work with existing implementations and the project tracker.
- Preserve existing assessment, correction, and calculation history when changing algorithms.
- Verify fixes through their normal entry points and the applicable existing tests.
- Record current verification results and deployment evidence when retiring an item.

Related guidance is in [operations](OPERATIONS.md),
[privacy](PRIVACY_DATA_MAP.md), the
[product backlog](TECHNICAL_DEBT.md), and the
[visual QA checklist](design-system/VISUAL_QA_CHECKLIST.md).

## Product review

## Implemented capabilities to evaluate

| Topic | Current baseline | Remaining evaluation |
| --- | --- | --- |
| Diagnostic entry | The [reading diagnostic](DIAGNOSTIC_READING_FLOW.md) uses 10–15 adaptive questions, a resume window, an account gate, and a seven-day result cooldown. | Measure completion, time to useful feedback, and handoff into targeted practice. Preserve the reading-only scope and preliminary estimate. |
| Recommendation fatigue | Dismissal and feedback endpoints already exist. | Verify dismissal exclusion, the previously proposed 14-day window, and reranking when fresh evidence resolves a blocker. |
| Sparse-evidence estimates | Readiness uses `v3.0.0-learning-journey` and includes variance handling. | Test contradictory sources, confidence, and sudden level changes. The earlier one-sub-band-per-day damping proposal requires review against current calculation rules. Preserve historical snapshots. |
| Engagement signals | `StudentSegmentationService` exists. | Verify the `on_track`, `needs_reengagement`, `at_risk`, `dormant`, and `new` paths and the proposed 48-hour notification cooldown with opt-outs. |
| Estimated-level wording | The product requires estimated levels and evidence limits. | Review current onboarding, assessment, and readiness copy for unsupported official-score or guaranteed-outcome claims. |
| Data integrity | Content validation is available through `uv run validate-content` from `apps/api`. | Assess coverage of orphaned attempts, answer ownership, state transitions, and readiness consistency before designing a cross-domain validator. Keep any future repair mode explicit and reviewable. |

## Proposals requiring product or engineering review

| Topic | Preserved intent | Evaluation before implementation |
| --- | --- | --- |
| Off-peak practice | Relax matching tolerance progressively, provide an optional asynchronous voice-note fallback after a proposed 90-second wait, or coordinate community practice hours. | Measure current wait/acceptance behavior and confirm consent, abuse controls, anonymity, audio-only delivery, storage, and UI scope. |
| AI retry cost | Fence repeated correction requests and bound timeouts and retries. | Reproduce task timeout and concurrent retry, then verify durable correction/usage/billing idempotency. Earlier lock TTL and timeout suggestions require current provider measurements. |
| Mobile writing and speaking | Keep the prompt, save status, microphone controls, and primary actions usable with the mobile keyboard open. | Verify current responsive layouts and iOS/Android permission and recording recovery using the visual QA checklist. |
| Teacher timezones | Project slots into the student's local timezone and show it explicitly during confirmation. | Check current slot generation, browser timezone handling, daylight-saving boundaries, and booking confirmation before changing the flow. |
| Deferred integrations | Complete any remaining teacher review, live speaking, provider, checkout, persistent notification, progress, or mistake-review gaps. | Inspect current routes and services first. SMS/push, feedback PDF export, and practice scheduling remain proposals requiring product review. |

Use current observations and tests to assign priority and effort in the project
tracker. Preserve server-side timing, historical results, transaction-safe booking,
and anonymous audio practice when implementing accepted work.

## Historical taxonomy findings to reproduce

The earlier taxonomy audit predates clean schema and diagnostic V2 work. Retain
its concerns as reproduction tasks. Each finding needs current source/test
verification before being classified as an open defect. Old severity and observed
implementation are historical context.

| ID | Historical severity | Concern | Earlier source | Database change proposed | Earlier observation |
| --- | --- | --- | --- | --- | --- |
| **F-01** | **P0** | Dangerous Hard Deletes | `apps/api/app/modules/admin/service.py` (`SubSkillService.delete_subskill`) | No | Hard-deleting subskills deletes shadow skills without checking student evidence, causing unhandled 500 DB constraint crashes. |
| **F-02** | **P0** | Usage Aggregation Blindspot | `apps/api/app/modules/admin/taxonomy_service.py` (`batch_get_skill_usage`) | No | Usage count aggregation ignores `subskill_id`, allowing safe-delete checks to permit deletion of actively used leaf competencies. |
| **F-03** | **P0** | Duplicate Taxonomy Sources | `cli/seed.py`, `seed_content_studio.py`, `assessments/seed.py`, `seed_demo.py` | Yes (Data cleanup) | 5 divergent seed pipelines inject conflicting skill codes and dual taxonomies simultaneously into the database. |
| **F-04** | **P0** | Historical Mastery Drift | `apps/api/app/modules/learning/readiness_engine.py` (`recalculate_student_skills`) | No | Global mastery recalculation performs unconstrained scans over all skills without filtering `is_active=True` or `taxonomy_version_id`. |
| **F-05** | **P1** | CEFR Cutoff Discrepancy | `learning/levels.py` vs. `assessments/scoring.py` | No | Contradictory CEFR percentage cutoffs cause identical student scores (e.g., 62%) to be rated B2 in assessments but B1 in profiles. |
| **F-06** | **P1** | Speaking/Celery Arbitrary Selection | `speaking/service.py:299`, `workers/tasks.py:673` | No | Speaking evaluation queries 3 arbitrary skills using `Skill.category == SPEAKING limit 3` without ordering or taxonomy linkage. |
| **F-07** | **P1** | Writing AI String Fallback | `apps/api/app/modules/writing/service.py:1106-1116` | No | AI writing evaluation uses loose regex/string matching (`["writing", "expression_ecrite", "EE"]`) to resolve skills. |
| **F-08** | **P1** | Frontend Hierarchy Truncation | `apps/web/src/features/admin/skills/components/SkillsNavigator.tsx` | No | Hardcoded `hasChildren={false}` and `level={1}` prevents expanding multi-level taxonomy hierarchies beyond 1 child level. |
| **F-09** | **P1** | Legacy 1D Category Dependency | `learning/readiness_engine.py`, `learning/service.py` | No | Core calculations group competencies using legacy 1D `SkillCategory` enum rather than canonical `ExamModality` and `SkillDimension`. |
| **F-10** | **P1** | Disconnected Legacy `sub_skills` Table | `admin/models.py:156` (`SubSkill`), `alembic` | Yes (Drop/deprecate table) | Redundant `sub_skills` table persists with zero incoming foreign keys while shadow-syncing with `Skill.parent_id`. |
| **F-11** | **P2** | Assessment Submission Tag Fallback | `apps/api/app/modules/assessments/service.py:737-752` | No | Ingestion assumes index 0 is primary tag and records deprecated `subskill` string instead of resolving canonical `subskill_id`. |
| **F-12** | **P2** | Recommendation Subskill Blindspot | `apps/api/app/modules/learning/recommendations_v2.py:187-196` | No | Exercise queries only filter `ExerciseSkill.skill_id`, failing to recommend exercises tagged via `subskill_id`. |
| **F-13** | **P2** | Content Studio Tagging UI Missing | `AssessmentEditorPage.tsx`, `ExercisesListPage.tsx` | No | Content authoring interfaces lack controls for selecting `task_type_id` and multi-dimensional canonical skill tags. |
| **F-14** | **P2** | Legacy String Subskill Fallbacks | `apps/api/app/modules/learning/service.py` | No | Mistake tracking methods continue to accept and record unindexed string subskills alongside foreign keys. |
| **F-15** | **P3** | Dead Admin API Routes & Client | `admin/router.py`, `features/admin/api.ts` | No | Obsolete endpoints (`/admin/content/skills`, `/admin/content/subskills`) remain active and exposed to the frontend. |
| **F-16** | **P3** | Readiness Dashboard Missing Dimensions | `apps/web/src/features/readiness` | No | Student readiness UI displays flat skill cards without distinguishing Reasoning vs. Language dimensions or CEFR descriptors. |
| **F-17** | **P3** | Missing Composite Indexes | `question_skill_tags`, `exercise_skills` | Yes (Add indexes) | High-volume item evaluation queries lack composite index on `(skill_id, role)`. |

## Content coverage review

Recount published content by modality, task, CEFR target, and active assessable
leaf before planning expansion. Distinguish missing recordings, unpublished drafts,
missing explanations, unresolved answer keys, and duplicate/low-quality content.
Evaluate current listening authoring backlog from the retained source batch and
its durable jobs. Earlier curriculum counts and capacity targets require fresh
measurement.

## Documentation consolidation checks

On 13 December 2026, the retained data-contract suite passed 62 tests and failed
two existing `ASSET_CHECKSUM` assertions in
`docs/data-standard/tests/test_contract.py`. The bundled reference bank ingestion
and unmeasured-SVG cases reproduce identically from an untouched HEAD export.
Reconcile the example asset bytes and declared checksums in a separate content
fix. This cleanup preserves all schema, validator, test, and asset files.
