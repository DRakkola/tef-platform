# Question-bank management UI

Implemented on 18 November 2026. This extends the existing admin application and
uses the versioned question-bank API. It adds no migration and performs no live
content import, publication or assessment-delivery change.

## Entry points

The question bank has three navigation tabs:

- `/admin/questions`: existing question table and editor.
- `/admin/questions/groups`: paginated, searchable groups. Open a group or create one.
- `/admin/questions/documents`: paginated, searchable shared document library.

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

## Verification

- All 54 frontend test files pass: 482 tests, including document-source separation,
  stale-write preservation, group order/pins, safe Markdown/assets and response controls.
- TypeScript compilation and production build pass. Oxlint passes with warnings;
  async form initialization retains two `set-state-in-effect` advisories.
- The combined bank foundation, importer, lifecycle, scoring and migration selection
  passes 88 backend tests. Ruff and targeted Bandit checks pass.
- Targeted Mypy has no findings in the new bank modules. It still encounters 41
  existing findings through imported modules, so the repository-wide gate is not green.
- Desktop and 390px mobile browser checks exercise group navigation, rich previews,
  private chart rendering and a versioned document save against mocked APIs. No
  page errors, horizontal overflow or live database writes occur.

Production deployment and group-aware student assembly/delivery are separate work.

## Diagnostic taxonomy review

The taxonomy browser now scopes its metrics/list/navigation to the selected release
and pages through larger catalogs. Choose V2 as a draft to inspect its 164 assessable
targets separately from the active V1 catalog. Existing imported questions offer a
source-bound **Proposition éditoriale V2** card in the metadata tab. Loading its targets
modifies the local editor only; review and saving remain explicit.

See [diagnostic rollout](DIAGNOSTIC_TAXONOMY_ROLLOUT.md) for the source guards, configured
staging verification and current review instructions. No existing question assignments
or student results were changed by staging.
