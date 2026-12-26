# 13 — API and Frontend Contracts

**Status:** Proposed REST contract; align naming with existing route conventions but preserve service ownership and behavior.

## 1. Service ownership

- `SimulationOrchestrator`: quote, access reservation, form assembly, run creation.
- `ExamSessionService`: active state, deadlines, transition, submission delegation and closure.
- `AssessmentService`: CE/CO question delivery/answer writes.
- `WritingService`: writing drafts/submission.
- `SpeakingExamService`: speaking session/turns/audio.
- `ProgressService`: profile/read projections.

There must be one canonical implementation of each operation. Legacy URLs may be thin aliases only.

## 2. Assessment APIs

- `GET /api/v1/assessments` — catalogue.
- `GET /api/v1/assessments/{id}/config` — visible settings/defaults/allowed values.
- `POST /api/v1/assessments/{id}/quote` — resolves choices, classification and resource lines.
- `POST /api/v1/assessments/{id}/attempts` — quote-bound attempt creation.
- Existing `/attempts/{id}` response/navigation/result routes remain authoritative for CE/CO delivery.

## 3. Simulation and session APIs

- `POST /api/v1/simulations/quote`
- `POST /api/v1/simulations/start` — canonical start route, delegates to `SimulationOrchestrator` and `ExamSessionService`.
- `GET /api/v1/exam-sessions/me/active`
- `GET /api/v1/exam-sessions/{id}/state`
- `POST /api/v1/exam-sessions/{id}/sync`
- `POST /api/v1/exam-sessions/{id}/parts/{kind}/submit`
- `POST /api/v1/exam-sessions/{id}/close`
- `GET /api/v1/exam-sessions/{id}/timeline`

Do not implement two independent start handlers such as `/simulations/start` and `/exam-sessions` with separate reservation/timer logic. If a legacy endpoint must remain, it delegates to the same service.

## 4. Progress APIs

- `GET /api/v1/learners/me/progress`
- `GET /api/v1/learners/me/skills`
- `GET /api/v1/learners/me/readiness`
- `GET /api/v1/learners/me/recommendations`
- `POST /api/v1/learners/me/recommendations/{id}/feedback`
- `GET /api/v1/learners/me/missions`
- `GET /api/v1/learners/me/gamification`
- `POST /api/v1/admin/recompute-progress` (staff-only, audited)
- `POST /api/v1/admin/content/validate` (content-manager role)

## 5. Start attempt payload

```json
{
  "activity_id": "activity_co_b2_test",
  "choices": {"level": "B2", "question_count": 20},
  "request_id": "client-generated-idempotency-key"
}
```

Server returns `attempt_id`, pinned blueprint/version, status, server time, timing profile and candidate-safe question data. Answer keys are never present.

## 6. Quote response

Return:

- classification (TEST / PARTIAL_SIMULATION / FULL_EXAM / TASK_PRACTICE),
- selected sections/tasks,
- total active examination duration and estimated wall-clock duration,
- resource lines with source (included/pack/referral/wallet/unlimited/unavailable),
- remaining balance/reset/reservation deadline,
- blueprint version and `quote_key`,
- any test relaxation notice.

## 7. Progress response

Return section assessment status, diagnostic baseline where applicable, skill-level mastery estimates and evidence state, section readiness state/components, current recommendation, XP and streak summary. `NOT_ASSESSED` must be explicit; do not encode it as 0%.

## 8. Request safety

- All mutations authenticated and ownership-checked.
- CSRF on cookie-authenticated mutations.
- Idempotency keys for attempt start/submit, reservation and reward operations.
- Server computes correctness and authoritative timestamps.
- Validate with Pydantic and frontend Zod types.
- Paginate collections; no ORM objects exposed.
- Use private media storage and short-lived authorized URLs.

## 9. Frontend responsibilities

- React is display/interaction only for timers, score, progress and entitlement.
- Exam countdown is server-seeded with monotonic clock and resync; it cannot extend deadlines.
- Student dashboard reads projections; it does not calculate mastery or readiness itself.
- Show `Estimated level`, `Practice estimate`, `Not assessed`, evidence confidence, and reasoned recommendations.
- Offer manual simulation override with a clear checkpoint/diagnostic notice when readiness gates are not met.

## 10. Learner-facing results and privacy

For each activity, the response must distinguish observed work from estimates, identify eligible evidence and its context, report missing requirements, and provide an explained next action or a specific reason no action is available. Include whether comparison is possible, the comparable reference if available, and the checkpoint designation when applicable. Pending and failed evaluation states identify the affected task without fabricating results. Preserve this information on resume, review and the progress screen (briefing pp. 4, 7–11, 16).

Keep writing, recordings and progress history private. Check ownership or authorized staff scope on history, feedback, exports and media access. Explain recording purpose and retention before consent, and enforce the applicable approved policy on access and deletion. Keep submissions and private content out of public links, telemetry and logs. See 07 §11 and 15 §6.3.
