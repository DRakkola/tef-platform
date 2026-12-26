# 10 — Billing, Entitlements and Reservations

**Status:** Draft; product/finance sign-off required for policy values  
**Owner:** Billing/backend/product.

## 1. Principles

- Quotes are server-generated and bound to the exact resolved activity/blueprint.
- Reserve before start; consume/settle after the defined event; release unused resources.
- No debit if assembly or start transaction fails.
- Once a run starts, its reserved entitlement must not expire mid-run.
- Customer-visible cost must be shown before confirmation.
- Billing ledger is authoritative; frontend balances are projections.

## 2. Initial allowance proposal

Values below are source-plan targets, not final commercial sign-off:

| Feature | Free | Essentiel | Intensif | VIP |
|---|---:|---:|---:|---:|
| `exercises` | 15 lifetime | Unlimited | Unlimited | Unlimited |
| `ce_mock` | 1 | 3 | 10 | Unlimited |
| `co_mock` | 1 | 3 | 10 | Unlimited |
| `ai_writing` | 1 (A only) | 5 | 20 | 45 |
| `ai_oral_practice` | 180 s | 1,800 s | 5,400 s | 12,000 s |
| `full_exam` | 0 | 1 | 2 | 4 |

**Decision for new policy:** the 15-lifetime exercise rule is canonical. Retire any conflicting “10/day when flag off” behavior; do not leave a runtime flag that silently changes a user's entitlement. If the business wants 10/day later, publish it as a new versioned plan policy.

## 3. Dedicated diagnostic entitlement

Create a separate one-time diagnostic entitlement/record, e.g. `diagnostic_ce_co_baseline`:

- one successful baseline completion per learner by default;
- does not consume `ce_mock` or `co_mock`;
- reserve/start is idempotent;
- technical failure before a valid submission allows retry;
- partial/interrupted attempts resume under existing session policy; do not mark the diagnostic consumed until the defined completion event;
- voluntary retake requires explicit policy (e.g. paid section credits or admin grant), never silently reuses the first-use flag;
- store diagnostic snapshot and entitlement consumption reference.

## 4. Consumption rules

- `ce_mock`: one regular CE test or complete CE simulation, independent of question count under current proposal.
- `co_mock`: one regular CO test or complete CO simulation.
- `ai_writing`: one correction per EE task; EE A+B = two.
- `ai_oral_practice`: elapsed customer-billable oral session seconds; EO A alone reserves up to 300 s, EO B alone up to 600 s, and A+B up to 900 s. Actual settlement uses billable elapsed seconds, subject to the quoted cap.
- `full_exam`: one complete four-section run. It includes two writing corrections and up to 900 seconds of oral usage; do not also debit individual EE/EO counters.
- Exercise allowances are for drills only, never assessments.

The source plan charges a 10-question CE test the same one `ce_mock` as a 40-question section. Keep this only if product pricing explicitly accepts the trade-off; show the exact charge before start. Consider a separate `test_credit` or weighted consumption in a future pricing iteration.

## 5. Reservation lifecycle

```text
QUOTE -> QUOTE_BOUND -> RESERVE -> STARTED -> SETTLE
                                  \-> RELEASE (cancel/failure/expiry policy)
```

1. Resolve activity classification, section list, blueprint, timing, and resource lines.
2. Create dry-run quote inside a rolled-back transaction; return included/pack/referral/wallet/unlimited/unavailable source lines and expiry.
3. Bind `quote_key` to user + selected settings + blueprint version + entitlement version + expiry.
4. Under user-level lock and `SELECT ... FOR UPDATE`, validate quote, assemble/freeze, reserve credits and create attempt/run in one transaction.
5. If any start operation fails, rollback all debit/reservation changes.
6. On valid run start, lock reservation through computed session hard deadline so plan-period expiry cannot cut off the run.
7. At close, settle actual billable usage and release unused reservation.

## 6. Full-exam credit settlement matrix

| Outcome | `full_exam` credit | AI resources |
|---|---|---|
| Completed normally | Consume | Settle actual oral usage; writing corrections consumed per completed submissions |
| Voluntary abandonment after start | Consume under disclosed policy | Settle actual usage; release unused reservation |
| Browser/network interruption, recoverable | Keep reserved; allow resume within hard deadline | Hold reservation until resumed/closed |
| Verified platform-side failure preventing delivery | Restore credit | Release unused resources; retain audit incident |
| Audio provider/platform failure invalidating CO | Restore or issue replacement according to incident policy | Release unused resources |
| AI evaluation fails after learner completed EE/EO task | Do not charge a second time for retry; retry evaluation operationally | Do not double debit |
| Assembly/start fails before run begins | No consumption | Release all reservations |

This is a proposed customer-fair policy and requires commercial/legal sign-off. Do not silently classify platform faults as voluntary abandonment.

## 7. Speaking billing

Track separately:

- reserved customer seconds,
- billable customer seconds,
- provider-consumed seconds/cost,
- released unused seconds,
- incident/excluded downtime seconds.

Proposed billable definition: starts when the candidate's authorized live session is connected and ready; runs until explicit completion or server timeout; exclude verified platform-caused outage intervals. Candidate silence during an active session remains billable unless product policy explicitly says otherwise. Practice preparation is billed only if disclosed in the quoted practice profile.

## 8. Legacy `mock_tests` migration

Do not edit an applied Alembic migration. Add a new migration with:

- historical usage mapping,
- active reservation preservation/remapping,
- referral/pack/wallet eligibility update,
- `mock_tests` retirement from new consumption,
- reconciliation report,
- rollback strategy where safe.

One historical mixed mock maps to one CE and one CO credit only if historical records establish it was mixed. If composition is unknown, apply an explicitly approved grandfathering rule; never invent section composition.

Use an expand-and-contract rollout so old and new frontend/backend versions can coexist. Test rollback and duplicate migration execution.

## 9. Required controls and tests

- Quote tampering and quote expiry.
- Parallel quote/start from same balance.
- Start transaction rollback.
- Diagnostic first use, retry, retake and duplicate request.
- Platform failure restoration vs voluntary abandonment.
- Mid-run entitlement period expiry cannot truncate a valid run.
- Full exam does not debit component AI counters twice.
- Actual oral seconds clamped to reserved maximum; unused time released.
- Migration reconciliation matches ledger before/after.

## 10. Allowance periods and customer disclosure

The proposal on briefing p. 13 treats Free exercises as lifetime and the initial diagnostic as a separate one-time benefit. The other table allowances are proposed per subscription period, currently envisaged as monthly. The reset anchor and treatment of non-subscribing Free accounts require commercial confirmation under 15 §2.1. Neither a renewal schedule nor short-test pricing is approved by this description.

At confirmation show activity type, complete sections or individual tasks, active duration, reserved maximum, included resources, charge and period or lifetime basis. On closure distinguish actual consumption, unused release and any restoration or replacement. A dedicated full-exam allowance includes the covered tasks. Reconfirm changed terms before charging.
