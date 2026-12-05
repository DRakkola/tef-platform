# TEF Préparation — UX Decision Matrix

## How to use this matrix

Choose a pattern based on the user's task and the information's shape. The patterns below are defaults, not rigid rules. If you choose a different pattern, briefly explain why it better serves the user's task and keep the exception consistent with the rest of the product.

| User need / content shape | Default pattern | Add when useful | Avoid |
|---|---|---|---|
| Browse many structured records and compare columns | Data table | Search, filters, sorting, pagination, bulk actions, row menu | A large grid of cards that makes comparisons slow |
| Inspect images, illustrations, diagrams, or SVGs | Preview-first gallery | Grid/list toggle, filters, larger preview/detail panel | Metadata-only cards or generic file icons when preview is possible |
| Play or review a set of audio files | Audio list with inline playback | Duration, waveform/progress, transcript link, version label | Download-only workflows or multiple simultaneous playback streams |
| Manage mixed media types | Filtered media library with type-specific renderers | Tabs or filter for Images, Audio, Video, Other; clear preview fallback | One generic card design that treats all media as identical |
| Create or edit one complex question | Structured editor with sections or meaningful tabs | Live candidate preview, save state, quality review, competency tagging | One enormous form, or a separate card for every field |
| Review a question's candidate-facing appearance | Dedicated preview area or preview tab | Device/candidate mode where the product supports it | Mixing admin-only metadata into the candidate view |
| Configure answer options with images or audio | Repeated option rows/cards with media previews | Drag/reorder if order matters, explicit correct-answer selection | Text-only list that hides associated media or correctness state |
| Review many questions awaiting approval | Review queue table | Status, level, source, reviewer, quality indicators, bulk operations if safe | Requiring users to open every item to compare basic metadata |
| Inspect a single record | Details page or side panel | Related records, history, available actions | An editable form when the user only needs to read details |
| Complete a multi-section workflow | Structured form or stepper when sequence matters | Progress, validation summary, save/resume | Tabs when users must complete sections in a fixed sequence |
| Change independent settings for one entity | Sections or sibling tabs | Clear save state and validation | A wizard that adds unnecessary steps |
| See recommended next learning activity | Task-focused dashboard with one primary next step | Time estimate, reason for recommendation, secondary goals | Equal visual weight for every possible action |
| See skill status across multiple competencies | Labeled skill summary or comparison view | Level, evidence count, last activity, explicit uncertainty | Unlabeled colored tiles or decorative charts without meaning |
| Track ordered curriculum or learning milestones | Timeline or ordered learning journey | Completion status, session count, next milestone | A generic unordered card grid for sequential stages |
| Track aggregate progress over time | Labeled progress visualization plus supporting values | Trend, time range, definition of metric | Progress bars without labels or unexplained percentages |
| Choose among a few related options | Radio group, segmented control, or select | Short descriptions if choices are difficult to distinguish | A dialog or complex card layout for a simple choice |
| Choose from many searchable options | Searchable select/combobox or selection dialog | Grouping, recently used options, contextual metadata | An extremely long unfiltered dropdown |
| Perform a focused secondary task | Dialog or sheet | Form validation, clear cancel/save actions | A full route change for a tiny task, or a modal for a long workflow |
| Confirm a consequential destructive action | Confirmation dialog | Name of affected object and consequences | Ambiguous “Are you sure?” wording or accidental one-click deletion |
| Show short-lived success feedback | Toast or inline confirmation | Link to result if it helps | A success message with no context or feedback that disappears before it can be read |
| Explain an error that needs recovery | Inline error or persistent alert | Retry, correction, or support action | A toast as the only explanation for a blocking error |

## Pattern selection questions

Before implementation, answer these questions:

1. **What is the primary user task?** Browse, compare, inspect, edit, approve, learn, track, or configure?
2. **What is the information shape?** Records with common fields, visual assets, a single entity, ordered steps, metrics, or a form?
3. **What decisions must be made quickly?** Which fields/statuses must be visible without opening each item?
4. **What is the working scale?** A few choices, dozens of records, or a large searchable collection?
5. **What is the primary interaction?** Select, compare, play, edit, approve, reorder, or continue?
6. **What happens on mobile?** Which fields and actions must remain available?
7. **Which existing pattern already solves this?** Can an established shared component be reused?

## Rules for common TEF workflows

### Question bank

- Default to a data table because administrators need to compare, filter, sort, and act on question records.
- Expose the fields that inform decisions, such as question identifier/title, skill or competency, level, status, source, and update/review information when those fields exist in the product.
- Use filters that correspond to real review tasks. Do not add ornamental filters that have no meaningful effect.
- Make row actions predictable. Keep common actions visible and less frequent actions in a menu where that pattern already exists.
- Provide a clear empty state and distinguish “no records” from “no results for these filters.”

### Media library

- Default to a preview-first gallery for image and SVG browsing. An optional list view can support filename-oriented workflows, but it must not remove access to preview.
- Use inline playback for audio and an appropriate thumbnail/player for video where supported.
- Provide type filtering, search, useful metadata, and a predictable preview/detail interaction as the collection grows.
- For SVGs, ensure the thumbnail area shows transparent or light artwork against a suitable neutral preview background.
- Make failed previews explicit rather than silently substituting an unexplained blank tile.

### Question editor

- Use a structured editor organized around the actual mental model of creating a question: prompt, shared document/media if applicable, response options and correct answer, competencies/tags, settings, and quality/review state.
- Keep save status and important workflow actions in a consistent page header or editor action area.
- Use tabs only when areas are distinct and switching between them is helpful. Keep the active section discoverable and preserve unsaved changes as the app's behavior allows.
- Preview candidate-facing content separately from admin-only editing controls.
- Show media previews directly alongside the option or prompt that uses them.

### Student dashboard

- Emphasize one recommended next action, explain it briefly, and show an honest time estimate when available.
- Present the four TEF competencies in a consistent, scannable way, using the actual assessment state and evidence available.
- Keep the daily plan and weekly summary visually subordinate to the next action unless user research shows otherwise.
- Explain estimated level and skill progress; do not imply that an estimate is an official or completed assessment.
- Provide useful empty states for new students without practice history.

## Exceptions

Use a different pattern only when there is a task-based reason, such as very few records, a mobile-first workflow, a data shape that cannot be compared in tabular form, or a required sequence. Record reusable exceptions in the project's design decision log.
