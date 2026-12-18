# Prep Your TEF design decisions

## Logo placement

The public header uses the horizontal Prep Your TEF logo and the landing footer uses the stacked logo. The workspace sidebar and browser tab use the symbol on a light tile for legibility at small sizes. Keep the supplied crimson artwork on a light surface in dark mode.

## Public account access

Login and registration carry the landing page’s visual identity into the account journey through shared CSS and design tokens. A single form card keeps the active task in view. The desktop context panel explains where account creation fits in the diagnostic journey, and the form carries essential context on smaller screens and during email confirmation. See the [public account access pattern](PAGE_PATTERNS.md#public-account-access).

## Shared shadcn theme

`apps/web/src/index.css` defines the reusable public page styles and shadcn field and tab defaults. The landing page’s segmented tabs establish the pill shape used for single-line controls across public and workspace routes. Textareas use the panel radius to keep multiline editing space. Underlined or wrapping tab layouts may use the geometry suited to their navigation pattern.

## Student billing workspace

Billing uses URL-addressable tabs for independent jobs. Subscription actions live with the renewal date, and record details open in place. On smaller screens the four tabs wrap into a two-row panel so all four destinations remain visible. The referral panel reuses the existing reward policy and ledger.

The Credits tab uses per-activity cards for included practice, with remaining and used counts beside the quota progress bar. The wallet uses a balance by source followed by eligible activities and a chronological debit list. Included oral time, purchased credits, and restricted grants each keep their own units.

The Pack Urgence IA uses a dedicated purchase card between the plan allowances and the wallet. The card keeps the one-time price, purchased minutes and corrections, and any paused balance visible together.

## Student mobile navigation and quick practice

The student workspace reserves space for a bottom navigation bar and the device safe area. Aujourd’hui, Pratiquer and Progression are links, and Rapide launches or resumes a round in one tap. The header menu retains secondary destinations. Focused practice and exams hide the bottom bar. Desktop keeps the sidebar and surfaces quick practice near the top of Aujourd’hui and Pratiquer.

Quick practice shows one untimed card at a time with a saved-answer count and immediate feedback. Advancing moves focus to the new card heading. The final correction stays visible until the student chooses to see the summary. The summary links to progression and offers another round. Search and filters stay in the drill library URL so Back restores them.

The quick round uses the focused practice shell, a compact branded question banner, and full-width radio choices and actions. The banner carries the drill title and its level. The completion screen pairs a crimson score ring with the exact correct-answer count and links back to each correction. A score reflects this round’s answers.

Quick-practice feedback uses a short verdict, a clear answer, and an “À retenir” takeaway. A check or lightbulb marks the outcome. Detailed feedback and skill names stay available in a disclosure.

Simulation recommendations explain readiness and show access separately. Opening a quote leaves the balance unchanged. The full simulation uses a bottom sheet on mobile and a dialog on desktop to show the coverage source, cost and expiry before confirmation.

## Student progression

The progression page leads with a labeled before-and-recent comparison on a shared scale and a next practice action. The saved CEFR estimate has its own source, date, and result link. A disclosure holds the evidence counts and reliability. Modality, skill, period, and history page live in the URL so practice links and Back recover the same view.

Motivation comes from a seven-day row of actual practice dates and one evidence milestone for the selected modality. Completion marks reflect local calendar days. On mobile, activity and the next simulation follow the comparison and estimated level. The desktop layout places those supporting sections beside the comparison and history. The feedback control sits inline beneath the history so it stays clear of the primary action and bottom navigation.

## Listening transcript audio

The Audio tab shows the attached recording next to the action to add or replace it. The upload dialog identifies the selected transcript and shows the accepted formats and limits before submission. Successful uploads create a document revision and can be reviewed in the inline player. The media catalog’s import action creates a transcript from a recording.

## Shared audio player

Use `AudioPlayer` in a titled panel when listening is the main task. The waveform fills as the clip plays and supports pointer and keyboard seeking when the activity allows it. Supply `waveformPeaks` when the recording has amplitude metadata. A stylized waveform shows time progress when that metadata is unavailable. Restricted listening uses the same shape with read-only progress.

Use the `inline` variant within a row, answer choice, or dialog that already identifies the recording. A ring around the play button shows progress without adding a full-width timeline. The elapsed and total time stays visible beside the ring and opens a compact seek slider when seeking is available.

Practice may opt into a speed menu. The calling feature supplies the recording URL, appropriate transcript access, and the permitted pause, seek, and replay behavior. Assessment features own attempt timing and playback rules across questions, navigation, and reloads. The player applies the supplied controls within the mounted recording. Changing the source starts a fresh player state. Playback starts on request and only one shared player plays at a time on the page.

The public home page uses the waveform player for a short French train announcement generated with Gemini Live. The recorded take uses the Achird voice with brief pauses and emphasis on the new departure time and platform. Playback starts on request and the transcript opens below the player. Practice uses the waveform for active listening. Assessment documents, saved corrections, and admin previews use the compact player within their existing content. The design preview at `/tests/fixtures/audio-player.html` runs with the web development server and uses local samples.

## Reading diagnostic documents and answer sets

Keep the source text at its full reading width and arrange chart previews in a two-column grid so learners can compare them beside the question on wider screens. On narrow screens the same grid sits above the question, and each preview opens at a larger size. A shared answer set keeps all prompts together with one confirmation action. Its compact answer grid preserves full choice text and 44 px touch targets.

## AI speaking sessions

The speaking workspace uses [ChatCN Voice Session](https://chatcn.dev/docs/components/voice-session) with the shared particle orb, local shadcn controls and the application theme. A student answers aloud, so the only text in the conversation is the optional transcript. Conversation practice starts with captions visible. Evaluations and full simulations start with captions hidden. On desktop, the task stays beside the conversation so students can consult the document while speaking. On smaller screens, the mission stays above the orb and the document expands on request.

The session header shows the server’s remaining time. Section durations appear only for timed sections and preparation. The microphone test runs locally before the student joins. Leaving and submitting have separate controls.

## AI speaking authoring and evidence

Students can open captions in either mode. Practice starts with captions visible. Simulations start with captions hidden. The exercise stays beside the animated orb on desktop. On small screens the mission stays above the orb while the student can expand the supporting document. A reply is always spoken.

The speaking studio uses tabs for the parts of one scenario. A shared persona is copied into the form so an author can change the voice or temperament for one scene. Publishing freezes the changes for new sessions. The private laboratory combines the student view with stage and policy diagnostics, which are visible only to administrators. The feedback control stays in the page flow so it cannot cover Publish on small screens.

The report separates estimated language skills from scenario points. Uncertain transcriptions show both readings when available. Corrections link to the original answer. Audio controls appear only with active replay consent.

## Administration dashboard and navigation

The admin console uses a dense reporting layout based on the administrator’s visual reference. A dark selected navigation item distinguishes location from blue actions. White panels, compact rectangular controls, a persistent account menu and a shared header leave room for long French labels and comparison tables. These tokens apply while the admin workspace is mounted, including its menus and dialogs. Student, teacher and public workspaces keep the standard palette and geometry.

The overview pairs summary values with daily activity, a cost breakdown and a searchable table. A focused chart column exposes numeric values for each source. Missing prices and absent comparison periods have explicit states. Header actions use real support, search, notification and invitation tools. Staff accounts use the signed-in identity without invented team members.

Pilotage uses the same summary cards and report controls across the seven admin pages. Date controls apply to the reporting period, while the operations register retains its all-time scope. Usage filters distinguish student, administrator and system calls. Support counts describe the currently displayed tickets because the ticket endpoint returns a page without aggregate totals.

At narrow content widths, operational tables display each record as labeled fields so its actions stay visible. Forecast and plan comparisons retain scrollable columns for side-by-side reading. The support feedback action stays below the list so it cannot cover tickets.
