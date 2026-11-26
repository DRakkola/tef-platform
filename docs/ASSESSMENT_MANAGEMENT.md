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
