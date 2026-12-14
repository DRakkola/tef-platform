# Prep Your TEF — Accessibility Rules

## Standard

Target WCAG 2.2 Level AA for the application and public landing experience. Accessibility is a baseline requirement, not an optional polishing task. Preserve the app's French language and use clear, consistent French labels unless the product explicitly supports another language for that view.

## Contrast and color

- Normal text must meet a contrast ratio of at least 4.5:1 against its background.
- Large text must meet at least 3:1. Use the WCAG definition of large text when evaluating it.
- Essential graphical objects and UI component boundaries should meet applicable non-text contrast requirements.
- Check text, icons, focus rings, disabled/selected states, placeholders, badges, charts, gradients, and portaled surfaces—not only the page's default text.
- Do not use color as the only way to communicate correctness, errors, status, skill category, or progress. Add text, icons, patterns, or explicit labels.
- Do not assume brand red or pale tinted surfaces automatically provide accessible contrast. Test the actual foreground/background pair.
- Treat disabled controls carefully: they may have different contrast exemptions, but they must remain understandable and must not be used to hide required information.

## Keyboard and focus

- All functionality must be operable with a keyboard unless the interaction inherently requires a different input modality.
- Keep a logical focus order that follows the visual and task order.
- Provide a clear, visible `:focus-visible` treatment using the shared ring token. Do not remove browser focus outlines without replacing them.
- Do not trap focus except inside an active modal/dialog where focus trapping is correct. Restore focus to the initiating control when the overlay closes.
- Support expected keyboard behavior for buttons, links, menus, tabs, comboboxes, tables, dialogs, and media controls using the current component library's established implementations.
- Ensure sticky headers, sticky action bars, and overlays do not obscure the focused element.

## Structure and semantics

- Use semantic headings in a logical hierarchy. A page title should be the primary heading; section headings should identify their actual sections.
- Use real buttons for actions and links for navigation. Do not use clickable `div` or `span` elements where a semantic control is appropriate.
- Use proper table headers and associations for data tables.
- Associate form labels, helper text, and validation errors with their inputs. Required state must be available to assistive technology as well as visually.
- Give icon-only controls accessible names. Decorative icons should be hidden from assistive technology when they add no meaning.
- Avoid duplicate or vague accessible names when a list contains repeated actions. Include the related item in the name when necessary, such as “Supprimer le média [nom]”.

## Media accessibility

- Provide meaningful alternative text for informative images; use empty alt text for purely decorative images.
- For SVG previews, ensure the asset itself does not interfere with navigation or expose unnecessary internal markup to assistive technology.
- Audio and video controls need accessible names, keyboard operation, and visible playback state.
- Provide captions, transcripts, or equivalent text where required by the content and product context.
- Do not autoplay audio in student or admin workspaces. For silent animated marketing previews, provide pause/replay and honor reduced motion.
- When an image is the answer content or is otherwise essential, ensure users can identify and select the relevant option without relying solely on seeing the image.

## Forms and errors

- Instructions should appear before the interaction they describe.
- Explain expected formats and constraints before submission when they are not obvious.
- Associate errors with the relevant field and provide an error summary for complex forms when useful.
- Error messages must describe the problem and, where possible, how to fix it. Do not rely on red borders alone.
- Preserve entered values when a submission fails for a recoverable reason.
- Move focus appropriately when a blocking validation summary appears, without unexpectedly moving focus during routine edits.

## Responsive and touch

- Keep primary touch targets at least 44px high/wide where practical, consistent with `design.md`.
- Provide sufficient separation between controls that can cause different or destructive outcomes.
- Ensure pinch zoom and browser zoom are not disabled.
- Verify content reflows at narrow widths without requiring two-dimensional scrolling for ordinary text or forms. Intentionally scrollable tables/media areas may be exceptions when well implemented.
- Avoid content that is available only on hover; make its action discoverable on touch and keyboard devices.

## Motion and time-based content

- Respect `prefers-reduced-motion` and avoid relying on animation to communicate essential meaning.
- Keep standard transitions near 150–200ms unless the interaction has a clear reason for a different duration.
- Avoid flashing effects or rapid motion.
- For timed exam tasks, timers must be readable and consistent with the actual assessment rules. Do not add or remove timing behavior as a cosmetic change.

## Accessibility testing expectations

Provide a keyboard-visible “Aller au contenu principal” link targeting the main
content landmark. Announce save, connection, submission, and remaining-play changes
with suitable status/live regions. Keep timers readable without announcing every
second. Radio options expose their group, accessible name, and checked state.

For a representative page or interaction, verify:

- Keyboard-only completion of the main task.
- Visible focus at every step.
- Labels and errors announced with their fields.
- Correct semantic heading and table structure.
- Contrast for meaningful states and surfaces.
- Zoom/reflow behavior and touch target spacing.
- Screen-reader names for icon-only actions and media controls.

Automated checks are useful but do not replace keyboard and rendered-page inspection. Record any check that could not be performed; never claim full accessibility conformance based only on a lint result.
