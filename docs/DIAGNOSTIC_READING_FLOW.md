# Preliminary reading diagnostic

Agreed product flow, implemented November 2026. This supersedes the timing and
lifetime-quota descriptions in the older guest-diagnostic phase reports.

The public landing and account journey is described in
[Landing, account, and diagnostic entry journey](ENTRY_AND_AUTH_FLOW.md).
Administrators can configure and publish the test using the
[admin diagnostic setup screen](ADMIN_DIAGNOSTIC_SETUP.md).

## Student journey

1. Open `/diagnostic` from the homepage, dashboard, or practice page.
2. Read the scope, 10–15 question range, account requirement, and resume window.
3. Start as a guest or use the signed-in account. Resume an existing attempt
   before creating another one.
4. Answer four initial calibration questions followed by adaptive questions.
   A document and its candidate illustrations appear alongside each question.
5. Validate one answer at a time. Save it before advancing. Validated answers
   are final; retrying the same answer is idempotent.
6. Finish when the configured precision threshold is reached after question 10,
   or at question 15. Exhausted content below the minimum produces an incomplete
   assessment, not an estimated level.
7. Guests register or sign in before viewing results. Claim the existing attempt
   and return to its persisted report. Signed-in students skip this gate.
8. Read the preliminary reading estimate, observed evidence, and explanations;
   start one recommended reading exercise or browse reading practice.

## Timing, eligibility, and recovery

- The diagnostic is untimed: the 24-hour server deadline is a **resume window**,
  not an exam countdown. Refreshing, leaving, and reconnecting do not extend it.
- The browser shows the absolute deadline. Guest identity remains in an HttpOnly
  cookie; owned attempts and validated answers remain in PostgreSQL.
- A completed, usable reading result starts a seven-day cooldown. This applies
  across diagnostic definitions, so publishing another definition cannot bypass
  it. An incomplete or expired attempt starts no cooldown.
- A legacy `max_attempts` value no longer imposes a lifetime diagnostic quota.
  Other assessment types retain their existing quotas and timers.
- Starting requires at least the configured minimum number of eligible published
  questions. The API rejects late answers and answers to undelivered questions.
- If the answer saves but loading the next question fails, retry fetching the
  next question. Do not submit the previous selection again. A lost save response
  can be retried safely with the same selected option.
- If finalization fails, the screen exposes a retry action.
- Guests who sign into an account with a usable result still inside its cooldown
  retain that account result. The duplicate is kept as abandoned history and
  creates no new learning records. Its result link resolves to the preserved
  account result. After the cooldown, a new completed attempt may become the
  current reading baseline.
- Cookie loss or a different browser cannot identify an anonymous visitor.
  Account reconciliation enforces the account policy once the visitor signs in.

## Evidence and reporting limits

- The current estimator distinguishes A2, B1, and B2 only. Boundary labels state
  that lower or higher levels are not distinguished. No official TEF score or
  certification claim is made.
- This is a preliminary **reading** profile. Listening, writing, and speaking are
  explicitly not assessed; unobserved reading skills are not assigned a score.
- A skill seen in only one source is marked “À confirmer par la pratique”.
  Reported strengths and practice priorities require direct evidence from at
  least two independent documents. Repeated questions on one document count as
  one source. Supporting tags alone do not satisfy that condition.
- Incomplete attempts expose no estimated level and do not update learning.
- Recommendations in this report are published reading exercises associated with
  the skills observed in this attempt. The report does not borrow confidence
  labels or levels from a student's unrelated readiness profile.

## Content and setup

The runtime pool uses published single-choice items targeting A2–B2 with an active,
assessable reading skill in the active taxonomy. Its stimulus, when present, must
be a reading document. Unversioned reasoning tags are supported only before a
taxonomy is activated.

Delivery records pin the candidate question projection, difficulty, correct option
identities, question-version identity when available, and stimulus version. Scoring
and correction rendering use the pinned published question revision. No
answer keys appear in the taking payload. Candidate assets use an ownership- and
delivery-checked endpoint, paginated responses, and short-lived presigned URLs.
The student renderer waits for illustrations before enabling answers and supports
image retry. Raw document HTML is not executed.

The normal backend seed command (`uv run seed-db`, from `apps/api`) also calls
`ensure_reading_diagnostic`. It creates one default definition only when at least
ten eligible published questions span A2/B1/B2. It never publishes questions,
changes an existing definition, reactivates an intentionally unpublished managed
  definition, publishes over an administrator's saved draft, or replaces the active taxonomy. No schema migration is needed for
this flow change. No deployed database was changed during implementation.

## Verification

- Backend: `uv run pytest tests/test_diagnostic_reading.py tests/test_guest_diagnostic.py tests/test_guest_claim.py tests/test_diagnostic_report.py -q`
- Related assessment behavior: `uv run pytest tests/test_assessments.py tests/test_student_assessment_flow.py tests/test_assessment_targeted_drills.py -q`
- Frontend journey: `pnpm exec vitest run tests/DiagnosticJourney.test.tsx`
- Browser fixture: start Vite, then run `node tests/diagnostic.browser.mjs` from
  `apps/web`. Set `DIAGNOSTIC_QA_URL` when using another port (default 5175),
  `DIAGNOSTIC_QA_OUTPUT` for screenshots, and optionally `PLAYWRIGHT_CHANNEL=msedge`
  to use an installed Edge browser. All API calls in this fixture are intercepted;
  it changes no live records. The fixture now starts at the homepage and submits
  the signup form after the diagnostic. Screenshots cover landing, login,
  registration, desktop/mobile reading, the account gate, and results. Backend endpoint tests separately verify
  ownership, scoring, claim, eligibility, and evidence behavior.
