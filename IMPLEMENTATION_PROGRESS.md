# TEF Platform — Implementation Progress Tracker

**Source specification:** `docs/tef-platform-specs/` (copied from `tef_platform_modular_specs.zip`, version 1.0, 18 files)
**Last updated:** 2026-12-26
**Current status:** G0/G1 foundations code-complete; G1 runtime verification (tests, migration apply, lint/type/security gates) NOT executed in the current session — see Section 3 status matrix.
**Active lane:** GLPS G0→G1→G2 foundations (P1/P2/P3/P4/T0–T4 blocked on OPEN sign-offs)

---

## Quick Resume Guide

When picking up this task again:

1. Open this file and read **Section 3 (G1 status matrix)** for per-dimension statuses.
2. Pick the next unchecked item in the active lane (currently **GLPS G0/G1 foundations** in Section 2).
3. Follow the repo rules in `AGENTS.md` (uv for backend, pnpm from `apps/web` for frontend, Alembic only for schema, server-side exam timing, HttpOnly + CSRF cookies for auth).
4. After each meaningful slice: update checkboxes/status here, run relevant quality gates, and add a Session Log row (date, action, next step).

---

## 1. Workspace & Blockers

Workspace confirmed (2026-12-25, `C:\Users\MSI\Documents\tef-platform`):

- [x] **Git repo with application source present:** `apps/api/app/modules/...` and `apps/web/...` exist.
- [x] **Spec files copied into repo:** `docs/tef-platform-specs/` (18 files).
- [x] **Partner brief reviewed:** `C:\Users\MSI\Desktop\TEF_Partner_Briefing.pdf` extracted/read (16 pages) as desired-results reference; not spec authority.
- [x] **P0 "defect" investigated & covered:** `apps/api/app/modules/assessments/bank_scoring.py` uses invalid `except KeyError, TypeError:`. Under the repo's Python 3.14 target (`target-version = "py314"` in pyproject, PEP 758), this syntax is valid and Ruff (py314) canonicalizes to it. Kept py314-canonical code, added import/behavior regression test, and fixed one pre-existing formatting violation in `tests/test_question_tef_sections.py` so `ruff check .` + `ruff format --check .` are clean.

---

## 2. Work completed (summary of lanes)

- **P0:** bank_scoring `except` syntax; regression tests for `score_portable`.
- **G0:** published question metadata validation/audit + raw scoring contracts (CE/CO raw score invariant).
- **G1:** canonical pure evidence contracts (`build_objective_evidence`, `active_contributions`, `project_mastery`) with DB-backed persistence (Alembic 0074 `evidence_events` + `evidence_contributions`), service-side persistence in `process_assessment_submission`, ORM models for the 0074 tables, shadow-only projection rebuild.
- **G2:** pure Beta-Bernoulli mastery projection contracts; production projection persistence still pending (blocked on OPEN decisions).
- **G3/T0–T4:** not started.

---

## 3. G1 Evidence Persistence Status Matrix

Per-dimension statuses for the G1 corrective pass (G1 = objective scoring, evidence events, outbox, shadow projection).

| Check | Status | Evidence / notes |
| --- | --- | --- |
| Code implementation | [x] Implemented | `apps/api/app/modules/learning/service.py` (evidence persistence block in `process_assessment_submission`: per-answer `ObjectiveResponse` → `build_objective_evidence()` → idempotent event insert → event id lookup by `event_key` → contribution inserts), `apps/api/app/modules/learning/evidence_contracts.py`, `apps/api/app/modules/learning/evidence_models.py` (ORM models mirroring Alembic 0074), `apps/api/app/modules/learning/evidence_projection.py` (`rebuild_shadow_mastery_projections`), `apps/api/alembic/versions/0074_evidence_events_and_contributions.py`, imports added in `tests/conftest.py` and `alembic/env.py`. |
| Syntax/lint/type checks | [ ] Not executed in current session | All touched/new Python files parse under Python 3.11 `ast.parse` except `service.py`, which contains the pre-existing py314-only `except ValueError, TypeError:` (valid under the repo `target-version = "py314"`); ruff/format/mypy/bandit NOT run (no uv in environment). |
| Unit/contract tests | [x] Verified earlier (29 contract tests) | `tests/test_glps_evidence_contracts.py` (incl. CE/CO raw score, outcome mapping, exposure/quality fail-closed, idempotency/conflict, Beta projection) reported passing in an earlier session (29 passed); new contract tests added this pass (unsigned spaced-refresh policy does not block ordinary outcomes; explicit prior/posterior assertions) — NOT executed in the current session. |
| Database migration | [ ] Not executed | Alembic 0074 authored; apply to PostgreSQL NOT executed (no Postgres/psycopg2 in environment). Conflict targets use column lists: `ON CONFLICT (event_key) DO NOTHING` and `ON CONFLICT (event_id, skill_code, cefr_level) DO NOTHING`. |
| Integration tests | [ ] Authored, not executed | `apps/api/tests/test_evidence_persistence_integration.py`: idempotent retry (duplicate event/contribution inserts are no-ops), incorrect answer persists negative evidence (`weighted_success=0`, `weighted_failure>0`), unanswered → `behavior_only` with no contributions, shadow rebuild determinism (two rebuilds identical; correct+incorrect → posterior alpha=1.75, beta=1.75, mean=0.5, effective_evidence=1.5), voided contribution → `NOT_ASSESSED` (alpha=1, beta=1, mean=0.5), superseded contribution excluded (only correct remains active), no-evidence rebuild returns `[]`. NOT executed in the current session. |
| Concurrency | [ ] Not executed | DB unique constraints are the intended guard: `uq_evidence_event_key` (events) and `uq_evidence_contrib_key` on `(event_id, skill_code, cefr_level)` (contributions). No concurrency test authored/run. |
| Transaction atomicity | [ ] Not demonstrated | Evidence inserts share the caller's transaction (same session as `process_assessment_submission` finalization); rollback behavior not demonstrated (no DB execution available). |
| Shadow projection | [x] Implemented (shadow-only) | `apps/api/app/modules/learning/evidence_projection.py::rebuild_shadow_mastery_projections(db)`: reads persisted events/contributions via JOIN, builds `EvidenceContribution` models, groups by `(learner_id, skill_code, cefr_level)`, delegates dedup/void/superseded/`NOT_ASSESSED` handling to `project_mastery`, returns deterministically sorted projections; writes nothing to live progress/readiness/recommendations. |

### G1 checklist (implemented)

- [x] CE/CO raw scoring invariant (1 correct, 0 incorrect/unanswered; metadata never alters raw score).
- [x] Immutable evidence event + per-skill contribution builder with stable `attempt_item_id + policy_version` key (`evidence_contracts.py`).
- [x] Unanswered / not-reached / technical-failure / invalidated / hint-used handling (no mastery contribution).
- [x] DECIDED/MVP source & exposure factors; OPEN spaced-refresh / audited-quality rules fail closed.
- [x] PostgreSQL outbox tables (Alembic 0074) with `event_key` unique constraint and contribution unique constraint on `(event_id, skill_code, cefr_level)`.
- [x] Duplicate suppression backed by DB unique constraints.
- [x] Incorrect answers remain active negative evidence (MASTERY_EVIDENCE status, `weighted_success=0`, `weighted_failure>0`).
- [x] ORM models for the 0074 tables added (`evidence_models.py`; imported in `tests/conftest.py` and `alembic/env.py`).
- [x] Shadow projection rebuild implemented (shadow-only; voided/superseded excluded; `NOT_ASSESSED` distinct from numeric zero).
- [~] Integration tests written (`tests/test_evidence_persistence_integration.py`) — see matrix above (execution pending).

### Outcome mapping (verified from contract code + contract tests)

- CORRECT → `EvidenceEventStatus.MASTERY_EVIDENCE`, contribution `outcome=1.0`, positive evidence.
- INCORRECT → `MASTERY_EVIDENCE` (negative evidence: `weighted_success=0`, `weighted_failure>0`).
- UNANSWERED / NOT_REACHED → `BEHAVIOR_ONLY`, no contributions.
- TECHNICAL_FAILURE / INVALIDATED → `VOIDED`, no contributions.
- HINT_USED → `SUPPRESSED`, no contributions.

### OPEN decisions (all 25 still unsigned; fail-closed)

Reference: `apps/api/app/modules/learning/15_OPEN_DECISIONS_AND_CONFIG.md` (spaced_refresh_factor, item quality audit reduction, mastery bands, shared-stimulus cap, route conventions, product/finance/model/timing decisions).

---

## 4. Open decisions

All decisions in `15_OPEN_DECISIONS_AND_CONFIG.md` remain unsigned and block production release of evidence/recommendation features. See Section 3 notes.

---

## 5. Session Log

| Date | Action | Next step |
| --- | --- | --- |
| 2026-12-25 | Extracted `tef_platform_modular_specs.zip` (18 docs); inspected source repo; created initial tracker. Confirmed P0 defect in `bank_scoring.py:34`. | Start **P0**: fix syntax, add regression test, run suites. |
| 2026-12-25 | Read spec set + partner briefing; fixed P0; added `test_bank_import_scoring.py::test_bank_scoring_module_imports_and_score_portable_handles_invalid_contract`. Verified: `uv run pytest tests/test_bank_import_scoring.py -q` => 21 passed; ruff clean; py_compile passed. | Broader assessment suite. |
| 2026-12-25 | Built GLPS foundations: `evidence_contracts.py`, `test_glps_evidence_contracts.py`, migration 0074, `evidence_models.py`, `evidence_projection.py`, `test_evidence_persistence_integration.py`; updated service.py persistence block; updated tracker. | Run new integration tests + regression suites; lint/format/mypy/bandit; apply migration 0074 to Postgres. |
| 2026-12-25 | Corrective verification pass for G1 evidence persistence: fixed SQL conflict targets (column-based: `ON CONFLICT (event_key) DO NOTHING` for events; `ON CONFLICT (event_id, skill_code, cefr_level) DO NOTHING` for contributions), removed non-existent `attempt_item_id` from event INSERT, added event_id retrieval by `event_key` before contribution inserts (parent-child idempotency), added ORM models for 0074 tables, implemented shadow-only rebuild, authored integration tests, verified outcome mapping (CORRECT/INCORRECT→MASTERY_EVIDENCE; UNANSWERED/NOT_REACHED→BEHAVIOR_ONLY; TECHNICAL_FAILURE/INVALIDATED→VOIDED; HINT_USED→SUPPRESSED), verified unsigned spaced-refresh policy does not block ordinary (correct/incorrect) finalization, corrected Beta-model test to assert explicit prior Beta(1,1) vs posterior parameters. | Run `uv run pytest tests/test_evidence_persistence_integration.py tests/test_glps_evidence_contracts.py tests/test_bank_import_scoring.py tests/test_question_tef_sections.py -q`, then `uv run ruff check . && uv run ruff format --check .`, `uv run mypy app`, `uv run bandit -r app`; apply Alembic 0074 to a real Postgres DB to validate SQL syntax and constraint behavior. Mark G1 integration-verified only after these pass. |

---

## 6. Verification commands (not executed in current session)

Environment limitation: this session's Windows shell is non-functional
(`&&`, pipes, path resolution unsupported); no `uv`, `pytest`, `ruff`,
`mypy`, `bandit`, or PostgreSQL/psycopg2 available; only Python 3.11 is
installed. `apps/api/app/modules/learning/service.py` contains the
pre-existing py314-only `except ValueError, TypeError:` (valid under the
repo `target-version = "py314"` target), so a full-file Python 3.11 parse
of that file fails; all other touched/new Python files parse OK under
Python 3.11.

Exact commands to run in a working environment (from `apps/api`):

```
uv run pytest tests/test_evidence_persistence_integration.py tests/test_glps_evidence_contracts.py tests/test_bank_import_scoring.py tests/test_question_tef_sections.py -q
uv run ruff check . && uv run ruff format --check .
uv run mypy app
uv run bandit -r app
uv run alembic upgrade head
```

Evidence gaps (do not treat as passed): pytest (incl. new integration
tests), ruff/format, mypy, bandit, Alembic 0074 apply against Postgres,
concurrent retry behavior, transaction rollback on finalization failure.
