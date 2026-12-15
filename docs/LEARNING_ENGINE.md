# Student learning and production workflows

The student home is **Today** (`/dashboard`). It connects the existing guest diagnostic and account flows to goals, durable practice, corrections, reviews, progress, simulations, and production feedback. Reading and listening use the same exercise and assessment engines.

See the [unified profile rollout and evidence rules](UNIFIED_PROFILE.md) for the shared calculations, backfill, independent estimates and rollback procedure.

## Entry and goals

Visitors can take the diagnostic before registration or create an account first. Email verification and sign-in preserve the original destination. Claiming a completed guest diagnostic attaches its existing result to the verified student; it does not create a second attempt. Incomplete diagnostics remain preliminary and other modalities remain unassessed.

After the result, `/onboarding` saves target CEFR level, optional exam date, daily budget (15/30/45/60 minutes), timezone, focus areas, maintenance preference, and opt-in email reminders. A failed save cannot complete onboarding or advance the screen. Goals can be skipped and edited later.

Provider sign-in exchanges its short-lived access token at `POST /api/v1/auth/session` for native HttpOnly cookies. Refresh credentials are hashed in PostgreSQL and rotate once. Cookie refresh requires CSRF. The browser does not persist new provider or application credentials in localStorage; existing sessions have a one-time migration path. Logout and identity changes clear cached student queries.

## Learning cycle

`GET /api/v1/students/me/journey` supplies the canonical state, next action, plan, modality coverage, target preparation, weekly activity, access decisions, and projection freshness. Dashboard, practice and recommendation screens share this state.

Plans and task IDs persist per local date. Each task points to published content, a real review, or an existing assessment. Goals, available time and access can replace unstarted tasks with an audit reason. Started and completed tasks retain their identity. Free exploration completes a task only when a matching server-recorded activity exists. Completion and correctness are separate facts.

Practice sessions snapshot exercise revisions and skill tags, group up to ten questions, and reuse the shared grader. The current screen starts up to five questions. Answers are idempotent per session item; a retry cannot grade or charge twice. Pending selections survive refresh in the current browser tab. Listening answers wait for the audio to load. Saved corrections are read-only at `/practice/attempts/:id` and consume no allowance.

Reviews initially fall due after one day, then successful retrieval advances through 3, 7 and 14 days. Failure returns to one day. Viewing a correction records review activity without proficiency evidence. Assessment-question mistakes resolve to available exercises for the same skill and original modality; missing content has an honest empty state.

Timed assessment and writing attempts keep their server deadline on refresh. Writing instructions are pinned to the attempt's revision. An expired or submitted writing attempt offers an explicit new attempt rather than resetting its clock.

## Evidence and progress

Grading and feedback append immutable evidence and durable completion events. Celery projects current StudentSkill estimates, readiness, recommendation state, and historical snapshots. The canonical calculation version is `v3.0.0-learning-journey`; historical evidence and scores keep their original calculation version.

Evidence is scoped by modality and taxonomy. Unknown-version legacy observations remain identifiable. Repeated items/documents count once as independent exposure. A teacher review of an existing production replaces its automated observation for estimation rather than creating a second performance. Mock writing feedback does not establish proficiency.

Progress separates activity, performance, confidence, comparable fresh-question trends, target gaps and modality coverage. Fresh comparisons require multiple unseen documents for the same skill, level, taxonomy, source and calculation version. Evidence is paginated and can be filtered by modality, skill and 7/30/90 days or all history. Activity links open the associated saved work. All labels are training estimates, without official TEF certification claims.

Formal reassessment remains a recommendation using the existing five-successful-activities/seven-day defaults, scoped to modality and skill. Assessment attempt limits and the enforced diagnostic cooldown remain separate access rules.

## Access and production feedback

The billing domain resolves access for exercises, simulations, live conversation,
and feedback using the current catalog, allowances, and grants. Product packaging
is specified in the billing guide. Read current offers and balances from the server.

Existing paid grants and purchased credits are preserved. Included credits expire at billing-period end. Restricted promotional credits remain restricted when consumed or restored. Optional credit spending always displays its cost and requires confirmation. Simulation starts, retries and resumes use one recorded allowance reference. Previous results remain accessible when paid access expires.

Writing and speaking feedback are durable queued jobs. The worker uses saved text/transcripts and the configured provider; failures preserve the work and idempotently restore reserved access. Writing feedback records provider/model/rubric provenance. Teacher changes retain audit history at the paginated, owner-only feedback-history endpoint. New requests recover existing results rather than paying for them again.

## Referrals and retention

Students can share their invitation link or download its QR code. A signed 30-day cookie records valid visits. The latest valid visit before account creation determines the inviter, and attribution is fixed at signup. Rewards require a verified email, a completed diagnostic, and graded practice on three distinct server-recorded days. Each student receives five referral credits that expire after ninety days. The inviter can earn twenty credits per UTC calendar month. The invitee’s welcome reward is independent of that cap. Self-referrals and existing-account attribution are rejected. Students see anonymous qualification milestones.

Students can redeem referral credits for five practice questions (1 credit), a CE + CO mock (2), an AI writing correction (2), an AI oral evaluation (3), or a full mock (5). The full mock unlocks a CE + CO test, one writing correction for each of Sections A and B, and the structured oral evaluation. The activities open in their existing workspaces. Referral credits are separate from wallet credits, paid add-ons, and live conversation minutes. Redeemed access inherits the earliest expiration of the credits used. Included allowances and applicable pack units take priority.

Weekly summaries are shown in-app by default. Email summaries require a verified active account, an explicit preference, SMTP configuration, and the reminder release flag. Delivery records deduplicate weekly sends. Inactivity offers a shorter return plan; a passed exam date links back to goal editing or maintenance mode.

## Writing, speaking, and teacher workflows

Writing preserves `draft → submitted → queued → processing → corrected → returned`
and records correction provenance. The editor shows the pinned instructions, word
count, autosave status, and server deadline. Preserve entered text and revision
ordering on save failure. Submission confirms its consequences and returns an
existing job/result on retry. The result exposes rubric feedback, anchored
annotations, explanations, and relevant practice. Poll queued feedback with
bounded backoff and stop at a terminal state.

Speaking follows briefing/device check, active audio session, evaluation, and
report. Default sessions are 25 minutes. Recover microphone permission and device
errors visibly. The server controls session time and room membership. Show
connection state, transcript/feedback availability, and retryable provider failure.
Use authenticated WebSocket signaling and WebRTC for live audio. Label levels as
estimated and preserve recordings under the approved private-storage policy.

Teacher discovery supports searchable, paginated profiles and availability.
Convert slots to the student's timezone, show price and cancellation terms before
confirmation, and preserve the selected slot across recoverable failures. The
booking domain performs transactional overlap checks, reservation expiry, payment
fulfillment, and notification. Verify actual booking policies in the service.

## Presentation and evidence language

Dashboard, practice, and progress use the shared journey response for the next
activity. Show honest empty, loading, error, and unavailable states. Display the
source, date, modality, and confidence of estimates. Useful French labels include
« Niveau estimé », « Écart à la cible », « Points à consolider », « Indice de
confiance » and « Données insuffisantes ». State explicitly which modalities have
been observed. Activity completion, estimated proficiency, and target readiness
remain separate fields.

## Implementation and verification

Read `app/modules/learning`, `students`, `writing`, `speaking`, `teachers`, and
`bookings` in `apps/api`, and the corresponding frontend features. The current
source controls formulas and thresholds. Calculation changes retain versioned
history and require evidence-based calibration.

Run the API, dedicated worker, and one Celery Beat scheduler. Durable completion,
feedback, and referral work lives in PostgreSQL. Redis transports queued work.
Apply Alembic migrations to head and align release flags on API and worker.
Verify fixture-based journeys separately from live provider and billing flows.
Use the normal quality commands in AGENTS.md and the domain's existing tests.
