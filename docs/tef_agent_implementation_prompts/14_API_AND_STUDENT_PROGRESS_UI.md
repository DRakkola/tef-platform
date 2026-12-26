# Step 14 — Progress APIs and student-facing dashboard

> Run this prompt only after the prior step is accepted. Pair it with `00_MASTER_AGENT_PROMPT.md`.

Implement the API and UI slice using `13_API_AND_FRONTEND_CONTRACTS.md` and the relevant mastery/readiness/recommendation/gamification specs.

Scope:
- Follow existing frontend and API conventions; reuse the design system.
- Expose the learner's CE/CO diagnostic baseline, current skill mastery/evidence confidence, EE/EO assessment status, section readiness and missing gates, recommended next activity/reasons, and gamification summary.
- Clearly label estimated/practice levels. Never present internal estimates as official TEF results.
- Display `NOT_ASSESSED` as such, not as 0%.
- Include loading, empty, error, and partial-data states.
- Respect authentication/authorization; users may only access their own learner profile except authorized admin paths.
- Keep UI scope to the learner journey and avoid unrelated redesign.

Acceptance:
- API schema/permission tests and frontend component/API tests.
- Browser or component verification for a new learner, CE/CO diagnostic-only learner, EE/EO practice learner, insufficient readiness, and fully populated learner.
- Responsive layout and accessible labels/focus behavior checked.
- Show exact verification steps or screenshots if browser tools are available; disclose if they are not.

Finish and STOP.
