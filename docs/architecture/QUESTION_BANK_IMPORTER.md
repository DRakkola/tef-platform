# Portable question-bank importer

The replacement importer accepts `tef.bank.v2.1.0` with canonical catalog
`tef.canada.catalog.v2.1.0`. It preserves the original records and imports working questions
as **drafts**. It never publishes content, creates attempts, queues AI evaluation, downloads
external media, or converts practice results into official TEF scores.

The entry point is `app.cli.import_question_bank`. The packaged contract is in
`apps/api/app/modules/admin/bank_contract`; the versioned documentation validator delegates
to it. Backend runtime dependencies and their lockfile include the contract libraries.

## Commands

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

The current UI still needs the planned renderer/editor changes for grouped documents,
image-based choices, gap controls and production tasks. Canonical response configurations,
option blocks, selectors and rubrics are preserved for that integration; the importer
does not make the old player support them automatically.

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

## Report and verification

Reports include counts, a deterministic package fingerprint, create/revise/reuse action
counts when a database was checked, error/warning occurrence counts, and at most 500
detailed issues. Errors take priority over warnings in the detail limit. Repeated readiness
warnings describe occurrences across records/fields, not that many distinct questions.

The prepared bank has passed offline validation and a complete isolated in-memory SQLite
import with foreign keys enabled and in-memory private storage: 214 draft questions,
184 groups, 261 stimuli, 48 assets and 708 registered revisions. A second import reused all
708 revisions with no new uploads. Known source readiness issues remain, including one
unresolved answer and 72 missing explanations.

The subsequent user-authorized import into the configured PostgreSQL database committed
successfully on 17 November 2026, after applying migration 0049. Verification confirmed all
708 canonical records, all 214 undelivered drafts, exact taxonomy tags/weights, all 184 public
preview privacy boundaries, and all 48 private asset downloads/checksums. The bucket is
private and a representative anonymous public download was denied. Preexisting bank
metadata was unchanged. Total stored stimuli are now 448 (261 imported plus 187 existing),
and media assets are 52 (48 imported plus 4 existing). No content was published.

Tests cover all nine response types, strict package validation, authorization, active
taxonomy, idempotency, revision conflicts, local-edit protection, historical previews,
storage rollback, lost commit acknowledgement, actual migration upgrade/downgrade and
database immutability. The configured import also exercised real PostgreSQL and private
object storage successfully. Rollback tests remain isolated; no live-data downgrade was run.

Recorded checks on 17 November 2026: the final importer/scoring/migration selection passed
50 tests; the broader backend run passed 840 tests with 8 skips and the same five legacy
`SubSkill` collection errors. New importer modules pass Ruff, targeted Bandit and a focused
type check with untyped function bodies checked. Repository-wide typing and legacy
broad-exception lint findings remain. The dependency audit reports 39 findings across six
existing package versions; those versions were unchanged by the importer dependency update.
The complete repository quality gate is not green. The database migration/import is
complete; application UI integration and release-gate cleanup remain pending.

```powershell
uv run pytest tests/test_bank_importer.py tests/test_bank_import_scoring.py tests/test_question_bank_migration.py tests/test_question_bank_foundation.py tests/test_question_v2_scoring.py -q
```

Next integration: expose this service through an authorized background import workflow
when updating the existing management UI. Keep package uploads private, validate extraction
if archive support is added, and keep expensive import work outside HTTP request handling.
