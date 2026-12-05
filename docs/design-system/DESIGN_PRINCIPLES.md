# TEF Préparation — Design Principles

## Purpose

These principles govern every student-facing and administration-facing interface in TEF Préparation. The product should feel like one coherent platform even when different pages solve different problems.

Use `design.md` as the high-level visual identity and `DESIGN_TOKENS.md` as the implementation reference for visual values. Use the other documents in this directory for pattern selection, component behavior, accessibility, and verification.

## Principles

### 1. Start with the user's task

- Identify the primary user, their immediate goal, the information needed to make a decision, and the next action they should take.
- Put the most important information and primary action where users can find them without searching.
- Optimize administration pages for accurate, efficient work. Optimize student pages for confidence, focus, and a clear next step.
- Do not choose a component merely because it is easy to code or visually fashionable. Choose it because it fits the task and data.

### 2. Choose the right representation for the data

- Use tables for structured records when users need to compare fields, sort, filter, select multiple records, paginate, or perform repeated row actions.
- Use visual galleries when the content itself must be inspected visually, such as images and SVGs.
- Give audio and video assets an appropriate playback or preview affordance.
- Use forms for creating or editing data, details layouts for reading a single entity, timelines or ordered journeys for sequential progress, and dashboards for prioritizing actions.
- A card is not the default representation for every dataset. Use cards when each item is a distinct, self-contained unit or visual summary—not as a substitute for a table.
- Follow `UX_DECISION_MATRIX.md` when the correct pattern is unclear.

### 3. Build a clear hierarchy

- Every page must have a clear page title, contextual explanation where needed, a primary content area, and a visually distinct primary action when the task requires one.
- Establish hierarchy through typography, spacing, alignment, and surface treatment before adding decoration.
- Use headings to explain the content that follows, not merely to decorate containers.
- Keep related information together. Separate unrelated tasks through meaningful sections, tabs, or progressive disclosure.
- Avoid competing primary actions, excessive badges, repeated card borders, oversized empty gaps, and decorative elements that do not help users complete a task.

### 4. Prefer progressive disclosure over overwhelming pages

- Show the information and controls needed for the current task first.
- Place advanced, infrequent, or conditional settings behind an appropriate disclosure, tab, details panel, or dialog.
- Do not hide essential requirements, status, price, safety information, or a needed next step merely to make the page look minimal.
- Use tabs only for clearly distinct, similarly important areas—not as a replacement for headings or as a way to split a short form into many fragments.
- Avoid nested dialogs when a page section or side panel is sufficient.

### 5. Reuse before inventing

- Inspect the existing component library, design tokens, routes, and related pages before creating a new component or visual style.
- Prefer existing shadcn/ui primitives and the current app conventions, composed consistently, over adding a second UI library.
- Keep repeated behavior and visual treatment in shared components or documented page patterns.
- Extend a shared component when the need is generalizable. Do not abstract a one-off element without a real reuse case.
- Do not create page-specific colors, radii, spacing values, button styles, shadows, or typography when a semantic token already exists.

### 6. Consistency without forcing identical layouts

- Admin and student experiences may have different information density and task flows, but they share the same brand, typography, semantic color roles, spacing logic, interaction feedback, and component conventions.
- A consistent table should remain a table wherever the data and task are equivalent. A media gallery should remain preview-first wherever users inspect assets.
- Use explicit, documented exceptions when a page has a genuine different requirement.
- Document a durable new pattern or exception in `DESIGN_DECISIONS.md` (create it if the repository does not already have an equivalent decision log).

### 7. Make every state understandable

For every data-driven page or important interaction, consider:

- Initial/loading state.
- Populated state.
- Empty state that explains what is absent and what the user can do next.
- Error state with a useful recovery action.
- Disabled or unavailable state with an explanation when it is not obvious.
- Success feedback after meaningful changes.
- Confirmation for destructive or irreversible actions.

Do not use color alone to communicate state. Pair it with text, an icon, or another meaningful indicator.

### 8. Preserve product behavior

- A visual task must preserve API contracts, validation rules, permissions, data ownership, routing, analytics requirements, and business logic unless the task explicitly includes changing them.
- Do not silently change domain terminology, status meanings, assessment logic, scoring, or the meaning of a metric to make the UI easier to design.
- Do not replace a functioning interaction with a static mockup.
- Keep user data, question content, transcripts, and student results truthful. Mark illustrative or sample data as illustrative.

### 9. Make accessibility part of the design

- Follow `ACCESSIBILITY.md` and aim for WCAG 2.2 AA.
- Ensure readable contrast, visible keyboard focus, correctly associated labels, understandable errors, meaningful alternative text, keyboard access, and reduced-motion support.
- Do not rely on hover alone for important information or actions.
- Do not make an interactive control look disabled or enabled contrary to its actual behavior.

### 10. Responsive behavior must preserve the task

- Adapt layouts to the available space rather than scaling desktop layouts down mechanically.
- Preserve the fields, content, and actions required for a task on small screens.
- Tables may use a deliberate compact pattern, horizontal scrolling, or an alternate row presentation when appropriate; do not silently remove important data or actions.
- Avoid horizontal overflow outside intentionally scrollable regions.

## How to make design decisions

When a pattern is uncertain, the agent must answer these questions before implementation:

1. What is the user's primary task?
2. What data must they compare, inspect, edit, or act on?
3. Which established pattern best supports that task?
4. Which existing components already solve most of it?
5. What are the required loading, empty, error, success, and destructive states?
6. How will the pattern work with keyboard, touch, and narrow viewports?
7. How will the rendered result be visually verified?

If the answer depends on missing product requirements, state the assumption and keep the implementation reversible. Do not invent domain behavior.

## Definition of good UX

A page is not complete merely because it renders or passes type checks. It should make the task obvious, use an appropriate representation for the data, follow the shared visual language, give useful feedback for interactions, work at supported widths, and pass the checks in `VISUAL_QA_CHECKLIST.md`.
