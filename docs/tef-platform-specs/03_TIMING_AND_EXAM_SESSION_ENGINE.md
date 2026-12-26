# 03 — Timing and ExamSession Engine

**Status:** Normative timing design  
**Scope:** TEF Canada official-format timing, custom test timing and multi-section session orchestration.

## 1. Official timing profile

| Part | Duration | Timing model | Navigation |
|---|---:|---|---|
| CE | 3,600 s | Global countdown | Free; change prior answers |
| CO | 2,400 s | Sequential activity scheduler | Forward-only; one audio play; no replay |
| EE A | 1,500 s | Task timer | Fixed task window; minimum 80 words |
| EE B | 2,100 s | Task timer | Fixed task window; minimum 200 words |
| EO A | 300 s | Live interaction | Natural turns; no per-turn countdown |
| EO B | 600 s | Live interaction | Starts after A; no time transfer |

Total active section time = 10,500 s = 175 minutes. Administrative transitions are outside active examination time. The official 15-minute EO profile has **no preparation interval**.

Any 60-second EO preparation step is a separately named platform practice adaptation. It is not included in the official 15-minute profile. If enabled, report official active exam time and actual elapsed session time separately.

## 2. Timing architecture

One shared `ExamSession` (extend `SimulationRun`/`SimulationPart`) coordinates four strategies:

- `GLOBAL_COUNTDOWN` — CE.
- `ACTIVITY_SCHEDULER` — CO.
- `TASK_TIMER` — EE A and B.
- `LIVE_INTERACTION` — EO A and B.

The session engine owns ordering, active part, transitions, closure and audit. Existing assessment/writing/speaking domain engines own their response/draft/turn mechanics.

## 3. Four distinct clocks

Never compare duration values directly to timestamps. Use explicit UTC datetimes and integer seconds/milliseconds.

- `exam_time_remaining_seconds`: remaining active section time (sum of unfinished section clocks).
- `section_deadline_at`: absolute deadline for the currently active section/task.
- `reservation_expires_at`: entitlement/grant validity. Once a run is committed, the reservation must be locked to that run and must not expire mid-exam.
- `session_hard_deadline_at`: absolute safety boundary including configured transition overhead and recovery allowance.

### Start rule

Before accepting a start, verify that the reservation can cover the maximum permitted run window. Prefer locking the reserved grant to the run through its hard deadline. Do not use `min(reservation_deadline, section_duration)` as a runtime timer and do not silently truncate a paid run.

### Deadline precedence

1. The active section/phase deadline governs ordinary progression.
2. The CO module deadline caps every CO activity phase.
3. The session hard deadline is a final safety boundary and must be calculated to be no earlier than all remaining active section durations plus the configured transition/recovery allowance.
4. Reservation validity is a pre-start/locked-resource condition, not an independent mid-run cutoff after a valid start.
5. If platform failure makes the run invalid, close using incident policy and apply credit restoration rules from `10_BILLING_AND_ENTITLEMENTS.md`.

Store all times in UTC. Store learner timezone separately for UI and streak calculations.

## 4. State machine

```text
CREATED -> QUOTED -> RESERVED -> IN_PROGRESS
IN_PROGRESS -> PART_ACTIVE -> PART_SUBMITTED / PART_EXPIRED
PART_SUBMITTED / PART_EXPIRED -> NEXT_PART_READY -> PART_ACTIVE
After final part -> FINALIZING -> COMPLETED
Other terminal states: ABANDONED, CANCELLED, INVALIDATED, PLATFORM_FAILED
```

Transitions are server-authoritative, row-locked and idempotent. A client may request `sync`, but it cannot choose a next part or change the stored deadline.

Canonical full-exam order: `CE → CO → EE_A → EE_B → EO_A → EO_B`.

A partial simulation contains only complete selected sections, preserving canonical relative order. Individual EE/EO task practice is not a simulation run.

## 5. Timing strategies

### 5.1 CE

- Start one 3,600-second section clock.
- Free navigation and answer revision.
- Autosave responses.
- At expiry, server freezes responses and auto-finalizes.

### 5.2 CO

Activity phases:

```text
READY -> PREVIEW -> AUDIO -> RESPONSE -> LOCKED -> NEXT_ACTIVITY
```

- Phase durations are frozen from bank `playback_events` with `timing_basis=SOURCE` for exam-condition CO.
- Each shared audio/stimulus is played once; questions referring to it share the response window as defined by the source event.
- No backward navigation; answers are editable only during the active response phase.
- The global 2,400-second CO deadline caps the activity schedule.
- Refresh/reconnect restores the current phase; it never restarts audio or extends a deadline.
- CUSTOM tests may use editorial practice timings, replay and navigation only when configured.

**Schedule budget:** all terms must use one unit. Canonical formula in milliseconds:

```text
sum(preview_ms + audio_duration_ms + response_ms + transition_gap_ms)
    <= 2_400_000 ms
```

Count shared audio once. Include only transitions that consume the CO module clock. Validate at content publication and final assembly. Reject infeasible official-condition forms before credit reservation.

A browser cannot be made incapable of capturing audio once delivered. Implement one-use playback authorization, phase-bound short-lived access, no replay endpoint and no seek/range support where feasible; describe this as replay prevention, not absolute prevention of copying.

### 5.3 EE

- EE A = 1,500 seconds; lock at expiry.
- EE B = 2,100 seconds; starts after A submission/expiry.
- No time transfer from A to B.
- Autosave drafts with revision/version control; reject stale writes.
- Minimum word counts are prompt requirements, not an automatic substitute for holistic evaluation.

### 5.4 EO

- Official A = 300 seconds; official B = 600 seconds.
- No per-turn countdown; AI/examiner interaction proceeds naturally within the section clock.
- WebRTC live audio; recording, turn segmentation and asynchronous evaluation.
- Optional preparation only in a separate practice profile, outside the official 900-second EO clock.

## 6. Clock implementation

- PostgreSQL stores `started_at`, `expires_at`, `phase_expires_at`, `submitted_at`, status and timeline events.
- Browser countdown uses server time + monotonic `performance.now()`; resync on visibility change, reconnect, phase transition and periodic interval.
- Client timer is display-only. Server owns enforcement.
- Phase expiry triggers immediate client sync; Celery sweeper (e.g. every 30 seconds) is recovery only, not primary transition mechanism.
- Use `SELECT ... FOR UPDATE` or equivalent transactional locking around state reconciliation.

## 7. Session service ownership

One `ExamSessionService` owns start-state, sync, transitions, deadlines, submit delegation and closure. `SimulationOrchestrator` owns quote, access reservation and run creation, then calls `ExamSessionService`. All public routes must delegate to these services. No second route implements an independent timing state machine.

Recommended routes:

- `POST /api/v1/simulations/quote`
- `POST /api/v1/simulations/start` (canonical start; orchestrator)
- `GET /api/v1/exam-sessions/{id}/state`
- `POST /api/v1/exam-sessions/{id}/sync`
- `POST /api/v1/exam-sessions/{id}/parts/{kind}/submit`
- `POST /api/v1/exam-sessions/{id}/close`
- `GET /api/v1/exam-sessions/{id}/timeline`

Remove or make any legacy start endpoint a thin alias to the same orchestrator.

## 8. Timeline audit

Record run/part/phase activation, phase expiry, submission, auto-finalization, transition, reconnection, audio failure/recovery, reservation settlement and terminal closure. Event keys are idempotent.

## 9. Required tests

- Exact 175-minute active total and per-part durations.
- Official EO never inserts preparation; practice adaptation does and is separately labelled.
- CO millisecond budget, shared-audio counting and over-budget rejection.
- Client clock skew, page refresh, reconnect and expired phase recovery.
- Double submit/double sync and concurrent transition locking.
- Reservation cannot expire mid-run after valid start.
- Platform failure vs voluntary abandonment settlement.
- All 15 non-empty section combinations and canonical order.
