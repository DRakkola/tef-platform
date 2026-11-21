# Diagnostic taxonomy rollout — 19–20 November 2026

V2 is now **active** in the configured PostgreSQL database. All 80 published legacy
exercises have V2 targets; V1 is deprecated and retained for history. The activation
and exercise migration are documented below. All 214 imported questions were
subsequently validated and published; see [the publication report](QUESTION_BANK_PUBLICATION.md).

At the initial 19 November checkpoint, V2 was staged as a draft and V1 remained
active. That staging transaction added 222 catalog entries (164 assessable leaves),
modality/task links, family descriptors and one system audit event. It did not
retag questions, update group pins, activate the release or backfill student results.

## Review in the management application

1. Open `/admin/skills?version=f8f352b8-f56f-4ed3-bf7d-e74c2fb8a8b1` or choose
   **TEF Diagnostic Micro-skills V2 · Brouillon** in the release selector.
   Metrics, search, modality filters, navigation and pagination use that release.
   V1's catalog remains separately selectable. Dotted micro-skill codes work in
   both the API and skill forms.
2. Open a supplied question, then **Métadonnées, Compétences & Qualité**. The
   **Proposition éditoriale V2** card shows the prepared targets and weights.
3. Choose **Charger les cibles proposées**. This fills only the local tag editor,
   selects the V2 catalog and leaves every target at `EDITORIAL_PROPOSAL`.
   It makes no question save and checks no review checkbox automatically.
4. Review the candidate material, alternatives, rationale, evidence and weights.
   Check the original-source warnings. Adjust the targets where needed and mark
   only the targets actually reviewed. Use the existing question save action.
   Previously pinned groups retain their old question versions until explicitly updated.

The proposal loader refuses to overwrite local question/response/tag edits, existing
manual or diagnostic assignments, changed working documents, changed target definitions,
or a source that differs from the known imported records. Manual tagging remains
available when a prepared proposal no longer fits.

Saving reviewed tags does not activate the taxonomy or publish a question. Native
publication validation requires an active release and reviewed diagnostic contexts.
V2 tags always require the diagnostic weighting contract; older authoring clients
cannot silently use legacy per-dimension weights on V2 targets.

## Source binding

`GET /api/v1/admin/taxonomy/questions/{question_id}/proposal` is admin-only. It reads
the immutable import registry and the packaged source fingerprints for the known
214-item bank. It returns explicit pending tag DTOs, the source digest, warnings,
current editor reference and applicability reasons. It performs no writes and has
no guessed fallback for new or unmatched questions.

The offline builder and endpoint share the same single-question proposal function.
Source fingerprints contain IDs/revisions/hashes, not credentials or student data.
The UI compares relevant fields and version before allowing a proposal to replace
its current local tag list. Loading is separate from saving, review and publication.

## Staging command

From `apps/api`:

```powershell
uv run python -m app.cli.stage_diagnostic_taxonomy --report <dry-run-report.json>
uv run python -m app.cli.stage_diagnostic_taxonomy --apply --verify-proposals --report <stage-report.json>
```

The default command is read-only. `--apply` stages only the draft. The helper checks
one active release, existing canonical tasks and release identity. An already matching
draft is reused without writes. An edited draft is preserved and cannot be reseeded
silently. Released versions cannot be downgraded or replaced by this command.

The seeder supports a caller-owned transaction. Before committing, staging hashes
protected questions, options, tags, material/current frozen versions, group records,
canonical import revisions, existing taxonomy records and student result/evidence
records. It rolls back if any protected data changes. Verification uses bounded
keyset pages to support Supabase transaction pooling without server cursors.

The command writes a system audit event explicitly identifying draft staging;
it does not claim a human review. No schema migration is needed.

## Configured-database evidence

The configured dry-run verified the expected bank and student records. Application
reported `committed=true`, `verified=true`, unchanged protected records and an
unchanged active release. Read-only verification found:

- 214 prepared questions present and applicable.
- 314 valid proposed tags, all unreviewed.
- No missing questions or source/target verification errors.
- Existing 214 question tags, 214 frozen question versions, 184 group versions,
  448 documents and student result/evidence rows retained unchanged.

The reports are `configured-dry-run.json` and `configured-stage.json` in the session's
`diagnostic-taxonomy-v2/rollout-2026-11-19` artifact directory. They contain counts
and digests rather than student records or database credentials.

## Local runtime and verification

The local API container was rebuilt from the existing frozen dependency lock after
its old image failed to import the declared `defusedxml` dependency. It is healthy
and serves the source-review and version-scoped API. Its local review command bypasses
startup migrations and automatic seeding; the existing separate worker/Redis services
were retained. The override file is in the operating system temporary directory as
`tef-diagnostic-review-api.override.yaml`. Cloud services were not deployed.

Browser verification used real database DTOs with intercepted API responses. Desktop
and 390px mobile checks covered release switching, explicit proposal loading and the
unresolved-answer warning. It confirmed zero question writes, no automatic review,
no page errors and no horizontal overflow. This did not simulate or claim an editorial
approval of the prepared targets.

At the staging checkpoint, activation, confirmation, actual retagging and group-version
updates were still pending. The subsequent user-requested confirmation is recorded below.
Coverage gaps in the standard still apply; missing evidence must remain calibration
rather than being called a weakness.

## Checks for this rollout

- 493 frontend tests pass across 56 files; frontend TypeScript, Oxlint and production
  build pass (existing warnings remain).
- The final targeted backend selection passed 96 tests across rollout, diagnostic,
  canonical tagging, taxonomy seeding/metadata and bank foundation behavior.
- The seven rollout cases include transaction rollback on a protected change,
  idempotence, preservation of editorial draft changes, source/document drift,
  existing/manual tag protection, role authorization and release-scoped catalog metrics.
- Targeted Ruff and Bandit pass. Existing repository-wide legacy collection/type
  findings remain; this rollout does not suppress or replace those checks.
- The inline proposal flow was checked with real configured-database DTOs and
  intercepted HTTP responses on desktop and mobile. Switching V1/V2 was verified;
  loading retains 80/20 weights without reviewing or saving them automatically.

The configured stage and browser reports are summarized in the rollout artifact
`verification.json`. The original preparation report remains dated 18 November;
its `latest_rollout` field links this newer staging state.

## User-requested target confirmation

On 19 November 2026, the user explicitly requested automatic confirmation of all
proposed targets. The source-matched batch confirmed 310 targets on 212 questions;
two questions with four matching targets had already been confirmed and were preserved.
A fresh post-commit read verified 314 reviewed targets across all 214 questions.
There were no conflicting manual edits or missing questions.

This is recorded as `USER_BULK` / `user_requested_bulk_confirmation`, with
`independent_item_review: false`, rather than as independent pedagogical review.
Per-question and batch audit records retain source fingerprints and outstanding
source flags. Changing a target in the editor clears its confirmation.

The operation verifies source/document revisions and the complete target vector,
locks working questions, increments working versions when their previous revision
is frozen, and commits the batch transactionally. Content, answers, frozen question
and group versions, documents, other questions' targets, and student result/evidence
records are protected by before/after digests. All matched after this operation.

At the confirmation checkpoint all 214 questions remained drafts, V1 was active,
and V2 was a draft. No activation, publication, or group-version updates occurred
in that confirmation operation. The later activation is recorded below.
The nine source-review flags and existing coverage limitations remain applicable.

Reports: `diagnostic-taxonomy-v2/auto-confirm-2026-11-19/{dry-run,applied,post-commit-verification}.json`
in the session artifact directory. The reusable command defaults to a dry run:

```powershell
uv run python -m app.cli.confirm_diagnostic_targets --actor-id <active-admin-uuid> --report <report.json>
# Add --apply only when confirmation is explicitly authorized.
```

## Focused question-management workspace

The former combined metadata page is replaced by five focused views: Question,
Aperçu, Compétences, Réglages, and Qualité. The existing `tab=metadata` URL still
opens Compétences. Desktop uses accessible tabs; small screens use a labelled view
selector. Local question edits survive navigation.

Compétences shows assigned targets, their importance, and confirmation status.
Catalog search and detailed justifications open in separate sheets. Technical
identifiers and evidence classifications are disclosed only on demand. Bulk
confirmation is labelled "Confirmée en lot". Adding a target preserves existing
weights; totals and justifications must be valid before confirmation.

Réglages contains task family, estimated level/difficulty, exercise points, and
associated groups. Cognitive operation and penalties are under advanced settings.
Qualité contains the editorial checklist, retained source warnings, and explicit
server audit results with links to the appropriate workspace. Unsaved changes
invalidate the local audit report and prevent auditing a stale saved version.

Browser verification used fresh post-confirmation database DTOs and intercepted
HTTP responses on desktop and 390px mobile. It verified navigation, preserved local
weights, source warnings, and blocked stale audits, with no page errors, horizontal
overflow, or database writes. Screenshots and `ui-verification.json` accompany the
confirmation reports. The UI changes are local repository changes; no cloud
deployment was performed.

Verification for this confirmation and redesign: 497 frontend tests and 79 relevant
backend tests passed; frontend TypeScript, production build, and Oxlint passed
(existing warnings remain). Ruff and Bandit pass for the new confirmation modules.
The existing shared `admin/service.py` still has unrelated broad-exception/import
lint findings; these checks were not suppressed or weakened.

## Activation and legacy exercise migration — 20 November 2026

The user reported `ERR_DIAGNOSTIC_RELEASE_INACTIVE` during question validation,
then explicitly requested V2 activation and migration of the 80 exercises still
using V1. The catalog integrity preflight had zero errors. The migration mapped
the actual prompts, passages, and answer alternatives, rather than assigning
broad legacy families to arbitrary V2 leaves.

Ten missing micro-skills were added for pronominal and infinitive participle
agreement, indefinite quantifiers, combined object-pronoun order, adjectival
prepositions, expletive ne, absolute participial clauses, compound relatives,
mixed conditionals, and hypotheses with inversion. V2 now has 232 entries:
174 assessable leaves and 58 containers. Existing V2 skill identities and the
314 imported-question assignments were retained.

All 80 legacy exercises (40 grammar, 40 vocabulary) were migrated to 95 weighted
assignments across 43 distinct leaves. Each vector sums to one and has one primary
target. Single-target exercises use 100%; fifteen exercises use 80/20. Every
mapping carries a content-specific rationale and an explicit `USER_BULK`
confirmation, without claiming independent item review.

The reusable CLI defaults to a full rehearsal followed by rollback:

```powershell
uv run python -m app.cli.activate_diagnostic_taxonomy --actor-id <active-admin-uuid> --report <report.json>
# The explicitly authorized application adds --apply.
```

Its fixed manifest is `apps/api/app/modules/admin/seed/legacy_exercise_v2_targets.json`.
Content and source fingerprints reject intervening edits. The transaction extends
only the expected draft, locks affected exercises, preserves existing frozen
versions, snapshots missing prior versions, advances the working exercises to v2,
creates new content snapshots, replaces their skill assignments, and records old
and new vectors in immutable audits. It then activates V2 and deprecates V1 using
the existing taxonomy lifecycle service. Verification checks protected content,
historical attempts/results, and stored targets before committing once.

Published exercise status, prompts, answer keys, points, and explanations are
unchanged. Existing attempts, evidence, mastery rows, and frozen snapshots were
not rewritten. The imported questions were not published and group pins were
not advanced. New exercise evidence carries the V2 weighting contract, weighted
points, delivered version, rationale, and document cluster; repeats or questions
sharing the same passage do not count as independent documents.

Seven pre-existing exercise content issues were retained as review notes in the
manifest, reports, and audits, including alternative valid answers, optional
expletive ne, and inaccurate context/title wording. Retagging is not an answer-key
or editorial-quality approval.

The full configured-database rehearsal and committed rollout both passed their
protected-record checks. Reports are under the session artifact directory's
`diagnostic-taxonomy-v2/activation-2026-11-20/`: `preflight.json`,
`exercise-rehearsal.json`, `applied.json`, and `post-commit-verification.json`.
The original 214-question rehearsal also confirmed that activating V2 removes
the taxonomy publication blocker from every question's skill validation.
Authoring catalog exports still default to draft templates; activation is an
explicit runtime lifecycle action. Startup seeding preserves the active managed
release and does not reactivate V1.

Post-commit checks found zero inactive working-question tags and zero inactive
published-exercise tags. All 80 exercises remain published at version 2, and their
content fingerprints still match the pre-migration source. The representative
question's full validation returned no errors. Live local API metadata and catalog
requests returned HTTP 200 with V2 active, 232 entries, and 174 assessable targets.
The final focused backend run passed 55 tests, including atomic rollback,
idempotence, preservation of historical version references, source-drift rejection,
administrator authorization, weighted evidence, and repeat-source clustering.
Targeted Ruff, formatting, and Bandit also passed. These checks did not publish
the imported questions or rerun their persisted quality reports automatically;
the management page's Audit Qualité action refreshes a previous report.
