# Unified student learning profile

The API and worker share one projection in `app/modules/learning/unified.py`. The student experience is in French. The profile uses the four activities from the [TEF Canada examination](https://www.lefrancaisdesaffaires.fr/candidat/test-evaluation-francais/tef-canada/passation/). [Official TEF results](https://www.lefrancaisdesaffaires.fr/candidat/test-evaluation-francais/tef-canada/resultats/) require their own assessment methodology. All platform estimates and readiness signals are educational.

## What changes an estimate

| Activity | Evidence used |
| --- | --- |
| Reading and listening | Timed, submitted, non-diagnostic attempts with a frozen version and a per-modality calibration. The assessment engine checks that all questions required by that calibration were scored. |
| Writing | A and B in the same simulation, with versioned independent work and actual corrections. Use the lower of the two section estimates, consistent with the existing simulation report. |
| Speaking | An evaluated A+B pair with independent turns and section estimates. The evaluator checks evidence volume, source quotes and reviewed audio. The profile uses the saved language estimate. Local training points have no effect. |
| Practice, isolated A or B, diagnostics | Record skill evidence where available. Never infer a current CEFR level from a practice percentage. |
| Declared results | A separate NCLC record per student, modality and exam date. No conversion or effect on practice estimates. |

Each band event is a dated snapshot. The first eligible attempt per material counts toward the baseline, previous and latest results. Further attempts remain visible in history. One result or disagreement between the last two gives limited confidence. Two matching results on different materials support confirmation. Confidence falls at 45 days and reassessment is advised at 90 days. Aging never edits the dated result. Readiness counts modalities where the target was met with consistent, current evidence. The existing account goal applies to all four activities.

## Practice, memory and coaching

The [CEFR profile approach](https://www.coe.int/en/web/lang-migrants/cefr-and-profiles) informs the separate activity views. A versioned set of linguistic concepts links exact examples to the ten oral areas. Reading and listening use existing skill IDs. Writing uses explicit correction labels and conservative pattern matching. Unclassified edits stay in their original correction. Successful detection in writing currently covers the explicit hypothetical construction with *si j'avais*. A missing correction never counts as proof of mastery.

Practice mastery uses a 45-day half-life, with half weight for guided ratings. Comparisons require compatible difficulty, level, section, activity mode, evaluator, rubric and taxonomy where available. Unknown historical assistance stays unconfirmed. A coaching example from a written correction can suggest a spoken check. Evidence always stays in the source modality.

The [IES practice guide](https://ies.ed.gov/ncee/WWC/Docs/PracticeGuide/20072004.pdf) informs delayed retrieval. These thresholds are product defaults to validate with teachers.

- One verified error starts a difficulty. A second independent session establishes recurrence. A verified guided correction records practice.
- Two independent successful activities establish improvement. Three successes across at least two contexts give provisional mastery. The same prompt, an easier prompt and a supplied answer cannot confirm transfer.
- A new independent opportunity at least 14 days after provisional mastery confirms retention. A later error reopens the difficulty. Review intervals are 1, 3, 7, 14 and 30 days.
- The worker ranks recurring problems, weak areas with little evidence, due reviews, other weaknesses and reinforcement. It selects up to two priorities. Marking a drill done records completion. A later independent demonstration on different material supplies its outcome. The 75/100 skill threshold is a training heuristic.
- The free coach sees a bounded summary. Immersion gets opportunities without corrective examples. Examination prompts and the blind grading prompt exclude personal learning history.

## Operations

Use the same `LEARNING_PROFILE_MODE` on API, worker and scheduler. Keep Celery Beat running. Run these commands from `apps/api` on the intended environment.

1. Back up the database and run `uv run alembic upgrade head`. Verify the runtime database role has DML access and RLS bypass for the five new private tables. Public clients must use the authenticated API.
2. Start in `shadow` (default). The existing PostgreSQL completion queue feeds both calculations. Student pages stay on the existing experience. The worker refreshes due reviews and completed drill assignments every 30 seconds.
3. Run `uv run python -m app.cli.learning_profile --student UUID` on representative accounts, then omit the student argument to audit all active students. Each audit transaction rolls back. Inspect counts for duplicate signals, repeated material, non-comparable work and changed bands by modality. The CLI emits counts only. Check unexpected differences against source reports before applying.
4. Use `uv run python -m app.cli.learning_profile --apply` for an approved backfill. It commits by student. Repeating it reuses deterministic observation IDs. Preserve the original assessments, reports and declarations. Do not attach missing assistance or difficulty data by inference.
5. Check pending `learning_completions`, retry counts, due `learning_profile_snapshots.refresh_at` and file erasures. Confirm owners, empty profiles, old results, mismatched levels and actual historical journeys in staging. Set `active` to expose the profile, coaching and new priorities together.
6. Roll back the experience with `shadow` or stop profile projection with `off`. Existing learning and erasure workers remain available. Prefer this switch over a schema downgrade. The downgrade drops profile history, declarations and drill completions, so preserve a backup, stop writers and drain the erasure queue first. Alembic refuses a downgrade with pending files.

## API and privacy

The student role is required for `/api/v1/learning/profile`. GET the root for the summary, or use `/history`, `/difficulties` and `/drills` with limit and offset. History supports modality, kind and code. Difficulties support modality and retained status. POST `/drills/{id}/complete` or `/official` with the usual authenticated CSRF protections. The disabled summary returns null and the subroutes return 404.

The [privacy data map](PRIVACY_DATA_MAP.md) covers export and deletion. Erased accounts are excluded from projection. Retry storage failures from the durable queue without logging transcript text or private keys. Audio expiry leaves verified learning records intact. No student examples belong in incident logs or analytics.

## Verification

Use `uv run pytest tests/test_unified_profile.py` and run the existing journey, speaking, assessment, writing and privacy suites in both activation modes. From `apps/web`, run `LEARNING_QA_URL=http://127.0.0.1:5173 node tests/unified-profile.browser.mjs` against the local Vite server. The browser test uses fixture responses and writes screenshots to `test-results/unified`. Use the existing speaking voice browser test for launch, coaching and reports. Live provider accuracy, accent handling and thresholds need separate validation with consenting speakers.
