# Prep Your TEF — Page Patterns

These patterns define repeatable page anatomy. They are templates for structure and behavior, not rigid pixel-perfect layouts. Use the current design tokens, navigation shell, and shared components.

## 1. Admin list and management page

### Use for

Question bank, exam catalog, exercises, simulations, media records where a record-oriented list is the dominant task, and other admin collections.

### Layout

1. Existing application shell and active navigation item.
2. Breadcrumbs where they help users understand location.
3. Page title with concise context or record count when useful.
4. A primary creation/import action in a predictable location.
5. Search and task-relevant filters grouped above the results.
6. Data table with readable columns, status, and predictable row actions.
7. Pagination or deliberate progressive loading when needed.

### Behavior and states

- Keep filters, sort order, and page state stable during supported row actions when practical.
- Differentiate no data from no search/filter matches.
- Provide loading feedback without presenting stale data as current.
- Handle bulk actions carefully and confirm consequential operations.
- On narrow screens, use the documented responsive table pattern and retain essential actions.

## 2. Media library

### Use for

Image, SVG, audio, video, and related exam assets.

### Layout

1. Page title and collection context (such as item count and storage context if relevant).
2. Media type filter and search/import actions.
3. Preview-first gallery for visual assets; audio list/player for audio; appropriate thumbnail/player for video.
4. Compact metadata under or beside each preview: name/title, type, file size, dimensions or duration when available.
5. Predictable preview/detail interaction.
6. Download and delete actions in consistent positions.

### Behavior and states

- Preview assets in their own formats instead of showing only a file type and filename.
- For SVG, use a bounded preview with a background that makes transparent or light artwork visible.
- Provide loading, unsupported-format, missing-file, and preview-failure states.
- Avoid triggering preview when the user clicks a destructive or download action.
- Support long names without letting one item stretch the grid or create misaligned cards.
- Confirm deletion when it is consequential and explain whether an asset is referenced by existing questions if the product has that information.

## 3. Question editor

### Use for

Creating, editing, reviewing, or versioning a question.

### Layout

1. Consistent editor header containing back/navigation, question identity/title, status/version, save state, and available workflow actions.
2. A concise section/tab navigation if the editor contains several distinct areas.
3. Main prompt and shared document/media section when applicable.
4. Response configuration with clear option labels, content fields, correctness selection, and attached media preview.
5. Competencies/tags and level metadata in a clearly named area.
6. Settings that affect delivery or scoring.
7. Quality/review indicators and a separate candidate-facing preview where appropriate.

### Behavior and states

- Make the candidate-facing prompt and the admin editing controls easy to distinguish.
- Keep each answer option's text, media, and correctness state visually associated.
- Show which answer is correct without relying on color alone.
- Use a consistent save flow and prevent accidental navigation from silently losing changes.
- Preserve existing rules for question versioning, review, audit history, and submission permissions.
- Use inline validation at the field or section that needs correction, plus a summary for multi-error submissions when useful.
- Do not add a card around every input group. Use grouping, headings, and spacing to create structure.

## 4. Candidate-facing question/exam flow

### Use for

Diagnostic questions, reading/listening practice, simulations, and timed assessment screens.

### Layout

1. Current activity/section and progress or item position, where applicable.
2. Clear prompt/instructions and shared document/media.
3. Response choices with appropriately large and keyboard-accessible selection controls.
4. Navigation actions (such as previous/next) in predictable locations.
5. Timer only when timing is part of the actual assessment behavior.
6. Clear submission/finish step when required.

### Behavior and states

- Keep the task content visually dominant. Avoid decorative dashboard elements in the middle of active practice.
- Make selected answers obvious and accessible.
- Distinguish saving/in-progress state from successfully saved state.
- Handle audio loading and playback errors explicitly; never make a required recording appear to be optional if it is required.
- Follow the actual assessment rules for navigation, timing, retries, and submission. Do not infer or alter them during a visual redesign.

## 5. Student home/dashboard

### Use for

The student's next learning action, skill overview, daily plan, and recent progress.

### Layout

1. A welcoming page heading and concise, useful context.
2. One dominant “next step” recommendation, with a reason or description and duration if known.
3. A consistent summary of the four TEF competencies and their actual assessment/evidence states.
4. Today's learning plan or practice queue.
5. A secondary weekly or recent-progress summary.
6. Secondary entry points to practice, simulations, writing, speaking, and other supported learning areas.

### Behavior and states

- Prioritize action over decoration; do not give every dashboard tile the same visual weight.
- New students need useful onboarding and a clear first action, not empty charts that imply failure.
- Distinguish “not assessed,” “in progress,” “estimated,” and “assessed” using correct product states.
- Explain units and activity counts. Use real data in account views and label examples as illustrative.
- Use tinted skill surfaces only if the color remains readable and the same skill-to-color mapping is consistent across the product.

## 6. Skills, taxonomy, and progress pages

### Layout

- Present skill taxonomy as a hierarchy when parent/child relationships matter.
- Use tables for large sets of skill records that administrators need to compare or manage.
- Use labeled status/level indicators and explain the basis of an estimate where relevant.
- Present progress over time with labeled metrics and a clear time period.
- Make relationships between skills, questions, exercises, and recommendations discoverable without overwhelming the initial view.

### Behavior and states

- Do not imply that a skill is mastered based on insufficient evidence.
- Show missing evidence distinctly from low performance.
- Preserve the source of truth for levels, recommendations, and readiness calculations.
- Provide suitable empty states when no observations or tagged questions are available.

## 7. Detail and review page

### Use for

A single exam, question, exercise, asset, or item under review.

### Layout

- Entity title and current status.
- Primary action appropriate to the user's permission and workflow stage.
- Key attributes in a compact description list or summary section.
- Main content/preview.
- Related entities, history, or audit information in subordinate sections when relevant.

### Behavior

- Prefer readable details over a form when the task is inspection rather than editing.
- Make edit mode explicit where it exists.
- Hide unavailable actions only according to existing permission logic; if an action is shown disabled, explain why when practical.

## 8. Forms and settings pages

### Layout

- Page title and explanation of the overall settings task.
- Related fields grouped into named sections.
- Required/optional indicators and contextual help.
- A stable location for save/cancel actions appropriate to form length.
- Validation and success feedback near the relevant context.

### Behavior

- Use a multi-step flow only if sequence, conditional branching, or cognitive load justifies it.
- For a long single form, use meaningful section headings and an optional table of contents rather than dozens of unrelated cards.
- Explain consequential configuration changes before they are committed.

### Public account access

- Use one card for sign-in, registration and email confirmation. Put the form heading and task first in document order and retain the diagnostic destination when switching modes.
- Use the landing page’s shared wordmark, hero surface and gradient primary action. Keep inputs and selectors on the active theme’s neutral card surface with visible boundaries and focus states.
- Show the diagnostic journey alongside the form when there is room for two columns. Keep the form in one column at smaller widths, with any saved-result state and guest diagnostic link in the card.
- For TEF Canada registration, collect the target level. Keep the invitation code in an optional disclosure and associate validation messages with their fields.

### Student billing workspace

- Give subscription, credits, payments and referrals their own URL-addressable tabs. Use a two-row tab tray on narrow screens and a segmented row when space allows.
- Show the current subscription and renewal action first. Show prices and periods from the catalog and payment results from the server.
- Use a table for payment records, an itemized dialog for a single order, and separate status states for balance, invoices and referrals. Keep an unavailable section from hiding the rest of billing.

## 9. Overlays

- Use a dialog for a focused, bounded action; a sheet/detail panel for a larger secondary context; and a separate page for substantial work.
- Use consistent title, description, action order, close behavior, loading, validation, and focus handling.
- A destructive action should be clearly labeled and separated from the safe alternative.

## 10. Responsive adaptation

- Adapt grid column count to available width; do not force a fixed number of columns when cards become too narrow.
- On narrow screens, place marketing previews below copy as documented in `design.md`.
- Preserve the primary action and all essential record fields/actions on admin pages.
- Collapse side navigation using the existing responsive shell rather than inventing a route-specific navigation control.
- Verify dialogs and sheets fit within the viewport and keep their action area reachable.
