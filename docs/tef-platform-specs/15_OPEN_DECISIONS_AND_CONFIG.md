# 15 — Open Decisions, Policy Defaults and Sign-Off Register

**Status:** Living decision register  
**Rule:** A decision marked OPEN blocks its dependent production feature. Do not silently select different values in code and documents.

## 1. Selected defaults already encoded in the specs

| Area | Default | Status |
|---|---|---|
| Starting diagnostic | One-time free CE/CO-only baseline; no EE/EO inference | Proposed DECIDED; product sign-off |
| Free exercises | 15 lifetime; retire conflicting 10/day flag | Proposed DECIDED; product sign-off |
| CE/CO raw points | 1 correct, 0 incorrect/unanswered | DECIDED |
| Mastery prior | Beta(1,1); no evidence remains NOT_ASSESSED | DECIDED MVP |
| Difficulty as evidence multiplier | Not used | DECIDED |
| Source factors | Diagnostic .45, drill .75, variable .90, partial/full 1.0, AI productive .60, human .95 | MVP DEFAULT |
| Exposure factors | 1st 1.0, 2nd .20, repeats within 30 days .05 | MVP DEFAULT |
| Mastery bands | <.50, .50–.65, .65–.80, .80–.90, ≥.90 | MVP DEFAULT; evidence gate also required |
| Mastered gate | ≥.90 plus evidence/contexts/diversity | MVP DEFAULT |
| Readiness weights | CE/CO .75/.15/.10; EE/EO .75/.15/.10 without overlap | MVP DEFAULT |
| CO budget | ≤2,400,000 ms | DECIDED |
| Official EO prep | None | DECIDED |
| Full exam | 175 active minutes | DECIDED |

## 2. Open product/finance decisions

1. Confirm allowance quantities/prices for each plan and whether 10-question tests consuming one full CE/CO credit is commercially acceptable.
2. Confirm diagnostic retake policy after successful completion (paid credit, admin grant, or cooldown-based retake).
3. Confirm treatment of voluntary abandonment after a full-exam start and exact platform-failure restoration authority.
4. Confirm exact billable oral second definition, reconnect exclusion and customer cap.
5. Confirm whether full-exam included AI evaluation costs are sustainable for VIP plan quantities.

## 3. Open assessment/content decisions

1. Confirm the exact catalog/data-standard version used for the locked official section profiles.
2. Confirm official blueprint content distributions and who can approve a new version.
3. Confirm exact task/prompt pool size and exposure policy for EE/EO.
4. Confirm whether multi-skill question mappings are allowed up to 3 skills or reduced to 1–2 for more reliable attribution.
5. Confirm item-quality factor adjustment and item retirement thresholds.

## 4. Open progress/model validation decisions

1. Confirm minimum evidence gates for PROVISIONAL/ESTABLISHED and the mastery bands after pilot data. Recommended starting provisional gate: effective evidence ≥3, ≥3 distinct objective item versions (or ≥2 productive prompts), ≥2 attempts.
2. Confirm shared-stimulus cap and per-attempt evidence cap (initial 3.0).
3. Confirm whether section-level current CEFR estimate is out of MVP. Recommendation: yes; keep diagnostic baseline + skill profile + readiness until a validated aggregation method exists.
4. Confirm how productive rubric levels are calibrated against human reviewers.
5. Confirm minimum samples per EE/EO task component (initial recommendation: ≥2 samples per A/B across distinct prompts for section readiness; section estimate remains provisional until broader coverage).
6. Confirm human override semantics: AI contribution is retracted/superseded and human contribution activated, with original records retained.

## 5. Open timing/session decisions

1. Confirm transition/recovery allowance used to compute `session_hard_deadline_at`.
2. Confirm whether platform-specific EO preparation remains in any practice profile; it must not be part of official 15-minute EO timing.
3. Confirm whether a reconnect can resume a run through its hard deadline and how long active reservation is held.
4. Confirm single-play audio implementation boundary: one-use playback authorization/no replay endpoint is enforceable; out-of-band recording cannot be prevented absolutely.

## 6. Open engineering decisions

1. Choose canonical route conventions in the existing API; recommended one canonical `POST /simulations/start` orchestrator and one `ExamSessionService` for lifecycle. No duplicated state machine.
2. Confirm PostgreSQL outbox implementation and event retention policy.
3. Confirm audio/text retention, consent and deletion policy.
4. Confirm staging/rollback plan for `mock_tests` migration, especially records with unknown historical composition.
5. Confirm whether existing profile/readiness models can be shadow-migrated or need a compatibility layer.

## 7. Decision record template

For every OPEN item, record:

- ID and title;
- decision owner;
- selected option;
- reason/trade-off;
- affected documents/schema/API;
- migration impact;
- tests/acceptance criteria;
- date/version.

## 8. Promotion criteria

The documentation set may be marked `APPROVED FOR IMPLEMENTATION` only when:

- all P0 items are DECIDED;
- all decisions affecting billing, official timing, evidence correctness, session ownership and full-exam eligibility are signed;
- formulas are consistent across documents;
- acceptance tests exist for every critical rule;
- no document says “resolved” while listing the same item as OPEN.

## 9. Partner briefing interpretation

The 25 December 2026 briefing (pp. 13, 15–16) confirms the intended learner journey and describes proposals for discussion. It does not sign the decisions above. Under §2 item 1, record the allowance period, reset anchor and Free-account handling alongside quantities and short-test pricing. Under §6 item 3 include progress history and authorized export in the retention review. Apply §7 before production activation.

## 10. Step 02 decision register for baseline repair and metadata

**26 December 2026 · revision 1** · [Step 03](../tef_agent_implementation_prompts/03_FIX_BASELINE_AND_TEST_HARNESS.md) and [Step 04](../tef_agent_implementation_prompts/04_TAXONOMY_AND_VERSIONED_METADATA.md) only. The [map](audit/IMPLEMENTATION_MAP.md) and [baseline](audit/VERIFICATION_LOG.md) include local edits. DECIDED rows restate existing rules. MVP DEFAULT values remain configurable. Compatibility proposals confer no product approval.

| ID | Decision | Status | Owner | Dependent step and impact |
|---|---|---|---|---|
| B01 | Preserve server-owned attempts, deadlines, ownership and one result per attempt under [repository rules](../../AGENTS.md) and [12 §§1, 5, 7](12_DATA_MODEL_AND_EVENTS.md). | DECIDED | Assessments backend | 03 · Submit, expiry and retry must agree on the committed result. |
| B02 | Finalization and its durable work record share a transaction. Workers consume only committed work ([12 §5](12_DATA_MODEL_AND_EVENTS.md)). | DECIDED | Assessments and learning backend | 03 · Rollback must cover both the score and required completion. |
| B03 | Which PostgreSQL outbox implementation and retention policy should carry finalization events (§6.2)? | OPEN | Backend lead and data governance | 03 · Test rollback and retry on the current path. Defer queue replacement and historical replay. |
| M01 | New evidence-eligible questions require versioned identity, a valid CEFR target, integer difficulty 1–5 and positive weights totaling one per question ([12 §§2, 7](12_DATA_MODEL_AND_EVENTS.md), [05 §6](05_SCORING_AND_FORMULAS.md)). | DECIDED | Content and assessments backend | 04 · Validate the complete frozen revision before eligibility. |
| M02 | Limit mappings to two or allow three skills per question (§3.4)? | OPEN | Assessment product and content lead | 04 · Preserve old limits and mappings. Once signed, test the new maximum and one above it. |
| M03 | Pin published dependencies. Keep flexible tests separate from locked simulation blueprints ([01 §§5–6](01_ASSESSMENT_SYSTEM.md), [04 §§2–3](04_LOFT_FORM_ASSEMBLY.md)). | DECIDED | Content backend | 04 · Revisions referenced by a delivery must survive later edits. |
| M04 | TEF-style CE/CO single choice awards 1 for correct, 0 for wrong or unanswered. Metadata never changes raw marks ([05 §2](05_SCORING_AND_FORMULAS.md)). | DECIDED | Assessment scoring | 03–04 · Preserve generic points. Difficulty never multiplies evidence. |
| M05 | Existing source and repeat factors follow [05 §4](05_SCORING_AND_FORMULAS.md) and §1 above. | MVP DEFAULT | Learning model owner | 03 · Use versioned fixtures only with known source and exposure. Never infer first exposure or a drill from missing metadata. |

**Decision boundary.** No product choice is required to repair the baseline or validate and freeze metadata. B03 keeps the existing worker and retention settings. Leave M02 unset in the versioned publication policy. Validate structure separately and withhold any eligibility that requires a signed cap. Neither OPEN item selects an option or authorizes data migration.

### 10.1 Step 03 · Attempt finalization

Domain paths below start at `apps/api/app/modules/`. Keep FastAPI, the existing `/api/v1/` URLs and Pydantic response types. PostgreSQL owns business state. Redis and client clocks cannot determine the result.

| Boundary | Owner and invariant |
|---|---|
| Start and answer | `assessments/service.py:AssessmentService` owns `Attempt.id`, `started_at`, `expires_at` and `AttemptStatus` values `created`, `started`, `submitted`, `expired`, `abandoned`. Check ownership and the stored UTC deadline under the attempt lock. `AttemptAnswer` is unique by `(attempt_id, question_id)`. Saving, refreshing or rejecting a late answer earns no evidence. |
| Finalize | Explicit submit and expiry discovered via state, results or answer handling must use the same finalizer. Lock and re-read, grade the pinned inputs through `assessments/scoring.py:ScoringEngine`, and persist one `AttemptScore` per attempt. Preserve eligibility checks and deadlines on failure. |
| Record completion | For a registered, eligible completion, `learning/journey_service.py:JourneyService.complete` owns `LearningCompletion` keyed by `(user_id, source_type, source_id)`. Use `assessment` or `diagnostic` and the attempt UUID. Guest attribution waits for an authorized claim. An incomplete diagnostic cannot establish placement. |
| Retry and failure | Commit the terminal result and required writes together or roll them back together. Propagate failures to the transaction owner in `apps/api/app/core/database.py:get_db`. A catch-and-log path after a score flush can commit partial state. Duplicate submits return the same result without a second completion. Flag historical gaps for reconciliation without auto-replaying, regrading or charging. |

**Event boundary.** `AttemptFinalized` belongs in the [12 §5](12_DATA_MODEL_AND_EVENTS.md) outbox, keyed to a finalized attempt. Today’s `LearningCompletion` feeds `learning/journey_projection.py` and lacks the complete event contract. Publication and answer saves do not emit `EvidenceCreated`. These two steps introduce no new consumers or routes.

**Existing evidence fixtures.** Local 0074 uses `learning/evidence_contracts.py` and `learning/evidence_models.py`. Bind `policy_snapshot` as typed JSON. Read optional `stimulus_id` from the parent event. Keep `policy_version` (`glps-evidence-v1` in current fixtures) independent of content versions. Preserve `event_key = <attempt_item_id>:<policy_version>` and child uniqueness `(event_id, skill_code, cefr_level)`. On retry compare the parent and complete mapping set before accepting a duplicate. Require a stable delivered item identity even for omissions. An answer UUID, mutable question ID or guessed B2 target cannot supply missing provenance. Do not activate unverified evidence.

### 10.2 Step 04 · Versioned metadata

| Concept | Canonical representation and source |
|---|---|
| Section and task | Map `reading → CE`, `listening → CO`, `writing → EE`, `speaking → EO`. `AssessmentType.MIXED` (`mixed`) applies to assessments only. `assessments/tef_sections.py:TefSection` is the editorial category `CE1`–`CE5` or `CO1`–`CO4`, consistent with modality. Preserve `section_a` / `section_b` for writing and speaking, corresponding to `EE_A`, `EE_B`, `EO_A`, `EO_B`. One task remains practice. |
| Question | `admin/models.py:QuestionVersion.id` identifies the revision. `(question_id, version)` is unique, with positive integer `version`. Use `snapshot_payload` from `assessments/question_serializer.py:to_frozen_snapshot`. Keep `snapshot_schema_version` distinct from content revision and scoring/evidence policy versions. Freeze `target_cefr` (`CEFRLevel` A1–C2), `difficulty`, `response_type` (`QuestionResponseType`), task identity, modality, applicable section, mappings and private scoring data. |
| Taxonomy | Resolve each `skill_tags[].skill_id` against `Skill.id`. Freeze its `skill_code` from `Skill.code`, `taxonomy_version_id`, weight, role and relevant context. Resolve distinct active, compatible targets from one release at publication. A code is scoped to its release. Preserve historical meaning after retirement. |
| Dependencies | Reuse `assessments/bank_models.py` StimulusVersion and QuestionGroupVersion for linked revisions, `admin/models.py` WritingTaskVersion and `speaking/models.py` SpeakingRevision of kind `scenario` for productive prompts. Preserve component, target and referenced rubric revision where applicable. Criterion mappings belong to the rubric. A prompt alone creates no evidence. |
| Delivery | Pin `Attempt.assessment_version_id` where applicable. Copy the fixed `AssessmentSectionQuestion.question_version_id` or adaptive `AttemptDeliveredItem.selection_meta.question_version_id` into `AttemptAnswer.question_version_id`. Verify the revision belongs to that question. Historical reads use the pinned revision. Missing or contradictory pins exclude new evidence eligibility until reviewed. |

**Weight compatibility.** `admin/tagging_service.py` accepts legacy totals per dimension (tolerance 0.01). `admin/diagnostic_tagging.py` uses `question_diagnostic_v1`, a whole-question total (0.001), up to five targets and one direct primary. Preserve those authoring rules and the distinction between DIRECT and SUPPORTING. For new evidence eligibility apply `assessments/published_metadata.py:WEIGHT_TOLERANCE` (1e-6) to the whole question. Require at least one resolved mapping and finite weights in `(0, 1]`. Reject mixed models, duplicates and invalid totals. Never silently rescale. Two legacy dimensions of 1.0 each remain readable and need editorial review before reuse. A 0.7/0.3 pair passes the numeric check.

**Publication.** Reuse `admin/question_lifecycle_service.py`, `admin/question_versioning.py` and `assessments/publication_views.py:freeze_sections`. The legacy path permits in-place edits before assignment (`apps/api/tests/test_question_lifecycle.py`). Distinguish new snapshots by schema version, freeze them at publication and fork corrections. Protect all existing pins. Validate single, bulk and inline publication before committing the affected revision. Record actor, revision and outcome. Preserve private answer keys in server snapshots and omit them from candidate responses.

**Migration.** Inventory legacy gaps first. Backfill only provable references from immutable records. Leave ambiguous rows readable on their prior path and report missing fields. Use additive, forward Alembic revisions if schema changes are needed. Keep old readers during rollout and roll back by switching readers while retaining new history. Downgrading local 0074 drops evidence and is unsuitable for populated rollback. Metadata alone cannot confer official-format eligibility or assign EE/EO estimates. [06 §3](06_GLOBAL_PROGRESS_AND_MASTERY.md) keeps initial placement CE/CO-only and EE/EO `NOT_ASSESSED`.

### 10.3 Errors and proposed order

Retain the `apps/api/app/core/exceptions.py` envelope `error.{code,message,request_id,details?}`. Return actionable field paths and reasons to authorized editors without raw payloads, answers or secrets.

| Condition | Existing behavior to retain or boundary to enforce |
|---|---|
| Attempt missing, wrong owner or expired | 404 `ATTEMPT_NOT_FOUND`, 403 `FORBIDDEN_RESOURCE`, 400 `ATTEMPT_EXPIRED` on answer writes and 409 on navigation. |
| Editorial section | `admin/service.py` requires a supplied or inferable `tef_section` on question creation. Missing gives 422 `TEF_SECTION_REQUIRED`, incompatible modality gives 422 `TEF_SECTION_MODALITY`. A parent assessment section UUID cannot replace the category. |
| Invalid metadata | 422 `PUBLISHED_METADATA_INVALID` with `details.issues` at the validator. Preserve `QUESTION_VALIDATION_FAILED` and `PUBLISHING_VALIDATION_FAILED` wrappers and legacy tag errors. |
| Concurrent edit or pinned question | 409 `CONCURRENT_MODIFICATION_CONFLICT` or `DELIVERED_QUESTION_IMMUTABLE`. Reload or fork respectively. |
| Conflicting evidence or unsigned policy | Internal 409 `EVIDENCE_DUPLICATE_CONFLICT` or 422 `EVIDENCE_POLICY_UNSIGNED`. Never silently accept a changed payload or invent a policy. Unexpected persistence failures roll back and use sanitized 500 `INTERNAL_SERVER_ERROR`. |

1. **03 · Reproduce first.** Address Windows `fcntl` collection while retaining Unix locking guarantees. Keep the passing Python 3.14 portable-scoring regression. Supply valid categories in the two canonical tagging fixtures that fail before reaching tag assertions. Retain missing-section coverage. Isolate the frontend CE1 selection failure and Redis-dependent fixtures.
2. **03 · Verify the current submission path.** Cover the shadowed `uuid`, typed persistence and parent/child fields through the real writer. Exercise normal submit, expiry, concurrent retry, guest claim and forced rollback on SQLite and disposable PostgreSQL. Check the score and completion in a fresh transaction.
3. **04 · Inventory, validate, then freeze.** Extend existing versions. Test valid, malformed, multi-skill and legacy inputs, stale edits, unchanged historical reads and raw marks, candidate redaction and any migration's upgrade and rollback. Keep flexible configurations separate from locked profiles. Stop before assembly or progress implementation.
