# Question-bank database and API foundation

Working storage, API, import and authoring reference. Apply the current Alembic
head for the target release. Use the sections below for current behavior.

## Data model

Migration `0048_question_bank_groups`, following `0047_guest_sessions`, is additive:

| Storage | Responsibility |
| --- | --- |
| Existing `stimuli` | Working document plus structured blocks, student presentation, portable identity and private metadata |
| `stimulus_versions` | Append-only complete document snapshots |
| Existing `questions` / `question_versions` | Existing question, option, skill-tag and scoring model; private portable payload and identity added to the working question |
| `question_groups` | Working activity, modality, instruction, classification and assembly policy |
| `question_group_stimuli` | Ordered documents pinned to exact internal stimulus versions |
| `question_group_questions` | Ordered questions pinned to exact internal question versions |
| `question_group_versions` | Append-only, self-contained activity snapshots, including copied question and stimulus snapshots |
| `question_bank_sources` | Immutable bibliographic source revisions |
| `question_bank_assets` | Immutable portable asset revision to private `media_assets` mapping |

One document can support several independently scored questions. A question can belong to
several groups. Each group controls its own document and question order. Composite foreign
keys prevent attaching a version belonging to another question or document. Unique
constraints prevent repeated members and display positions.

The migration snapshots existing stimuli as internal version 1. It does not rewrite
existing questions, answers, attempt snapshots or skill assignments. Existing assessment
assembly and scoring remain in place. `KEEP_TOGETHER`, `MAY_SPLIT` and `UNKNOWN` are stored
authoring policies; assessment assembly must enforce them before group delivery is enabled.

Database triggers prevent changes or deletion of new source, asset, stimulus and group
snapshots. Account deletion may clear snapshot author attribution while preserving frozen
content. Existing `question_versions` retain their legacy lifecycle behavior; group versions
copy their complete payload so that subsequent legacy operations cannot change an older
group preview. An existing editor edit of a pinned draft advances its working revision.

## Portable contract and mapping

The prepared rich bank uses `tef.bank.v2.1.0`, catalog `tef.canada.catalog.v2.1.0`, and
presentation `tef.stimulus.presentation.v1.0.0`. The exact schema, catalog and extensions are
retained in [the versioned contract](../data-standard/v2.1/TEF_CANADA_DATA_STANDARD.md). The original 2.0
specification and example tests remain separately available.

The HTTP authoring schemas are application contracts, not the portable file envelope.
The replacement importer will translate between them:

| Portable data | Application mapping |
| --- | --- |
| Entity `id`, `revision` | `external_id`, `source_revision`; internal UUIDs are assigned separately |
| Stimulus `blocks` | `content_blocks`, preserving audiences and local identifiers |
| Stimulus `student_presentation` | Typed public presentation; also projected to legacy Markdown fields for the current UI |
| Stimulus `editorial_title` | Private working `title` |
| Stimulus provenance | `provenance_payload` |
| Other stimulus envelope fields | Private `source_metadata` bundle preserving original `source_metadata`, `review`, `content_subtype`, and schema/catalog binding without flattening or dropping them |
| Question source record | Complete private `bank_payload`, in addition to resolved runtime columns/options/tags |
| Question response and answer specifications | Explicit conversion to existing response/scoring model; never infer an unsupported interaction from its task label |
| Question skills | Resolve canonical taxonomy codes to existing skill UUIDs and preserve roles/weights |
| Group members | Resolve portable revision references to exact internal version IDs and retain input order |
| Group source envelope | Private `source_metadata` bundle retaining review, provenance, original metadata and contract binding |
| Sources | Full immutable source snapshot in `question_bank_sources` |
| Assets | Validate bytes and manifest, use server-generated private storage keys, then register the revision in `question_bank_assets` |

Internal `version` and portable `source_revision` are independent. An editor can make
several internal revisions while preparing one source revision. Current question, stimulus
and group identities have unique external IDs; their revision history is stored in snapshots.
The importer must search the full history for `(external_id, source_revision)`, compare
canonical content, and reject conflicting reuse. Migration 0049 and the CLI importer now
implement that registry. There is no HTTP import endpoint yet.

The new group write API accepts exact internal version numbers or resolves current versions
when omitted, and freezes the result. For portable imports, the importer must always resolve
and pass explicit versions. Private snapshots retain all authoring information; a public
preview uses a separate allowlist and excludes keys, explanations, skills and editorial
metadata. Target selectors are checked against candidate-visible blocks in the pinned group.

## Management API

All routes require administrator authorization and use the `/api/v1/admin/content` prefix.
Existing create/list/get stimulus and question endpoints continue to work.

| Method and suffix | Behavior |
| --- | --- |
| `PATCH /stimuli/{id}` | Validated revision; requires `expected_version` |
| `GET /stimuli/{id}/versions` | Paginated private stimulus history |
| `POST /question-groups` | Create activity and frozen initial version |
| `GET /question-groups` | Paginated current group versions |
| `GET /question-groups/{id}` | Current private group snapshot |
| `PUT /question-groups/{id}` | Replace working activity and append version; requires `expected_version` |
| `GET /question-groups/{id}/versions` | Paginated private history |
| `GET /question-groups/{id}/versions/{version}` | Exact private snapshot |
| `GET /question-groups/{id}/preview?version=1` | Admin-only preview with a student-shaped response |

Stale revisions return 409. Missing members, incompatible modalities/tasks, private targets
and invalid references are rejected. Collections accept `page` and `page_size` (maximum
100). Authoring payloads are bounded: 1 MiB per stimulus/question payload or group request,
4 MiB per frozen group bundle, 16 stimuli and 100 questions per group.

These groups are authoring records. There is no group publication endpoint or new student
delivery route. The preview is not an attempt and must not be used to bypass server-side
exam timing, permissions, snapshot pinning or feedback-release rules. Media binaries stay
outside PostgreSQL. Management previews now resolve declared `assets/` aliases through
the admin-only stimulus asset endpoint into short-lived private storage URLs. The rich
renderer disables raw HTML and restricts image sources to those declared aliases.
See [management UI](QUESTION_BANK_FOUNDATION.md) for the editing and preview workflow.

## Apply and roll back

Run from `apps/api` against an explicitly selected staging database first. Check database
target and take the normal backup before applying. On Supabase, use the session connection
through `DIRECT_DATABASE_URL` for Alembic; never put credentials in this document or shell
output.

```powershell
uv run alembic current
uv run alembic upgrade 0048_question_bank_groups
uv run alembic current
```

Verify the existing question editor, student previews, attempts and protected group API in
staging before production deployment. Deployment currently runs `alembic upgrade head`
automatically, so deploying this code will apply this migration.

```powershell
uv run alembic downgrade 0047_guest_sessions
```

Downgrade removes new group/source/asset/stimulus-version records and added portable/rich
fields. Existing questions, options and attempts are retained. Export any new bank data
before downgrading; rollback does not reconstruct removed feature data. Deploy the older
compatible application after downgrade.

## Verification and remaining sequence

Hermetic tests exercise actual SQLite upgrade/backfill/downgrade, append-only triggers,
composite foreign keys, preserved legacy records, authorization, revision conflicts,
historical previews and private/public separation. PostgreSQL DDL was initially rendered
offline. The subsequent configured import exercised PostgreSQL and private object storage
successfully: all 708 canonical revisions matched their inputs, all 184 public previews
passed privacy validation, and all 48 downloaded chart assets matched their manifests.
Preexisting bank metadata was unchanged.

Recorded verification on 17 November 2026:

- 24 foundation/migration tests passed; the final combined foundation, lifecycle, contract,
  student-flow and production-readiness selection passed 66 tests.
- The wider compatibility selection passed 160 tests before the last additional cases.
- The full backend attempt ran 792 passing tests and 8 skips, with five collection errors
  from existing `SubSkill` imports. Its one failure was the table inventory assertion;
  that test now requires the seven new tables and passes in the final selection.
- All 64 portable-contract regression tests passed. The prepared 261 stimuli and 214
  question payloads passed typed validation; the full prepared file passed ingest validation
  with existing readiness warnings. This is not a delivery-readiness approval.
- Ruff passes for the new modules, migration and tests, and the other touched model,
  serializer, lifecycle and application-registration files. Targeted Bandit checks pass.
  The existing admin schema/service files retain 11 pre-existing broad-exception lint
  findings. Mypy reports 41 findings in existing imported modules and none in the four
  new model/schema/service/router modules. The whole repository quality gate is not green.

The management UI now supports shared document editing, ordered groups, pinned revisions,
historical previews and rich candidate displays. This does not replace student attempt delivery.
Next: adapt the student renderer; wire group-aware assessment
assembly and attempt snapshots; then review the imported drafts for publication.
Retire old importers after the replacement path passes those checks. Unreviewed
questions and unresolved source keys remain draft; this migration does not grant readiness.

## Importer commands

Run from `apps/api`. Replace the file paths and administrator UUID with real values.

```powershell
# Default: validate the package locally. No configured database or object store is loaded.
uv run python -m app.cli.import_question_bank BANK.json --package-root PACKAGE_DIRECTORY --report dry-run.json

# Add read-only database checks for conflicts, active taxonomy and canonical task/skill links.
uv run python -m app.cli.import_question_bank BANK.json --package-root PACKAGE_DIRECTORY --check-database --report database-check.json

# Explicitly import into the configured database/private object store.
uv run python -m app.cli.import_question_bank BANK.json --package-root PACKAGE_DIRECTORY --commit --actor-id ADMIN_UUID --report imported.json
```

The installed project also exposes `import-question-bank`. Module invocation works in the
current source checkout and runtime image without installing the project as a distribution.
`--commit` requires an active administrator resolved server-side from the database. It is
mutually exclusive with `--check-database`. CLI reports are private authoring artifacts.
stdout contains the JSON report; application logs in database modes go to stderr.

Exit status 0 means the requested mode passed, 1 means validation/import failed, and 2 means
invalid CLI arguments or failure to save the requested report file. Always inspect
`committed` and `transaction_outcome` to determine database outcome. Saving a report can
fail after a successful commit; the report is still printed to stdout. The source bank
cannot be used as the report output path.

## Validation and projections

The importer checks duplicate JSON keys, non-finite numbers, exact version bindings,
JSON Schema, cross-record references, block/gap/option identifiers, selectors, answer
contracts, activity profiles and canonical taxonomy codes. Readiness warnings are retained
as warnings so incomplete content can be staged for editing. They do not grant publication
readiness. A missing answer stays null; it is never inferred from explanations or labels.

Every question and stimulus revision currently needs an activity context in the package.
Include historical group revisions when importing a historical bundle. This provides the
task and modality needed by the current application model. A stimulus shared across
incompatible module modalities, or one question revision assigned incompatible tasks,
is rejected explicitly. No records are silently dropped to make a package fit.

Portable IDs/revisions are distinct from internal UUIDs/version counters. A question's
response type is taken from its response contract; canonical task defaults do not replace
it. Skill codes resolve against the canonical source taxonomy v1, its assessable leaves,
roles, dimension weights, applicable tasks and modalities. The importer never reseeds or
modifies the taxonomy to accommodate a file. After a taxonomy upgrade, archived V1 can still
resolve source tags for draft staging. The importer emits `ARCHIVED_SOURCE_TAXONOMY`;
publication requires tags from the active release. Diagnostic enrichment is a
separate reviewed authoring operation; see [Diagnostic taxonomy V2](../data-standard/DIAGNOSTIC_TAXONOMY_V2.md).

The adapter's explicit task map is `TASK_MAP` in `bank_package.py`. The `CE_ADMIN_PRO`
family selects professional or administrative document tasks by checking all attached
skills against the canonical seed. When both fit, it selects professional. The prepared
bank uses both mappings. This application mapping does not mark a pending source
classification as reviewed.

An explicit override applies to that portable task family and is validated normally:

```powershell
uv run python -m app.cli.import_question_bank BANK.json --task-map CE_ADMIN_PRO=administrative_document
```

Original source, asset, rubric, stimulus, question and group records are retained with their
schema/catalog binding in the immutable registry. Runtime columns/options/tags are separate
projections. Rich candidate presentations are preserved separately from private source
blocks and metadata. Sources and rubrics remain authoring snapshots; rubric storage does
not introduce a new evaluation engine.

All nine response types have explicit mappings: single choice, multiple choice, matching,
ordering, gap fill, short text, long text, spoken response and interaction. The reusable
assessment strategy registry recognizes imported scoring payloads and preserves exact or
partial unit scoring, alternative accepted sequences and text-normalization rules. Option
UUIDs map back to stable source option IDs. Invalid submissions cannot earn partial points.
Unresolved keys and whole production tasks remain pending evaluation. Legacy questions
continue through their existing strategies.

Canonical response configurations, option blocks, selectors and rubrics remain
preserved in imported records. Verify each response format through its current
authoring and student entry points before enabling delivery.

## Assets and size limits

Binary content stays in private object storage. Assets must use safe relative `PACKAGE`
paths beneath `--package-root` (default: the bank file's directory). Absolute paths,
traversal, escaped paths outside the root and remote locators are rejected. Package paths
are never used as server object keys. Upload keys and filenames are generated server-side.

The importer reads bounded byte snapshots, verifies SHA-256 and byte size, validates MIME
signatures and the passive SVG subset, and checks supported SVG/WAV metadata against those
same bytes. SVGs cannot contain scripts, event handlers, external references, CSS or active
objects. PNG/JPEG and supported audio containers receive the shared upload signature
checks. Existing assets reused during commit are also checked for private metadata and
matching stored bytes. Missing storage objects cause an error rather than a silent success.

Limits: 32 MiB bank JSON; 10 MiB per asset; 256 MiB total asset bytes; 10,000 records per
collection. Foundation limits also apply: 1 MiB authoring payloads, 4 MiB frozen groups,
16 documents and 100 questions per group. Database field limits are checked where projected
metadata would otherwise exceed them. Original text is never silently truncated.

## Revision identity and transactions

Migration `0049_bank_import_registry`, in
`0049_question_bank_import_registry.py`, adds `question_bank_revisions` after
`0048_question_bank_groups`. The model module is already registered with Alembic. Apply
migrations through 0049 to an explicitly selected staging database before database modes:

```powershell
uv run alembic upgrade 0049_bank_import_registry
```

An imported identity is `(entity_kind, external_id, source_revision)`. Its stored hash
covers canonical content plus schema/catalog versions, independently of the editable
working row. Identical reimports reuse revisions and assets. Reusing an identity for
different content is a conflict. Previously unknown older revisions cannot be appended
behind a newer registered revision; include histories in ascending revision order during
the initial import (input array order itself does not matter).

Changing a task override or modality interpretation cannot silently remap an already
registered snapshot. The read-only plan reports `PROJECTION_MAPPING_CONFLICT`; provide a
new source revision for a changed mapping. Each import audit event retains the original
export ID, timestamp, purpose and schema/catalog binding as well as its fingerprint.

New source revisions preserve the internal working identity and append internal snapshots.
The importer refuses to overwrite locally edited working content, non-draft/delivered
questions, or external IDs owned by unregistered local records. Historical question
snapshots pin the correct primary document revision, even when several revisions of the
same document appear in the package. Existing group previews remain unchanged.

Commit rechecks the plan in one database transaction, serializes PostgreSQL importer runs
with a transaction advisory lock, locks affected working rows, validates the administrator
and taxonomy, and writes all entity revisions, memberships and an audit event together.
Database unique constraints and append-only triggers enforce registry identity and
immutability. Only clearing attribution after account deletion is allowed.

Storage cannot participate in a PostgreSQL transaction. New objects are uploaded before
database commit and compensated after rollback; cleanup verifies that the database does
not reference them before deleting. `cleanup_failed_keys` lists retained objects needing
reconciliation. If commit acknowledgement is lost, a durable audit event can confirm the
commit. If the outcome cannot be checked, `transaction_outcome` is `unknown` and uploaded
objects are retained. A hard process crash can leave unreferenced objects; reconcile those
against database media records before deleting them. Committed assets must not be removed
merely because the CLI lost its connection.

Downgrading to 0048 removes the registry while preserving imported content. That loses
import identity/conflict history, so later reimports must stop until the registry is
restored. It is not a bank-content undo command. The foundation downgrade has additional
data-loss implications described in [the migration guide](QUESTION_BANK_FOUNDATION.md).

## Entry points

The question bank has three navigation tabs:

- `/admin/questions`: existing question table and editor.
- `/admin/questions/groups`: paginated, searchable groups. Open a group or create one.
- `/admin/questions/documents`: paginated, searchable shared document library.
- `/admin/media?tab=listening`: create and edit private monologues or dialogues,
  generate audio in the background, and preview the automatically attached audio.
  A question's editor links directly to its transcript.
- `/admin/ai-jobs`: monitor listening audio, question generation, and student AI
  feedback across the platform. Admins can cancel queued content jobs and retry
  eligible failed or cancelled content jobs using their saved inputs. Student
  feedback retains its existing access and credit workflow.

## Listening authoring and modality filters — 28 November 2026

Question filtering accepts `modality` on `GET /api/v1/admin/content/questions`.
The task modality takes precedence; unclassified questions use their stimulus
modality. Both rows and totals are filtered before pagination. The table discards
obsolete responses after a filter switch and clears selections on modality changes.

In **Médias & Audio → Transcripts d’écoute**, select a listening document or create
a new transcript. Saving creates a version with a `REVIEW_ONLY` transcript and
invalidates stale audio on that new version. Generate from the saved version,
the worker automatically attaches the recording and advances linked draft questions
and draft-only groups to new frozen revisions. Attachment fails if the transcript
changed during generation. Historical group revisions, published questions and
existing attempts retain their pinned versions. Listen to the preview before
publication. In dialogue mode, paste one turn per line using `Speaker 1: Text`
and repeat the same label for each turn by that speaker. The wizard saves ordered
turns and lets authors select the voice, age, accent, tone, register, pace, and oral
markers per speaker. A job
freezes the resolved profiles and audio input before generating turns sequentially
with a consistent voice per speaker and assembling a single WAV. Gemini rate limits
trigger bounded retries of the affected request without replaying completed turns. The
wizard supports up to six speakers and 40 turns. Multi-excerpt documents use the
structured document editor.

Audio is generated by a Celery task and stored as a private media asset. Jobs and
their input snapshot/status live in PostgreSQL, with sanitized terminal failures
and duplicate active-job prevention. Preview URLs expire; no API key or storage
object key is returned to the browser. Generated audio records actual checksums,
duration and Gemini provenance. Attachment never publishes a question or group.

Portable listening batches with entirely unresolved audio manifests can be loaded
as authoring drafts using `import_question_bank --allow-pending-audio`. This option
preserves question/transcript/group relationships while deferring binary uploads;
it never fabricates a media asset. Missing declared files and invalid checksums
still fail. Legacy taxonomy tags are retained as source metadata on drafts and
require review against the active taxonomy before publication.

Deployment requires `uv run alembic upgrade head` from `apps/api` (migration
`0056_listening_audio_jobs`), an API/worker restart, the server-side
`GEMINI_API_KEY`, and the existing Redis/Celery and private storage configuration.
`GEMINI_TTS_MODEL` defaults to `gemini-3.8-flash-tts`; the adapter uses the documented
[Gemini speech generation API](https://aistudio.google.com/docs/speech-generation).
The UI identifies generation as using the project's quota and possibly incurring
charges. Automated verification uses mocked provider calls and real WAV fixtures;
it does not incur generation charges or certify narration quality.

In the same workspace, **Importer et transcrire un audio** accepts WAV and MP3
files up to 10 MiB and 10 minutes. It creates a draft and queues a transcription
using the private source audio. The resulting transcript is `REVIEW_ONLY`.
Authors can preview the original and correct the transcript while keeping that
recording attached to the draft. The worker uses the existing `GEMINI_API_KEY`
and `GEMINI_TRANSCRIPTION_MODEL`, which defaults to `gemini-3.8-flash`.

Listening generation and transcription use the `listening_audio` Celery queue.
Default workers consume it alongside the existing `celery` queue. For a dedicated local worker,
use `uv run celery -A app.core.celery_app:celery_app worker --pool=solo
--concurrency=1 --queues=listening_audio`; it consumes only listening audio jobs.

When running Compose, inspect and restart the Compose worker rather than a host
worker using a different `.env` broker. Compose uses Redis database 1 for the
broker and database 2 for results; the auth/cache connection uses database 0.
Use `docker compose exec api celery -A app.core.celery_app inspect registered`
to verify that the API's worker registers `tasks.run_listening_audio_job`.
New worker tasks require `docker compose restart celery-worker`; the API's
development hot reload does not reload the Celery worker.

Browser verification: from `apps/web`, run
`node tests/listening-authoring.browser.mjs` against the local frontend. It checks
transcript saving, generation/preview/attachment, mobile overflow and question
modality filtering with intercepted API fixtures and no real writes.

The existing question editor and quick-preview sheet use the bank preview for
imported questions. Non-bank questions retain their existing preview. An imported
question also links to its associated groups and its shared document editor.

## Shared documents

The editor separates the management title, structured source and curated candidate
Markdown. It renders GFM tables and document-specific typography, private charts
with an enlarged view, and declared audio assets. Raw HTML and arbitrary image URLs
are blocked. API asset resolution returns portable aliases and presigned URLs,
without returning storage object keys or private manifests.

Existing curated Markdown is never regenerated automatically. A source block can
contain editorial text deliberately excluded from the display. Source changes
therefore require an explicit consistency check against the candidate display.
New/plain documents can compose their first display from candidate source blocks.
Private blocks are excluded from that composition. The source editor preserves
block, field, gap and asset identities while editing their existing contents.

Saves use `expected_version` and preserve provenance and source metadata by omitting
them from the PATCH. A conflict retains the local draft until the administrator
explicitly reloads. Saving a shared document creates a new local version; existing
groups continue to use their pinned versions.

The source editor can edit existing typed blocks and add paragraphs. New media
uploads and arbitrary structured-block builders are outside this change.

## Group composition and preview

Administrators can add/remove/reorder documents and questions, edit the shared
instruction and document labels, choose the assembly policy and pin member
versions. Adding an existing question includes its saved document context for
review. The server checks modality, task compatibility and referenced public
blocks. Updating to a member's current version is an explicit action.

Group saves preserve classification, presentation and source metadata. Historical
group previews remain available and render their frozen member versions. The
composition preview uses the saved group; unsaved composition edits are identified
as such. The question editor's preview overlays only its current prompt/options
onto saved group context and clearly identifies this distinction.

Public previews allow local interaction with all nine standard response types.
They exclude answer keys, correctness flags, explanations, rubrics, taxonomy and
editorial metadata. Oral previews explain the session task; they do not create
recordings, sessions, answers or attempts. Correction stays in a separate admin tab.
Imported choice editing keeps option UUIDs and updates the portable choice map/key.
Imported non-choice configuration is preserved and previewed; its advanced response
configuration remains read-only in the existing question editor.

## API additions

- `GET /api/v1/admin/content/question-groups` supports `search`, `modality`,
  `question_id`, `stimulus_id`, `page` and `page_size`; membership filters use the
  current group composition.
- `GET /api/v1/admin/content/stimuli/{id}/assets?version=N` resolves declared assets
  for that exact frozen stimulus version. It is admin-only and paginated (max 100).
  Signed URLs expire after 300 seconds and the UI refreshes them.
- The public group preview includes an explicit candidate-only response configuration,
  neutral document references and option document targets for chart choices.

## Question review, validation, scoring, and revisions

`QuestionValidationEngine` checks structure, answer/option consistency, stimuli,
taxonomy, difficulty, distractors, provenance, and duplication. Blocking findings
prevent review/publication. Warnings and information stay visible for editorial
review. `validate_and_persist` records the report for audit. A shared-document gap
can supply the question context only when its public block, stimulus revision,
and gap identity resolve exactly. Missing/private context stays blocked.

The admin lifecycle is draft/rejected → in_review → approved → published, with
withdraw/reject, archive, fork, and draft-version actions. The content API under
`/api/v1/admin/content/questions` exposes `submit-review`, `approve`, `reject`,
`revert-draft`, `publish`, `archive`, `create-draft-version` (`new-version` alias),
`fork`, `versions`, `versions/{version_number}`, `published-version`, and `history`.
Lifecycle mutations require admin authorization and cookie CSRF protection.

The working question and its `QuestionVersion` snapshots have separate roles.
Approved and archived content requires a new draft. Published content remains
editable until its revision has a durable reference. Assignment, import registry,
group, delivered item, or answer references pin the revision. Pinned published
content rejects an in-place edit. A pinned draft advances its working revision
before edits. Check `expected_version` and `expected_updated_at` for concurrent
modification. Branching freezes the prior revision and pins legacy unversioned
assessment assignments before incrementing the draft. Forking creates a new UUID
and version 1 with explicit source lineage. Archive retains history.

Use the reusable assessment strategy registry for choice, matching, ordering,
gap, text, and production response contracts. Score the delivered snapshot,
including its option identities, accepted alternatives, normalization and partial
unit rules. Invalid answers cannot earn partial credit. Pending production tasks
await the applicable human/AI evaluation. Historical results and evidence remain
bound to their original versions and taxonomy.

Publication validates the active taxonomy and current answer/document revisions.
Automated validation records its actual method and actor. It does not establish
independent editorial review or official score calibration.

## Authoring verification

Exercise import dry-run/commit/retry, asset compensation, projection conflicts,
local edit protection, frozen previews, publication, scoring, and student privacy
through existing API tests. Run the frontend question-bank and listening authoring
fixtures at narrow and wide widths. Verify live media/provider behavior separately
from intercepted fixtures. Refer to the API source for exact field constraints.
