# Student learning journey

The student home is **Today** (`/dashboard`). It connects the existing guest diagnostic and account flows to goals, durable practice, corrections, reviews, progress, simulations, and production feedback. Reading and listening use the same exercise and assessment engines.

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

The billing domain makes one access decision for exercises, simulations and automated feedback. Starter has ten graded reading/listening questions per local day, one new simulation per calendar month, and one trial each for writing and speaking. Prep has unlimited published reading/listening practice and simulations within assessment attempt rules, plus twenty shared AI credits per billing period. Writing costs one credit and speaking two. The first allowance timezone is retained to prevent timezone edits from resetting usage.

Existing paid grants and purchased credits are preserved. Included credits expire at billing-period end. Restricted promotional credits remain restricted when consumed or restored. Optional credit spending always displays its cost and requires confirmation. Simulation starts, retries and resumes use one recorded allowance reference. Previous results remain accessible when paid access expires.

Writing and speaking feedback are durable queued jobs. The worker uses saved text/transcripts and the configured provider; failures preserve the work and idempotently restore reserved access. Writing feedback records provider/model/rubric provenance. Teacher changes retain audit history at the paginated, owner-only feedback-history endpoint. New requests recover existing results rather than paying for them again.

## Referrals and retention

Students can share their invitation link or download its QR code. A signed 30-day cookie records valid visits. The latest valid visit before account creation determines the inviter, and attribution is fixed at signup. Rewards require a verified email, a completed diagnostic, and graded practice on three distinct server-recorded days. Each student receives five referral credits that expire after ninety days. The inviter can earn twenty credits per UTC calendar month. The invitee’s welcome reward is independent of that cap. Self-referrals and existing-account attribution are rejected. Students see anonymous qualification milestones.

Students can redeem referral credits for five practice questions (1 credit), a CE + CO mock (2), an AI writing correction (2), an AI oral evaluation (3), or a full mock (5). The full mock unlocks a CE + CO test, one writing correction for each of Sections A and B, and the structured oral evaluation. The activities open in their existing workspaces. Referral credits are separate from wallet credits, paid add-ons, and live conversation minutes. Redeemed access inherits the earliest expiration of the credits used. Included allowances and applicable pack units take priority.

Weekly summaries are shown in-app by default. Email summaries require a verified active account, an explicit preference, SMTP configuration, and the reminder release flag. Delivery records deduplicate weekly sends. Inactivity offers a shorter return plan; a passed exam date links back to goal editing or maintenance mode.

## Deployment and operations

Apply Alembic migration `0053_student_learning_journey`. It adds twelve tables plus nullable fields on credit grants and writing task versions. Downgrade is guarded against discarding live restricted credits, reservations or processing jobs. The migration was applied to the configured development database and verified at head.

Run the API, Celery worker **and Celery Beat**. Compose and Render run Beat with the dedicated worker and set `EMBEDDED_CELERY_ENABLED=false` on the API, so only one scheduler runs. Standalone startup retains its embedded-worker default. Beat drains persisted completion events, queued feedback and referral qualification, and sends bounded batches of opted-in weekly reminders. Redis transports work but is not the authoritative queue of learning completions or feedback jobs. Projection retries use backoff; the journey response exposes pending/stale status.

Release settings default to disabled:

- `LEARNING_PAID_PACKAGES_ENABLED`: requires active Prep catalog prices and enabled/configured advertised AI capabilities before checkout is offered.
- `LEARNING_REFERRALS_ENABLED`: enables sharing and qualification after Alembic revision `0062_billing_runtime_grants`. On the hosted development database, use the database owner connection for Alembic so the migration can grant the existing backend role access to the two billing tables. The catalog lists AI redemptions as unavailable when their providers or flags are disabled. Keep this flag aligned on the API and worker.
- `LEARNING_REMINDERS_ENABLED`: requires `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, and optional SMTP credentials.

AI feedback also requires `GEMINI_API_KEY` and the existing `AI_WRITING_ENABLED`/`AI_SPEAKING_ENABLED` flags. No price or currency is invented by the student screens. External AI responses, payment checkout and email delivery need configured-service acceptance testing before enabling their release gates.

Monitor `learning_activation_total`, `learning_first_practice_total`, `learning_return_practice_total`, `learning_activity_completed_total`, `learning_projection_completed_total`, `learning_broken_recommendation_total`, `learning_processing_failed_total`, `learning_quota_denied_total`, `learning_referral_rewarded_total` and `learning_referral_rejected_total`, together with persisted job/event status and referral/credit ledgers. Fresh-question improvement is derived from versioned evidence, not activity counts. These counters are process-local; aggregate API and worker metrics in the deployment's monitoring collector.

## Verification

Automated coverage includes cookie refresh/rotation, ownership, failed goal saves, stable plans, exact completion matching, pinned revisions, practice retries, quotas, explicit credit confirmation, refunds, canonical projections, independent exposure, spaced review, opt-in reminders, referral milestones and frozen migration round trips.

`apps/web/tests/learning-journey.browser.mjs` checks desktop and mobile navigation, interrupted saves, refresh recovery, saved feedback, goal-save failure, honest modality coverage, referral status and horizontal overflow using mocked identity/content APIs. The existing entry/auth and assessment tests cover the guest/account-first paths. Production provider calls, real charges and real emails are not part of these mocked browser checks.

Verification results for this implementation: 560 frontend tests passed; frontend lint, TypeScript and production build passed. The affected backend release regression set passed 170 tests (one existing skip); the final baseline/usage/projection checks passed separately. New backend modules pass Ruff. Desktop (1440 px) and mobile (390 px) browser checks passed. Alembic upgrade SQL generation and the migration round trip passed; the development database is at `0053_student_learning_journey`.

Repository-wide gates are not fully green: four legacy taxonomy test files still import the removed `SubSkill` model, and a content-studio test still calls its removed endpoint. Full mypy reports existing cross-domain typing debt. Bandit reports 36 low and five medium findings, with no high-severity findings; dependency auditing reports 44 advisories across six installed packages. No gate was disabled or skipped to hide those results. Resolve this repository-wide debt before a production release.

## Practice and simulation rollout

Apply Alembic revisions `0063_practice_modes` and `0064_learning_simulations` before deploying the new API and frontend. Run a worker and Celery Beat with the existing production correction configuration. Beat releases unused reservations after their deadline.

Publish a mixed reading and listening assessment, writing tasks for sections A and B, and active speaking scenarios for both sections. Use the existing content workflows to confirm that the forms are playable. The full simulation quotes access against these forms.

Set reviewed comprehension calibration on the draft assessment via `PUT /api/v1/admin/content/assessments/{id}` before publishing. The `cefr_calibration` field holds a version and a map keyed by `reading` and `listening`. Each modality defines the exact pinned `question_ids` and reviewed minimum percentage `thresholds` by CEFR band, starting at zero. Each question belongs to one modality. Publish a new form version for revised mappings. Internal estimates use these reviewed thresholds and preserve the assessment version as historical evidence. Writing and speaking use the configured production rubrics and exclude mock evaluator output.

Verify the first publication with a student account through the catalog, quick practice, progression, access quote, timed components and graded results. Check the credit ledger after confirmation, resume and release. Track quick-round opens, resumes and completions using the existing telemetry.
