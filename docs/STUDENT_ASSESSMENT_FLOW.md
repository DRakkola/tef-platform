# Student assessment flow

Reading, listening and mixed simulations use the definitions published from **Admin → Simulations & Épreuves** and the shared assessment engine.

## Journey

1. `/assessments`: published simulations only, with server-side search/type/level/duration filters and pagination (12 per page). Empty and unavailable catalogs never display sample exams. History is paged separately, 10 attempts at a time.
2. `/assessments/:id`: title, published question levels, sections, duration, navigation rules and optional pass threshold. Starting requires a confirmation sheet; the clock begins only after the server creates the attempt. A current attempt offers direct resume instead.
3. `/attempts/:id`: saved answers and remaining time come from the server. Reading documents, private images and listening documents use the pinned question revision. Mixed simulations choose the appropriate layout per question. Rich listening documents support replay through their audio controls; the screen does not promise a single-play restriction for these documents.
4. Submission: a sheet shows answered/unanswered counts. The client drains its pending answer queue before submitting. Failed saves or submission requests keep the learner on the attempt with a retry path; an HTTP error never counts as success.
5. `/attempts/:id/results`: stored scores, estimated level, section results and corrections. Further readiness/plan enrichment can arrive afterward. Comparisons use earlier submitted attempts of the same assessment, rather than unrelated tests.
6. Return to the catalog for history or another published simulation. Archived versions remain available to learners who own an earlier attempt, without changing their delivered content or deadline.

The catalog also links to `/diagnostic`, the separate adaptive **reading** diagnostic (10–15 questions, untimed session window). See `DIAGNOSTIC_READING_FLOW.md` for the guest and account-claim flow.

## Timing, saving and resuming

- The database owns `started_at`, `expires_at`, status, answers, score and the linear navigation cursor. Refreshing or leaving does not extend the deadline.
- The display countdown uses the server's remaining duration and monotonic elapsed time. It resynchronizes on reconnect, tab visibility and every 30 seconds.
- Each pending selection is serialized; a newer selection cannot be marked saved by an older request. Successful saves must acknowledge the selected option when that field is returned.
- Pending answer IDs are cached in this tab's `sessionStorage` for refresh recovery. This is a temporary retry buffer, never a source of truth. Keep the tab open during an outage and reconnect before expiry. Late answers remain rejected by the server.
- Failed HTTP responses retain pending answers. Retry controls are visible on both desktop and mobile. Exit uses an explicit sheet and confirms saving before navigating away.
- The active-attempt query filters deadlines before selecting the newest attempt, so an expired recent attempt cannot hide another resumable simulation. Diagnostic sessions use their own entry flow.
- History derives elapsed attempts as expired without inventing scores or grading them during catalog reads.

## Navigation policy

`free` permits visiting questions in any order. Refresh restores saved answers; this release opens free navigation at the initial question.

`linear` permits advancing one question at a time. The cursor is persisted with `POST /api/v1/attempts/:id/navigation`. It cannot move backward or skip ahead. Answer writes are accepted only for the current question. The cursor update and answer writes lock the attempt row and check owner, status and deadline on the server. The client saves pending answers before advancing, and resumes the persisted cursor after refresh.

All student simulation routes require authentication and preserve the requested destination on login. The public diagnostic remains available before account creation. Cookie mutations use the shared CSRF-aware API client.

## Database

Apply `uv run alembic upgrade head` from `apps/api`. Migration `0052_attempt_navigation` adds a non-null cursor defaulting to zero. Its downgrade removes only the cursor; attempt records, answers and timestamps remain intact. The migration has been applied to the configured local-development database.

## Verification

Backend coverage includes admin publication → student delivery, ordering, pinned levels/points after bank edits, server-enforced linear navigation, refresh/resume deadline preservation, ownership, CSRF, expired history without fabricated scores, and migration roundtrip.

Frontend coverage includes empty/error catalogs, final-answer flushing, failed-save retry, submission failure, overlapping answer changes, refresh recovery, cookie CSRF, duplicate-submit prevention and linear resume.

The isolated browser journey covers desktop/mobile catalog, start confirmation, reading and audio, failed-save retry, refresh, failed-submission retry, results and linear resume. It intercepts identity/content/write/audio requests; it creates no real accounts or attempts.

```powershell
# apps/web
$env:PLAYWRIGHT_CHANNEL='msedge'
node tests/student-assessment.browser.mjs
```

Optional environment variables: `ASSESSMENT_QA_URL`, `ASSESSMENT_QA_OUTPUT`. Browser screenshots default to `apps/web/test-results/student-assessment`.
