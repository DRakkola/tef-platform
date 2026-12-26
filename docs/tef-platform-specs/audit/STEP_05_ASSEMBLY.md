# Step 05 · Assessment templates and frozen forms

26 December 2026 · Started at `9d9c0a7` on main with only .omx activity changes. [Step 04](STEP_04_METADATA.md) supplied schema 2 revisions. The [product vision](../PRODUCT_VISION.md) calls for fresh practice and traceable review. This implementation covers flexible CE/CO tests. No official distribution, cost policy or psychometric equivalence is assumed.

## Pick up here

Use the same working tree. These changes are uncommitted. Run `git status --short` as well as `git diff` to see the new files. Apply Alembic 0076 to a development database before starting the updated API. Do not use production for fixtures.

1. In `/admin/assessments` create a reading draft with no fixed sections. Open **Contenu → Configurer un modèle**. Set a quota, optionally narrow it to a CEFR target, category or difficulty and enter a minimum for a published skill code. Save, verify, then publish. Mixed tests need both CE and CO quotas.
2. As a learner with access, open `/assessments/{id}`. Check the planned count, duration and existing access quote. Start, note the first question on `/attempts/{id}`, reload, answer and submit. Review the same prompt in results.
3. With only one eligible form, repeat after completion. Expect 409 `ASSEMBLY_INFEASIBLE` and unchanged attempts and usage. A passing publication check cannot guarantee supply for each learner.

### 05A · Selection

Under `apps/api/app/modules/assessments/`, `template_config.py` validates cells and skill minima. `assembler.py` ranks intact units with a server seed and bank exposure counts. Matching assigns questions to distinct quota slots. Backtracking rejects identity collisions, repeated stimuli across units, enemy pairs and unmet skills. Search stops after 20,000 trials and reports `search_limit` separately from proven scarcity. No silent relaxation.

`template_service.py` loads current published schema 2 revisions and active taxonomy mappings. It reuses group contexts, gap-set keys and listening audio checks. Publication runs 100 seeded smoke draws. At start the exposure window combines the last ten delivered attempts and the UTC date window of 30 days. The SQL aggregates bank use and limits personal history to the owner. Candidate selection uses a maximum of 80 slots, an implementation bound for these tests.

### 05B · Storage and lifecycle

- `apps/api/alembic/versions/0076_assessment_forms.py` adds nullable `template_config` to assessments and assessment_versions and `form_snapshot` to attempts. Existing fixed assessments and diagnostics keep their readers. A published AssessmentVersion is shared. Each attempt owns a private immutable selection referencing that version, so a second learner cannot replace the first learner's form.
- `assessments/service.py` resumes the existing attempt under the owner lock before assembly. The selected form and `AttemptDeliveredItem` rows are written before the existing usage operation in the same transaction. The snapshot records seed, selection and exposure versions, template, candidate revision IDs and counts, selected units, ordered item pins and policies. Option order, private answers and stimulus content resolve through pinned revisions.
- `assessments/publication_views.py`, `router.py`, `models.py` and `schemas.py` share those pins across delivery, document authorization, answer checks, grading and review. The student response adds optional `planned_question_count` to describe a test before selection. No seed or private blueprint is exposed.
- Downgrade to 0075 removes all three columns. On a populated system retain the schema and the compatible form reader until all affected histories are preserved. A downgrade cannot reconstruct selections or remove already recorded exposure history.

### 05C · Authoring and learner experience

`admin/assessment_api.py` adds admin-only, CSRF-protected `PUT /api/v1/admin/assessments/{assessment_id}/template`. Extend `admin/assessment_management.py`, `assessment_schemas.py`, `models.py` and `service.py` for draft edits, version counts, validation, publication and forks. The new contract needs no individually selected question IDs.

```json
{"kind":"TEST_TEMPLATE","cells":[{"section":"CE","count":5,"level":"B2","difficulty":3,"category":"CE2","response":"single_choice"}],"skills":{}}
```

The admin workspace uses repeatable quota fieldsets inside the existing tabs and shared shadcn Card, Select, Input, Label, Button and Alert components. See `apps/web/src/features/admin/assessments/{AssessmentWorkspacePage,TemplateEditor}.tsx` and `api.ts`. Under `features/assessments/`, `AssessmentDetailPage.tsx`, `AssessmentSummary.tsx`, `types.ts` and `useAssessmentDetail.ts` show the planned size and practice label. `useActiveAttempt.ts` scopes the query cache to the attempt so preview data cannot replace the delivered form.

## Limits for the next agent

- New templates accept one-point, single-choice items without penalties. The student runner currently sends a single option ID. Other response editors and student-configurable choices need separate end-to-end contracts. Legacy fixed tests remain available. Skill minima require known taxonomy codes.
- Official publication returns `SIMULATION_PROFILE_UNAPPROVED` pending [15 §3](../15_OPEN_DECISIONS_AND_CONFIG.md). The pure selector tests the 40-item rule and shared SOURCE duration budget, but official bank timing extraction, single-play navigation and full simulations are inactive. No new EE/EO selection, credit policy or timer engine was enabled.
- Enemy exclusions consume explicit `enemy_question_ids` in frozen bank payloads. No new editorial field or historical inference was added. Missing schema 2 mappings, missing required groups and unknown group policy exclude candidates. No learner history is backfilled.
- Before a large rollout, measure pool loading and the 100 synchronous publication draws on a production-sized copy. Test simultaneous generated starts on PostgreSQL and a real multi-document CO bank. This run used synthetic fixtures. No approval to deploy or continue to Step 06 is implied.

## Verification

From `apps/api` the pre-change assessment management, bank foundation, assessment and simulation suites passed 54 cases. The final selection below passed 157 tests with two deprecation warnings, including seven in the new suite. The full backend suite was not rerun. Ruff lint and format passed, mypy passed, Bandit reported no issues and pip-audit reported no known vulnerabilities.

```powershell
uv run pytest tests/test_form_assembly.py -q --tb=short --show-capture=no --log-disable=aiosqlite
uv run pytest tests/test_form_assembly.py tests/test_assessment_management.py tests/test_assessments.py tests/test_question_bank_foundation.py tests/test_student_practice_simulations.py tests/test_question_lifecycle.py tests/test_student_assessment_flow.py tests/test_diagnostic_reading.py tests/test_guest_diagnostic.py tests/test_assessment_management_migrations.py -q --tb=short --show-capture=no --log-disable=aiosqlite
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run bandit -r app
uv run pip-audit
```

On disposable `postgres:17-alpine`, testing mode and both database URLs pointing at the same new loopback database, ran `uv run alembic heads`, `uv run alembic upgrade head`, `uv run alembic downgrade 0075_task_metadata`, `uv run alembic upgrade head`, `uv run alembic current`. Single head 0076 confirmed. `uv run pytest -p migrated5 tests/test_form_assembly.py -k generated -q --tb=short --show-capture=no --log-disable=aiosqlite` passed one integration test, six deselected. The temporary local pytest plugin replaced only the test session factory with a migrated asyncpg session using NullPool, autoflush off and expire_on_commit off. It is not a project dependency. Containers were stopped.

From `apps/web`, `pnpm test` passed 609 tests in 73 files. After narrowing the editor format, `pnpm test tests/AssessmentManagement.test.tsx tests/AssessmentTaking.test.tsx tests/AssessmentDetail.test.tsx` passed 30. `pnpm lint` passed with warnings and `pnpm build` passed including TypeScript, with a chunk-size warning. Reproduce the browser checks in a second terminal with Vite running via `pnpm exec vite --host 127.0.0.1 --port 5293 --strictPort`.

```powershell
$env:ASSESSMENT_QA_URL="http://127.0.0.1:5293"
$env:PLAYWRIGHT_CHANNEL="chrome"
$env:ASSESSMENT_QA_OUTPUT="$env:TEMP/tef-step05-10bb3"
node tests/assessment-template.browser.mjs
$env:TEMPLATE_QA="1"
node tests/student-assessment.browser.mjs
```

Chrome used intercepted API fixtures. Inspected the workspace at 390, 768, 1024 and 1440 px and student preview and runner at 390 and 1440 px. Checked overflow, keyboard opening of the level selector, quota addition/removal, skill entry, saving, validation, publication, read-only reload, start confirmation and resume. Removed an empty tracking grid on fresh drafts, corrected an encoding issue in the format label and avoided a zero-question preview. Screen-reader behavior, dark theme, live provider audio and end-to-end browser use against a real database remain unverified.
