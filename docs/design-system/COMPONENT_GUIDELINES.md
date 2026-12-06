# Prep Your TEF — Component Guidelines

## General rules

- Use the existing shadcn/ui primitives and current project conventions. Inspect the installed versions and local wrappers before importing or creating components.
- Compose primitives consistently; do not introduce a new UI framework, styling system, icon library, or parallel set of controls without an explicit reason.
- Prefer shared semantic variants (`default`, `secondary`, `outline`, `ghost`, `destructive`, or the equivalents already used by the project) over page-specific styling.
- Use tokens and shared classes. Do not add raw hex values, arbitrary spacing, custom shadows, or custom radii when existing tokens cover the need.
- Use the app's established icon set. Icons must support a clear meaning and should not replace accessible text for critical actions.
- Every interactive component needs a real action, an accessible name, keyboard behavior, focus feedback, and a relevant state.

## Buttons and actions

- Each view or form should have one visually dominant primary action for its main task when a primary action is needed.
- Use secondary or outline actions for alternatives, ghost actions for low-emphasis contextual controls, and destructive styling for destructive actions.
- Keep labels concrete: “Enregistrer”, “Soumettre pour révision”, “Télécharger”, “Supprimer”, rather than vague labels like “Valider” where a more precise action is possible.
- Use icon-only buttons only when the meaning is unambiguous and an accessible label/tooltip is provided. Destructive icon-only actions need particular care and a confirmation step when deletion is consequential.
- Prevent duplicate submissions and show a clear saving/loading state during async operations.
- Do not style every action as a filled primary button.

## Forms and field groups

- Use the shared field surface in `apps/web/src/index.css` for inputs, textareas and select triggers. Use the shared pill radius for single-line fields and segmented tabs. Textareas use the panel radius. Underlined tabs can use square corners and wrapped tab trays can use the panel radius.
- Associate every input with a visible label. Use helper text for format constraints or non-obvious requirements and place validation errors close to the relevant field.
- Mark required fields consistently and explain conditional requirements where users encounter them.
- Group related fields under a meaningful heading. Use fieldsets or suitable form sections rather than wrapping every field in a card.
- Keep labels, inputs, help text, errors, and related controls aligned consistently.
- Preserve entered values after recoverable validation or network errors.
- Validate at the appropriate time: immediate feedback for simple constraints, and form-level feedback for submission errors. Avoid displaying errors before the user can reasonably act on them.
- Use appropriate native input types and autocomplete attributes where available.
- For question-answer editing, each option must clearly show its answer label, text, correctness state, and associated media or feedback fields when applicable.

## Tables and structured records

Use the app's table/data-table pattern for records that users need to scan, compare, sort, filter, select, paginate, or act on repeatedly.

A table should provide, where relevant:

- A clear table title or nearby page heading.
- Search and filters that match real user tasks.
- Readable column headings and consistent alignment of similar values.
- Sort indicators and working sort behavior where sorting is offered.
- Pagination or deliberate progressive loading for large datasets.
- Bulk selection/actions only when the workflow supports them.
- A predictable location for row actions, without making every cell a button.
- Empty, loading, error, and no-results states.
- Truncation only when full content remains discoverable through a suitable detail view, tooltip, or expansion.

Do not replace a useful table with a grid of cards solely to make the screen look more modern. Do not force a table where the records are primarily visual assets or where users need to inspect each item's preview.

On small screens, choose intentionally between a horizontally scrollable table, a reduced-column presentation, or a row/card pattern. Preserve the fields and actions needed for the task and make the change consistent with other tables.

## Media and file components

### Image and SVG assets

- Provide a visual preview as the dominant element of each asset item. For SVGs, render the SVG safely in a bounded preview area with a neutral background that makes light and transparent artwork visible.
- Keep thumbnails a consistent size or aspect ratio so the gallery remains scannable.
- Show filename/title as the primary metadata and file type, dimensions, and size as secondary metadata when known.
- Offer a clear way to open a larger preview or detail panel. Show loading and failed-preview states; never leave a blank rectangle without explanation.
- Provide download and delete actions with consistent placement. Avoid making the entire card clickable if that conflicts with action buttons.
- Treat filenames as potentially long: truncate visually while preserving access to the full name.

### Audio assets

- Provide an accessible play/pause control and show duration or playback progress when available.
- Make playback state visible. Avoid allowing a list of previews to play simultaneously.
- For exam recordings, make the linked transcript or transcript-editing action discoverable without forcing users to download the audio first.
- Do not autoplay audio in the application workspace.

### Video and other files

- Use an appropriate thumbnail or preview where supported. Otherwise show a clear file-type icon, useful metadata, and an explicit open/download action.
- A generic file icon is not a sufficient replacement for a media preview when the asset can be rendered or played.
- Always handle missing, unsupported, expired, or failed assets with a clear fallback state.

## Cards and panels

- Use cards for distinct objects, summary metrics, self-contained tasks, or visual content whose grouping adds meaning.
- Do not nest cards inside cards without a clear hierarchy requirement.
- Do not give every form section its own bordered card. Use headings, spacing, separators, or tabs when that is sufficient.
- Keep card actions and status treatment consistent across equivalent card types.
- Use inset panels for related content, not as decoration around each group of text.

## Tabs and navigation

- Use tabs for sibling views of the same entity or workspace where users may switch between distinct, similarly important areas.
- Keep tab names concise, parallel, and understandable. Show a clear active state and preserve keyboard support.
- Do not use tabs for a simple linear workflow that needs next/back progression, or to conceal required fields that users need to complete together.
- Preserve navigation location, active item, breadcrumb conventions, and page title hierarchy across routes.
- Do not invent a new sidebar or header style for an individual route.

## Dialogs, sheets, popovers, and confirmations

- Use a dialog for a focused task that benefits from remaining in context; use a sheet for supporting details or an edit flow that needs more room, following existing project patterns.
- Prefer a page section or detail panel over a dialog for long, complex workflows.
- Use confirmation for consequential deletion, irreversible actions, or changes with important downstream effects—not for every routine click.
- Keep dialog title, description, actions, keyboard focus, Escape behavior, and focus return correct.
- Ensure portal content respects the active theme and z-index conventions.
- Avoid stacked or nested dialogs whenever possible.

## Badges, status, and feedback

- Use badges for short, meaningful status or category labels—not for ordinary metadata, every heading, or decorative emphasis.
- Use semantic success, warning, destructive, and informational roles with text or icons. Never rely on color alone.
- Keep statuses consistent across tables, cards, details views, and review queues.
- Use toast notifications for brief confirmations, not for errors that require action or information users must retain.
- Put actionable validation errors near the affected field or section.

## Progress, metrics, and charts

- Pair each metric with a clear label and, where useful, a time period or comparison baseline.
- Make units explicit. Use tabular numerals for scores, time, counts, and rates where appropriate.
- Distinguish estimated proficiency from confirmed assessment results. Explain what progress measures and how it is calculated when not self-evident.
- Do not use charts when a few labeled values or a table would communicate more clearly.
- Ensure charts have accessible labels or a text/table alternative and do not use color as the only distinction.

## Responsive and interaction states

- Test default, hover, focus-visible, pressed, disabled, loading, selected, error, and success states as relevant.
- Prevent layout shift when loading data or showing feedback where practical.
- On touch layouts, maintain adequate hit areas and spacing between destructive or easily confused controls.
- Make important actions available without hover.
