# Preliminary reading diagnostic

Agreed product flow, implemented November 2026. Eligibility follows the completed
result and cooldown rules below.

The public landing and account journey is described in
[Landing, account, and diagnostic entry journey](DIAGNOSTIC_READING_FLOW.md).
Administrators can configure and publish the test using the
[admin diagnostic setup screen](DIAGNOSTIC_READING_FLOW.md).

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

## Ownership, concurrency, and retention

The assessment service treats a submitted attempt with a stored `AttemptScore` as
an authoritative result. The reading diagnostic also requires a usable, complete
result before starting its seven-day cooldown.

On PostgreSQL, attempt creation uses a transaction-scoped advisory lock for its
owner. Guest claiming takes an account advisory lock and locks the guest-session
row. A conflicting creation can recover the winning attempt through the existing
integrity-error handling. Verify interactions across these operations with the
PostgreSQL concurrency suite before changing them.

Guest-session defaults are `GUEST_SESSION_TTL_HOURS=24`,
`GUEST_SESSION_RETENTION_DAYS=30`, and `GUEST_SESSION_CLEANUP_BATCH_SIZE=500`.
The daily `tasks.cleanup_expired_guest_sessions` task removes sessions whose
`expires_at` is older than the retention horizon, in bounded batches. PostgreSQL
cleanup uses `FOR UPDATE SKIP LOCKED`. Database cascades remove attempts still
attached to those sessions. Claiming clears `guest_session_id`, preserving the
account-owned attempt through later cleanup. Cleanup can be retried and logs
aggregate counts.

Run `tests/test_guest_session_cleanup.py` for portable retention coverage and
`tests/test_guest_concurrency_postgres.py` for PostgreSQL locking and transaction
behavior, from `apps/api`. The latter requires `TEST_POSTGRES_URL` pointing to a
disposable database because it creates and drops the schema. SQLite coverage
does not establish PostgreSQL concurrency behavior.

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

The public entry flow keeps the agreed diagnostic-first experience. Account
creation happens before results, and existing members can sign in directly.

## User paths

| Visitor | Path | Destination |
| --- | --- | --- |
| New visitor, main action | Home → diagnostic introduction → guest reading test → account gate → signup or sign-in | Saved diagnostic results, then a reading activity |
| New visitor, account first | Home → “Créer un compte d’abord” → signup | Diagnostic introduction |
| Existing member | Home → “Se connecter” → sign-in | Student, teacher, or administrator workspace |
| Visitor who already completed a diagnostic | Results account gate → signup/sign-in | The same persisted result; no repeated test |
| Account awaiting confirmation | Signup → confirmation instructions → confirmation link/sign-in | Original destination, including the diagnostic result |
| Unconfirmed member returning to sign-in | Sign-in → confirmation instructions → resend if needed | Original destination after confirmation |

## Landing page

The public homepage describes the learning journey rather than infrastructure
health. Its primary action opens `/diagnostic`; the account gate is explained
before the test. The introduction describes the reading-only scope, estimated
effort, and preliminary nature of the result. FAQs explain account timing,
resume behavior, and the absence of official certification claims.

Returning members can open their workspace directly. A secondary account-first
path remains available, with the diagnostic as the next step after signup.
There are no demo credentials, fabricated scores, testimonials, or usage counts.

## Authentication behavior

- Login and registration share a contextual screen. Visitors arriving from a
  diagnostic result see “Diagnostic sauvegardé” and an explanation of the next
  step. Switching tabs preserves the result destination.
- Forms use React Hook Form and Zod, labelled shadcn inputs and selectors,
  field-level errors, password visibility controls, and pending states.
- Registration distinguishes the target level from an assessed level. An
  invitation code can be supplied when applicable; code-based registration goes
  through the backend's invitation validation.
- A successful registration with a usable session returns directly to the saved
  result, or to `/diagnostic` for account-first students. Regular sign-in defaults
  to `/dashboard`, `/teacher`, or `/admin` according to the server-returned role.
- Internal return paths are validated. External URLs, backslashes, control
  characters, and login/register loops are rejected. Protected-route query
  parameters and fragments are preserved.
- When the identity provider requires email confirmation, successful signup does
  not imply successful sign-in. The confirmation screen offers resend, correction
  of the email address, and a link back to sign-in. No result is displayed before
  authentication. An `email_not_confirmed` response on sign-in reaches the same
  confirmation step.
- Provider confirmation links include the safe original destination. The
  deployment must allow the application's confirmation redirect URL in its
  existing identity-provider configuration. No provider settings or production
  accounts were changed by this implementation.
- A provider-accepted signup is not retried against another registration endpoint
  when loading the application profile fails. The UI asks the user to sign in
  again rather than attempting to create another account.
- Guest ownership transfer and existing-account reconciliation remain on the
  server. See [the reading diagnostic contract](DIAGNOSTIC_READING_FLOW.md).
- Floating feedback controls are hidden on public landing, authentication, and
  diagnostic pages so they do not cover the primary task on mobile.

## Administration

Open `/admin/diagnostic` to manage the public reading definition.

## Operator workflow

1. Review the public status and the **Banque admissible** card. It counts eligible
   published reading questions from the active taxonomy, grouped into A2/B1/B2.
   Other response formats and questions outside this scope are not counted.
2. Edit the public title, presentation, and minimum/maximum question counts
   (between 10 and 15). Four initial calibration items, the 24-hour resume window,
   and the seven-day retake interval follow the agreed reading-diagnostic policy.
3. Save a draft. This does not change the live diagnostic.
4. Review the saved settings and publish. Publication requires enough eligible
   questions and coverage of all three levels. Unsaved changes must be saved first.
   The server rechecks readiness and rejects a draft changed by another admin.
5. Open the public page to verify its availability.

The adaptive diagnostic selects from the shared question bank. **Do not create
sections or copy questions into a diagnostic assessment.** The standard assessment
publication validator now understands this pool-based structure; ordinary exam
simulations still require sections and questions.
The student simulation catalog and its recommendations exclude the adaptive
diagnostic; its entry point remains `/diagnostic`.

Publishing a replacement creates a new assessment definition and retires the
previous public definition in the same transaction. Existing attempts retain
their original definition, parameters, answers, and results. A new definition
does not bypass the reading retake policy.

To stop new public starts, use **Retirer de l’accès public** and confirm in the
sheet. Attempts and results remain stored. The latest settings remain available
as the starting values for a new draft. Startup seeding respects saved drafts and
retired definitions; it does not silently reactivate a withdrawn diagnostic.

## API and validation

- `GET /api/v1/admin/diagnostic`: public status, saved draft, settings, and bank readiness.
- `PUT /api/v1/admin/diagnostic/draft`: save a validated draft.
- `POST /api/v1/admin/diagnostic/{draft_id}/publish`: publish the reviewed draft,
  requiring its `expected_updated_at` value to prevent stale publication.
- `POST /api/v1/admin/diagnostic/{assessment_id}/unpublish`: withdraw the current
  public definition without deleting attempt history.

Every route requires the admin role. Cookie-authenticated changes require CSRF
validation. Publication and seed decisions use the same PostgreSQL transaction
lock. No schema migration or manual database schema edits are required.

The new screen requires the updated API and web application. Restart a local API
that is running without automatic reload; a deployed application needs the updated
build to expose the new admin routes.
