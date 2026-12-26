# 14 — Implementation Roadmap and QA

**Status:** Delivery plan  
**Rule:** Do not start a dependent phase until its entry conditions and open contracts are closed.

## 1. Workstreams

### Assessment delivery

P0 code defect → Billing contract → Template/LOFT → Clock coherence → ExamSession → Catalog/quote → Simulation orchestration → CO scheduler → Progression UI → results/admin readiness.

### Global learner progress

G0 taxonomy/metadata → G1 scoring/evidence/outbox → G2 mastery. After G2, G3 EE/EO rubric evidence and G4 CE/CO readiness foundation may proceed in parallel; complete EE/EO readiness requires G3. G5 recommendations/gamification requires G2+G3+G4. G6 integrations/admin recompute/rollout.

## 2. Recommended sequence

```text
P0: Fix import/syntax defect and establish baseline tests
  |
P1: Close decisions + data contracts
  |
P2: Implement taxonomy/versioned metadata + assessment template/LOFT foundations
  |
P3: Implement billing reservations and canonical session lifecycle
  |
P4: Implement objective scoring + evidence events + outbox
  |
P5: Implement mastery projection
  |\
  | +--> EE/EO rubric/evaluation pipeline
  | +--> CE/CO section readiness foundation
  |        |
  +--------+--> full four-section readiness
                         |
              recommendations + gamification
                         |
              integration, migration, release QA
```

Billing migration and session engine may be developed in parallel only after their contracts are signed; production cutover must be staged and backwards-compatible.

## 3. Phase exit criteria

| Phase | Exit criteria |
|---|---|
| P0 | Existing import defect fixed; baseline test suite green |
| G0 | Published question/task metadata validates; version snapshots immutable |
| Assessment templates/LOFT | Frozen forms reproduce; hard constraints and infeasibility work; no charge on failed assembly |
| Billing | Quote/reserve/settle/release atomic; migration reconciliation and rollback tested |
| Session engine | One authoritative state machine; correct deadlines; all state transitions idempotent |
| G1 | Correct/incorrect evidence, unanswered policy, outbox and duplicate suppression pass |
| G2 | Mastery rebuild equals live projection; NOT_ASSESSED remains distinct |
| G3 | EE/EO evaluation versions, human supersession and audio-derived criteria pass |
| G4 | Readiness coverage gates and A/B component rules pass |
| G5 | Recommendations explainable and XP idempotent |
| G6 | End-to-end learner path, admin recompute, migration, performance and visual QA pass |

## 4. Test pyramid

### Unit tests

- weight validation and evidence formulas;
- raw score invariant under CEFR/difficulty/skill metadata changes;
- correct/incorrect/unanswered/not-reached/technical-failure handling;
- Beta update deterministic and no-evidence `NOT_ASSESSED`;
- rubric normalization and skill attribution;
- timing state transitions/deadline arithmetic;
- CO aggregate budget in consistent units;
- quote cost derivation, reservation and settlement;
- recommendation gates/reason codes;
- XP idempotency and mission conditions.

### Integration tests

- diagnostic creates CE/CO baseline only;
- first EE practice updates EE only; EO remains unassessed;
- first EO session uses learner audio and updates EO only;
- attempt finalization → outbox → evidence → mastery → readiness → recommendation → XP;
- human override retracts/replaces AI evidence without duplication;
- full simulation all six parts, refresh/reconnect, auto-finalization and composed results;
- platform failure restores credit under policy;
- migration handles active reservations and unknown historical usage.

### Assembly tests

- 100 synthetic smoke assemblies;
- scarce pool and extreme exposure fixtures;
- shared stimulus/KEEP_TOGETHER/enemy-item behavior;
- same seed + same input snapshot reproduces same form;
- different seeds vary forms when feasible;
- CO schedule over budget rejected;
- no relaxation of official simulation blueprint.

### End-to-end/browser tests

- representative viewports 390, 768, 1024, 1440 px;
- server timers, accessibility (`role=timer`, `aria-live` warnings), audio failure recovery;
- CE navigation, CO forward-only, EE autosave/expiry, EO WebRTC reconnect;
- learner dashboard states, recommendations and gamification;
- quote/confirm/balance flows.

## 5. CI and quality gates

Backend (from `apps/api`):

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run bandit -r app
uv run pip-audit
uv run pytest
uv run alembic upgrade head
```

Also run downgrade/offline checks where migration strategy permits. Frontend (from `apps/web`):

```bash
pnpm lint
pnpm exec tsc -b
pnpm test
pnpm build
```

All: `make check`. Browser QA must report checks that were not performed; do not claim visual verification without screenshots/inspection.

## 6. Migration and release

- Use expand-and-contract for API/model changes.
- Keep old readers working while new fields are introduced.
- Backfill and reconcile before retiring old allowance keys.
- Preserve active attempts, reservations and referral redemptions.
- Shadow-rebuild progress from historical observations before switching dashboard reads.
- Record before/after balances and learner profile diffs.
- Roll out with feature flags that gate new paths, not silently mutate entitlement semantics.
- Document rollback steps and whether data transformations are reversible.

## 7. Release blockers

Do not enable official-format simulations until:

- official section profile is immutable and verified;
- CO SOURCE timing coverage is sufficient;
- aggregate CO schedule budget passes;
- simulation blueprint and bank intersection pass;
- reservation covers full allowed run;
- audio phase authorization/recovery passes;
- state transitions and auto-finalization are idempotent;
- student sees exact resource cost before start.

Do not enable full GLPS readiness recommendations until:

- mastery response formula correct;
- no-evidence and provisional gates work;
- EE/EO A/B task coverage works;
- human override supersession works;
- section readiness does not double-count rubric constructs;
- recommendation explanations and evidence snapshots are stored.

## 8. Partner-visible acceptance sequence

Use the six outcomes on briefing p. 15 for demonstrations. The engineering dependencies in §§1–3 and release gates in §7 still apply.

1. Foundations demonstrate reviewed content, level and mapping integrity and clear activity names.
2. Assessment experiences demonstrate an independent mixed test, a complete section and a full run with costs, timing and distinct result types.
3. Progress demonstrates an immutable CE/CO baseline, a fresh transfer check after drills and separate skill-by-level evidence.
4. Productive feedback demonstrates either task before placement and a first evaluation affecting only observed criteria. Missing Task B stays visible.
5. Guidance demonstrates an explained suggestion, voluntary early checkpoint and a new priority after review.
6. Engagement demonstrates a verified mission and a personal milestone. Replaying rewards must leave ability and readiness unchanged.

Test these paths with an empty profile, a partial profile and a returning learner. Include denied access, expired sessions, delayed evaluations, confirmed service failure and private history access. Ask content reviewers to assess realism and rubric quality. Record commercial validation separately from technical QA.
