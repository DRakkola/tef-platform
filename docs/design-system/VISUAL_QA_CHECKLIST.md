# Prep Your TEF — Visual QA Checklist

## Purpose

Use this checklist before marking any meaningful UI change as complete. A successful build does not prove that a page is visually correct or usable. Inspect the rendered page at the actual route and verify the core interactions.

## Before implementation

- [ ] Read the relevant design-system documents and `design.md`.
- [ ] Inspect the current page, adjacent routes, and existing reusable components.
- [ ] Identify the primary task and confirm the page pattern is appropriate.
- [ ] Record existing behavior that must not change.
- [ ] Identify required loading, empty, error, success, disabled, and confirmation states.

## Visual hierarchy and composition

- [ ] The page title and current location are clear.
- [ ] The main task and primary action are immediately recognizable.
- [ ] Primary, secondary, and destructive actions have the right relative emphasis.
- [ ] Related information is grouped, and unrelated areas are clearly separated.
- [ ] The chosen layout matches the data shape and task (table, gallery, editor, dashboard, timeline, etc.).
- [ ] Cards are used intentionally; there are no redundant nested cards or boxes around every field.
- [ ] Page width, alignment, gutters, columns, and vertical rhythm look deliberate.
- [ ] No important content is pushed below excessive empty space.
- [ ] Long labels and values do not cause unexpected wrapping, clipping, or layout shifts.

## Tokens and visual consistency

- [ ] Typography uses the defined font family, application heading scale, and semantic text styles.
- [ ] Spacing, radius, borders, shadows, and control sizes follow shared tokens.
- [ ] Colors come from semantic tokens; no unexplained page-specific colors have been introduced.
- [ ] Light and dark themes are correct for the route and active theme.
- [ ] Dialogs, dropdowns, menus, tooltips, popovers, and sheets match the active theme.
- [ ] Selected, hover, pressed, disabled, focus, success, warning, and error states are distinguishable.
- [ ] Contrast has been checked for normal text, large text, essential controls, and focus indicators.

## Data and content representation

- [ ] Structured records use a table/data table when comparison, filtering, sorting, selection, or repeated actions matter.
- [ ] Images and SVGs show actual previews where they can be rendered.
- [ ] Audio/video items have appropriate playback or preview affordances.
- [ ] Preview failures and unsupported files have clear fallback states.
- [ ] The content's metadata is legible but visually secondary to the primary content.
- [ ] Statuses, assessment levels, metrics, and progress indicators have clear labels and correct meanings.
- [ ] Empty collections, no-results filters, and genuinely missing data are distinct.
- [ ] Long filenames, translations, unusual characters, missing thumbnails, and large values have been considered.

## Interaction and state QA

- [ ] Primary and secondary actions perform their advertised behavior.
- [ ] Search, filters, sort, pagination, tab selection, menus, and row actions work when present.
- [ ] Forms validate correctly and show actionable errors near the relevant fields.
- [ ] Saving/submitting has a visible pending state and prevents accidental duplicate submission where necessary.
- [ ] Successful operations provide clear feedback.
- [ ] Destructive or consequential operations are clearly labeled and appropriately confirmed.
- [ ] Recoverable failures allow users to retry or correct the problem.
- [ ] Keyboard focus order and Escape/close behavior work for overlays.
- [ ] No important action depends on hover alone.

## Responsive QA

Inspect at representative widths appropriate to the project, including approximately 1440px, 1024px, 768px, and 390px. Use the app's existing supported breakpoints where they differ.

- [ ] Desktop layout uses the available space without becoming excessively wide.
- [ ] Tablet layout does not create cramped columns or overlapping controls.
- [ ] Mobile layout preserves the primary action and essential content.
- [ ] Navigation adapts using the existing application shell.
- [ ] Tables use a deliberate small-screen strategy and retain required fields/actions.
- [ ] Galleries adapt column count without awkwardly small previews.
- [ ] Dialogs and sheets fit within the viewport and keep their actions reachable.
- [ ] No accidental horizontal page overflow exists.
- [ ] Long French labels and text wrap or truncate gracefully while remaining discoverable.

## Accessibility QA

- [ ] The main task can be completed by keyboard.
- [ ] Focus is visible and not hidden beneath sticky content.
- [ ] Inputs have visible and programmatic labels.
- [ ] Errors and status changes are understandable without color alone.
- [ ] Icon-only controls have accessible names.
- [ ] Images have appropriate alternative text.
- [ ] Audio controls are keyboard accessible and have clear state.
- [ ] Reduced-motion behavior is respected.

## Regression and implementation QA

- [ ] Relevant type checks, linting, tests, and build checks pass.
- [ ] The actual modified route was rendered and inspected; source code alone was not treated as visual verification.
- [ ] At least one nearby route using the same shared component was checked for regressions.
- [ ] Browser console errors and failed network requests relevant to the change were checked when tooling allows.
- [ ] Shared tokens and component changes have been checked in light and dark themes where supported.
- [ ] No unrelated API contracts, permissions, business rules, routing, or analytics behavior changed.
- [ ] Any new reusable pattern or exception is documented.

## Student journey checks

- [ ] Expired authentication offers a French sign-in action and preserves the return path.
- [ ] User-facing errors explain recovery without exposing raw machine error codes.
- [ ] Exam instructions distinguish server-enforced exam time from the diagnostic resume window.
- [ ] Saving, offline, reconnecting, and retry states preserve entered answers and writing drafts.
- [ ] Question navigation distinguishes active, answered, and unanswered items without color alone.
- [ ] Final submission confirms consequences and identifies unanswered questions when applicable.
- [ ] Listening controls expose loading, playback, failure, and remaining-play states accessibly.
- [ ] Results label levels as estimated and expose explanations and targeted practice only to authorized users.
- [ ] Writing word-count feedback follows the selected task's requirements and stays visible with the mobile keyboard open.
- [ ] Speaking supports microphone permission recovery, connection status, and an audio device check.
- [ ] Teacher slots and booking confirmation show the student's timezone and the price before commitment.


## Release gate

Do not mark the task visually complete if any of the following is true:

- The main action or page purpose is unclear.
- The selected component pattern makes the task harder than necessary.
- Essential images/audio/video cannot be inspected when a preview is supported.
- The layout has clipping, unexplained whitespace, inconsistent spacing, or inadequate contrast.
- A key interaction is static, broken, or lacks necessary feedback.
- The mobile layout loses essential information or actions.
- The rendered UI was not inspected but the completion report claims that it was.

## Required completion report

For each UI task, report:

1. **Pattern chosen:** the UX pattern and why it matches the task.
2. **Design-system reuse:** the shared components and tokens reused or extended.
3. **Checks performed:** exact tests, build/lint steps, viewports, and interactions actually checked.
4. **Visual findings:** important issues found and fixed during screenshot inspection.
5. **Limitations:** any browser, viewport, theme, accessibility, or interaction check that could not be performed.

State “not verified” for any check that was not actually performed. Do not claim screenshot review, accessibility validation, or regression testing without evidence that it occurred.
