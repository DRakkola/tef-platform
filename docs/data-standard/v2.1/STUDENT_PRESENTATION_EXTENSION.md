# Student document presentation extension

Bank version: `tef.bank.v2.1.0`. Catalog: `tef.canada.catalog.v2.1.0`.
Presentation version: `tef.stimulus.presentation.v1.0.0`.

This extension adds a derived, learner-facing `student_presentation` to every stimulus.
It does not replace the structured source `blocks`. The accompanying schema and catalog
are the exact version binding for this export, extending the base standard and project
taxonomy binding retained in this directory. Consumers must explicitly support this
version; the old renderer/importer has not been modified.

## Fields

| Field | Contract |
| --- | --- |
| `version` | Exact presentation contract version |
| `format` | GFM; raw HTML is disabled |
| `document_type` | Versioned template code from `catalog.document_presentations` |
| `markdown` | Authoritative student-facing body, already excluding private blocks |
| `source_block_ids` | Audit linkage to source blocks; not instructions to reconstruct their entire original text |
| `gap_tokens` | Stable gap ID, exact Markdown token, and the original visible placeholder |
| `asset_refs` | Generated/attached asset revisions used by this presentation |
| `data_basis` | SOURCE_TEXT, SOURCE_VALUES or ILLUSTRATIVE_TREND |

The renderer selects the document template, parses safe Markdown, and displays the result
inside `source-document doc-{document_type}`. `document-templates.css` supplies the portable
reference styles; the gallery's surrounding review controls are separate. Template codes
are layout hints and are not headings that should be inserted into the document.

GFM includes headings, paragraphs, lists, emphasis, tables and local image references.
Source text is Markdown-escaped before deliberate formatting. Raw HTML, event attributes,
scripts and arbitrary embedded objects are not accepted. Typography emphasizes source
headings and field labels uniformly; it does not highlight the correct answer. Dates,
senders, subjects, bylines, brand names, contact details, identifiers, prices and publication
names are not invented for visual realism. Missing header information is omitted.

Blank markers retain the source placeholder text and a stable `gap_id`. Their emphasis is
identical across gaps; no accepted answer is inserted. A future interactive player may
replace a declared token with a response control while preserving server-side attempt rules.

The original 2.0 rule against replacing source blocks with raw Markdown remains in force.
This 2.1 view is a separately versioned derived presentation, with original blocks retained.

## Chart rules

All four alternatives in an activity use the same layout, palette, percentage scale where
applicable, and typography. No color, filename, caption, accessible label or source-derived
trend description identifies the correct option. Percentage labels and categories are
part of the graph's intended visible information.

Thirty-six charts use exactly the supplied percentage values. Twelve trend charts use
explicitly illustrative relative series, as requested by the user. Every illustrative
asset is visibly titled "Courbe illustrative" and states that no measured values are
shown. Those assets have no numeric y-axis or invented calendar years. Their original
qualitative descriptions and synthetic indices are retained only in the privileged
generation report, not in student Markdown or SVG metadata. Known January–June labels
are retained for the chocolate-sales example; unspecified years become relative year labels.

All 48 assets are local SVGs with actual SHA-256, byte size and pixel viewport dimensions.
No external resource, script, style block, active object or event handler occurs in an SVG.
Image alt text is neutral, e.g. "Graphique A", rather than a textual statement of the trend.
The manifest uses existing private-storage interfaces when eventually imported; package
paths are never trusted server object keys.

## Source boundaries and delivery

Only CANDIDATE blocks contribute to the presentation. REVIEW_ONLY tables, graph trend
descriptions, explanations, answer keys, item levels, skill tags, source metadata and
review notes are not copied into the student view. One compiler/editorial suffix embedded
inside source sentence B34 is excluded from its presentation, with the exact removed span
recorded privately in `presentation-report.json`. Its original canonical block is unchanged.

`student-stimuli.json` is the allowlisted document-content projection. The full authoring
bank MUST NOT be serialized to learners. Actual delivery must still enforce authorization,
private asset access and feedback-release policy. Local staging assets are not a deployed
public resource and this package does not mark any item as editorially approved.

Stimuli are now revision 2; questions and groups are revision 3 because their references
pin the new material snapshots. Source and taxonomy snapshots remain intact. All original
question wording, textual choices, answer keys, source explanations and canonical skill
assignments are unchanged. Existing answer/content-quality issues remain for later review.
