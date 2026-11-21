# Question-bank database and API foundation

Status: migrations 0048 and 0049 are applied to the configured PostgreSQL database. On
17 November 2026, the prepared reading bank was imported as drafts: 214 questions,
184 groups, 261 new stimuli and 48 chart assets. The existing UI remains the current editor
and student player; its group-aware editing and rendering integration remains pending.

The [new CLI importer](QUESTION_BANK_IMPORTER.md) is now implemented with migration 0049
for its immutable import registry. Following the isolated rehearsal, the configured import
was committed and verified against the original records, taxonomy and private asset bytes.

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
retained in [the versioned contract](../data-standard/v2.1/README.md). The original 2.0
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
See [management UI](QUESTION_BANK_MANAGEMENT.md) for the editing and preview workflow.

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
