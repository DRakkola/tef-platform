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

Simulation recommendations explain readiness and show access separately. Opening a quote leaves the balance unchanged. The full simulation uses a bottom sheet on mobile and a dialog on desktop to show the coverage source, cost and expiry before confirmation.
