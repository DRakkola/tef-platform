# Step 07 — Authoritative timing and exam session lifecycle

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Implement the server-authoritative timing/session slice using `03_TIMING_AND_EXAM_SESSION_ENGINE.md`.

Scope:
- Define/complete one authoritative session state machine and server-owned deadlines.
- Implement start, pause/resume only where allowed, section/task transitions, submit, auto-finalize, timeout, reconnect, and idempotent repeated requests.
- Keep timer display client-side only as a projection of server deadlines.
- Distinguish active exam time from platform preparation/transitions.
- Implement CO's schedule/budget constraints and unit-consistent arithmetic from the spec.
- Pin timing-profile version to the attempt; changing a current config must not change an active attempt.
- Respect official section/task timings in the spec and clearly label any relaxed practice behavior separately.

Acceptance:
- Fake-clock tests for boundaries, deadline expiry, delayed requests, refresh/reconnect, duplicate transitions, and auto-finalization.
- CO schedule aggregate-budget validation rejects impossible schedules both at publish and attempt assembly.
- Integration test shows server rejects late/invalid transitions even if client UI is manipulated.
- No client-only authoritative timer.
- UI timer is included only if necessary to verify the session flow; do not redesign unrelated screens.

Finish and STOP.
