# 02 — Assessment System Implementation Plan

**Status:** Implementation plan; sequence depends on sign-offs in `15_OPEN_DECISIONS_AND_CONFIG.md`.

## Phase 0 — Existing blocking defect

1. Fix `apps/api/app/modules/assessments/bank_scoring.py:34`:
   ```python
   except (KeyError, TypeError):
   ```
2. Add an import and behavior regression test for `score_portable`.
3. Run the existing assessment test suite before structural changes.

## Phase 1 — Access and billing contract

**Depends on:** signed allowance policy and migration plan.

Backend targets include:

- `billing/learning_access.py`: add `ce_mock`, `co_mock`, `full_exam`; update whitelists, aliases, free/trial baselines, packs, wallet, referrals and allowance reporting.
- `billing/entitlements.py`: add feature costs and plan limits.
- `billing/simulation_access.py`: derive consumption from resolved activity classification; quote must bind to blueprint/version/choices.
- `learning/simulations.py`: reserve full-exam marker resources so included writing/oral resources do not debit individual counters.
- update journey, billing, referral, cost and admin APIs.
- add dedicated diagnostic entitlement and migration behavior as defined in `10_BILLING_AND_ENTITLEMENTS.md`.

Frontend targets: usage labels, access panel, simulation builder, pricing page, balance cards and confirmation sheets.

Tests: quota mapping, concurrent reservation, rollback, quote tampering, active reservation migration, idempotent diagnostic use, platform failure restoration.

## Phase 2 — Templates and LOFT assembler

Backend modules under `apps/api/app/modules/assessments/`:

- `template_config.py`: Pydantic `TemplateConfig`, `SettingPolicy`, `SectionBlueprint`, `RelaxationPolicy`, `AssemblyPlan`.
- `assembler.py`: bundle-level LOFT selection.
- `relaxation.py`: fixed editorial-only relaxation ladder for tests.
- `exposure.py`: recent-window and exposure scoring.
- `readiness.py`: pool intersection, coverage and validation report.
- `template_service.py`: versioning, publication, fork and freeze.

Reuse existing `candidate_context.py`, diagnostic candidate-loading utilities, `publication_views.freeze_sections`, serializers, scoring strategies and TEF catalog/data-standard integration.

Frontend: replace fixed question picker with a template workspace, configuration panel, validation/readiness dashboard and read-only legacy versions.

Tests: hard constraints, group/stimulus integrity, enemy items, seeded deterministic assembly, relaxation order, infeasibility, no debit on failure, frozen version integrity.

## Phase T0 — Clock coherence foundation

Align writing and speaking clients with server-offset, monotonic countdown logic (`performance.now()`), visibility/reconnect resync and before-unload warnings. Persist any platform-specific EO practice preparation deadline explicitly. Official EO profile remains no-preparation 5+10 minutes.

## Phase T1 — ExamSession state machine

Extend `SimulationRun`/`SimulationPart` as the session model. Implement:

- `ExamTimingEngine` and strategy interface.
- `ExamSessionService` for canonical order, current part, transitions, finalization, deadlines and timeline audit.
- `ExamTimelineEvent` table.
- row-locking and idempotent transition guards.
- state, sync, submit-part, close and timeline routes.

The existing domain engines remain authoritative for answers/drafts/speaking turns. The session service coordinates them.

## Phase 3 — Student test catalog and quote flow

Can run after Phase 2. Add catalog filters, config retrieval, quote preview, quote-key binding, attempt start and resume. Hidden settings are server-forced; visible settings are validated.

## Phase 4 — Simulation builder and full exam orchestration

Depends on Phase T1 and billing contract. Implement four-section builder, complete-section validation, run creation, one active part at a time, canonical order and composed results. All routes delegate to the same session service.

## Phase T2 — CO sequential scheduler

Depends on Phase 2 + T1. Implement frozen `playback_events`, SOURCE-only exam timing, phase persistence, response locking, auto-advance, one-use playback authorization and failure/recovery handling. CUSTOM tests may use editorial timings/replay/navigation according to their template.

## Phase T3 — Progression UI

Depends on Phase 4 + T1. Implement six-part timeline and single-active-part shell reusing existing CE/CO, writing editor and speaking pages. Refresh must restore server phase without replaying audio or extending time.

## Phase T4 — Regular-test timing configuration and admin readiness

Depends on Phase 2. Admin may configure timing/navigation only for TEST templates. Official section profiles are read-only. Readiness shows SOURCE timing coverage and pool feasibility.

## Phase 5 — Results, QA and documentation

- Unified results with per-section estimates, raw scores and evaluator provenance.
- Bank readiness dashboard.
- Update assessment, billing and design-system docs.
- Validate provider cost/unit economics before enabling high AI-consumption plans.

## Execution graph

```text
P0 defect
  -> P1 access/billing contract + migration
  -> P2 templates + LOFT
       -> T0 clock coherence
       -> T1 ExamSession state machine
            -> P3 catalog/quotes
            -> P4 simulation orchestration
                 -> T2 CO scheduler
                 -> T3 progression UI
       -> T4 test timing/admin readiness
  -> P5 results/integration/release
```

Phase 3 may run in parallel with T0/T1 after Phase 2. T2 requires Phase 2 + T1. T3 requires Phase 4 + T1. T4 requires Phase 2. CO exam-condition simulation must not be enabled before T2 passes its release gate.
