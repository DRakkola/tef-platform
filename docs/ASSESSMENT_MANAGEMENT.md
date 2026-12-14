# Reading and listening assessment management

Open **Admin → Simulations & Épreuves** at `/admin/assessments`.
This workspace manages reading, listening, and mixed simulations using the shared
assessment engine. The adaptive diagnostic remains at `/admin/diagnostic`.

## Create and compose

1. Create an assessment with its title, type, server-controlled duration, navigation
   policy, scoring policy, and optional attempt limit or pedagogical threshold.
   Creation always produces a draft.
2. Add sections and their instructions. An optional common passage can be supplied;
   bank documents remain attached to their own questions.
3. Select published single-choice questions from the bank. The picker filters by
   modality, supports search and pagination, and excludes questions already used
   in this assessment. A bank shortcut opens authoring in another tab when content
   needs to be created or published first.
4. Reorder sections and questions, edit section instructions, or remove draft
   section links. Removing a question from a section does not delete the bank item.
5. Run validation, then publish directly or submit the draft for editorial review.
   Empty or invalid assessments cannot be published or submitted to review.

The current authoring picker deliberately offers the single-choice formats supported
by this simulation reader. Published bank revisions are pinned when attached;
publishing also freezes legacy inline items without publishing those items into
the reusable bank.

## List and publication controls

The list provides server-side title search, type/status filters, pagination,
publication counts, content counts, attempt counts, and modification dates.
Filters and the current page are represented in the URL. Failed requests show an
error rather than fabricated assessments or operational counts.

Settings can be changed on an editable draft. A type change is blocked until its
questions are removed so incompatible reading/listening content cannot be stranded.
Unsaved settings block publication and tab changes; save or cancel them first.

Published, archived, or reviewed versions are read-only in the workspace. To edit
them, create a new version. This creates a separate draft linked to its source,
copies section metadata and question associations, and preserves the existing
published definition while editing. Publishing the replacement retires its source.
Existing owned attempts can still reopen the retired source and resume without a
new clock or attempt identifier. Archiving preserves attempts and results.

The **Versions** tab shows paginated publication history for the current definition
and its ancestors, with links to each version's tracking screen. Publication
snapshots are not overwritten by repeated publication of the same version.
When a valid legacy definition is already public but has no snapshot, creating a
new version first freezes that source. Invalid legacy content can still be copied
to a draft for repair; it cannot pass the new-publication gate until corrected.

## Attempt tracking

The **Suivi des tentatives** tab shows the learner's account email, state, answered
count, start/expiry/submission dates, assessment version, stored percentage, and
estimated level where one exists. Search, status filtering, and pagination are
server-side. The view refreshes every 15 seconds.

An elapsed in-progress attempt is displayed as expired according to server time.
Reading the tracking page does not finalize it or invent a score. Average scores
include stored scores of submitted attempts, not active or ungraded work.
Recorded results can be opened in an admin results sheet. They retain the internal
estimate disclaimer and use the delivered revision for correction text.

## Revision integrity and candidate documents

Reading documents, candidate images, and listening audio from attached bank items
are available to the student reader. Candidate assets use an attempt-ownership and
question-membership check followed by a short-lived presigned URL. Bank editing
does not replace pinned prompts, options, document revisions, or answer keys in
published assessments. No answer keys are exposed in the taking response.

Two Alembic migrations support these guarantees:

- `0050_assessment_fork_lineage`: a nullable indexed source-definition reference.
- `0051_versioned_answer_option_ids`: selected option UUIDs are validated against
  the delivered revision rather than a mutable option-row FK that would erase
  answers on option replacement. The optional current-option ORM lookup is read-only.
  Downgrade refuses to discard historical identities to restore the older FK.

Both migrations were applied to the configured local development database through
Alembic. No sample assessments, learner attempts, or simulated scores were added to
that database for UI testing. Schema round-trip tests run against isolated SQLite,
and PostgreSQL offline migration SQL generation is checked separately.

## APIs and verification

The management API is under `/api/v1/admin/assessments`. It provides bounded list,
detail, settings, section, published-bank selection, attachment/removal/reordering,
validation, review, publication, archive, fork, attempt tracking, and version-history
resources. Every route requires the admin role; cookie-authenticated changes also
require CSRF. Draft edits and publication serialize on the assessment row.

Tests cover real creation enum values, filtering/pagination, literal search escaping,
scope and modality checks, duplicate prevention, retained bank records, private
asset authorization, CSRF, review/publication guards, frozen content, deleted mutable
option rows, preserved timers, recorded scores, and safe migrations.

Run frontend checks from `apps/web`:

```sh
pnpm exec vitest run tests/AssessmentManagement.test.tsx tests/AssessmentDocuments.test.tsx tests/AdminContentStudio.test.tsx
pnpm exec tsc -b
pnpm build
```

Run backend checks from `apps/api`:

```sh
uv run pytest tests/test_assessment_management.py tests/test_assessment_management_security.py tests/test_assessment_management_migrations.py tests/test_assessments.py -q
uv run alembic current
```

`node tests/assessment-management.browser.mjs` verifies create → compose → validate
→ publish → track → fork → edit → republish on desktop/mobile using intercepted
fixtures. Set `ASSESSMENT_QA_URL` (default `http://localhost:5173`),
`ASSESSMENT_QA_OUTPUT`, and optionally `PLAYWRIGHT_CHANNEL=msedge`. It never changes
live business records.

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

## Listening and student delivery

Reading and listening share the assessment attempt and scoring engines. Preserve
shared-document ordering, pinned question/stimulus versions, and candidate-only
projections. Listening uses the configured playback policy for pause, seek,
replay, and shared clips. One recording shared across questions has one playback
budget. A recording that is missing or fails to load has an explicit recovery
state. Preserve question choices while required audio is unavailable.

The taking screen exposes save/network state and server-derived time, restores
saved answers on refresh, and flushes pending answers before submission. Results
show stored grades, estimated levels, evidence limits, explanations, and eligible
practice. Student payloads exclude answer keys, private transcripts, provenance,
reviewer notes, and unreleased feedback. Verify ownership on documents and assets.

Run `tests/student-assessment.browser.mjs` from `apps/web` for the isolated student
journey. Backend tests cover publication, pinned delivery, navigation, expiry,
scoring, ownership, and CSRF. Fixture success requires separate live verification
before making deployment or provider claims.
