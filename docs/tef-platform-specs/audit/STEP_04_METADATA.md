# Step 04 · Versioned content metadata

26 December 2026 · [Approved boundaries](../15_OPEN_DECISIONS_AND_CONFIG.md#102-step-04--versioned-metadata)

## Compatibility inventory

The existing bank serializer writes schema 1. It preserves private options and weights but does not establish the taxonomy release, resolved code or stimulus revision ID. Lifecycle fixtures demonstrate pre-section items with two dimension totals of 1.0 each. Content Studio also permits flexible inline questions with neither a target nor mappings. Older assessment snapshots may omit question revision IDs. Old writing drafts lack criteria storage and a scenario may identify only a logical rubric.

These records retain their existing readers. Pre-section bank records and untagged, untargeted inline questions can still produce schema 1. The existing fixed-test lookup by current version remains limited to legacy snapshots. It cannot establish historical eligibility. An adaptive delivery with no pin stays unpinned. No migration guesses a release, assigns equal weights or reclassifies flexible practice as official.

For mapped publication the shared writer validates the whole sum within 0.000001 in addition to the applicable authoring rules. The snapshot stores the editorial category, CE/CO identity, target, difficulty, response, optional task and stimulus, active taxonomy release and skill identities. A correction requires a new revision. The schema number is independent of the question revision. Assessment snapshots and adaptive delivery records retain matching group revision IDs when available. The private key remains server-side. Raw points still use the response scoring strategy. Neither the two-versus-three target decision nor any evidence policy is activated here.

WritingTaskVersion keeps section_a / section_b (EE_A / EE_B), target level and criteria. SpeakingRevision keeps the same section names for EO_A / EO_B and the target level. Published scenarios pin the referenced rubric. A legacy null pin retains the prior logical lookup, which cannot prove historical rubric identity. Free conversation remains practice.

## Read-only inventory

Run on an authorized PostgreSQL copy at head before any backfill. Counts on the disposable test database have no production significance. For detailed editorial review, run audit_published_question_metadata on the relevant question_versions.snapshot_payload in bounded batches. Keep revision IDs and issue paths only. Review legacy and malformed snapshots separately from missing links.

```sql
BEGIN READ ONLY;
SELECT count(*) AS revisions,
       count(*) FILTER (WHERE (snapshot_payload->>'snapshot_schema_version') IS DISTINCT FROM '2') AS legacy,
       count(*) FILTER (WHERE snapshot_payload->>'tef_section' IS NULL) AS missing_category,
       count(*) FILTER (WHERE snapshot_payload->>'target_cefr' IS NULL) AS missing_target,
       count(*) FILTER (WHERE snapshot_payload->>'taxonomy_version_id' IS NULL) AS missing_release
FROM question_versions;

SELECT count(*) FILTER (WHERE a.question_version_id IS NULL) AS no_answer_pin,
       count(*) FILTER (WHERE a.question_version_id IS NOT NULL
                         AND v.question_id IS DISTINCT FROM a.question_id) AS conflicting_answer_pin
FROM attempt_answers a LEFT JOIN question_versions v ON v.id = a.question_version_id;

SELECT count(*) FILTER (WHERE d.selection_meta->>'question_version_id' IS NULL) AS no_delivery_pin,
       count(*) FILTER (WHERE d.selection_meta->>'question_version_id' IS NOT NULL
                         AND v.question_id IS DISTINCT FROM d.question_id) AS conflicting_delivery_pin
FROM attempt_delivered_items d LEFT JOIN question_versions v
  ON v.id::text = d.selection_meta->>'question_version_id';

SELECT count(*) AS unknown_criteria FROM writing_tasks WHERE evaluation_criteria IS NULL;
SELECT count(*) AS unresolved_rubric FROM speaking_revisions
WHERE kind = 'scenario' AND published AND data->>'rubric_id' IS NOT NULL AND rubric_revision_id IS NULL;
ROLLBACK;
```

## Rollout and rollback

Apply 0075 after 0074 before using the new writers. Both columns are nullable. The self-reference restricts deletion of a pinned rubric. No rows are rewritten by a backfill. Only a unique matching question revision in the attempt's immutable assessment snapshot or original delivery log can justify a future repair. Require agreement with all existing pins and the question ID. Leave absent, conflicting and ambiguous links out of new evidence until reviewed. Correct metadata by publishing a new revision. Never overwrite an old snapshot with current taxonomy or rubric data.

For populated rollback retain the columns and frozen history and switch application readers. Downgrading to 0074 discards draft criteria and rubric revision links. Re-upgrade restores structure only. Downgrading below 0074 also loses evidence. Migration round trips are for disposable databases.

## Verification on 26 December 2026

The checkout started clean at `45de25d`. The focused baseline passed 147 tests with two warnings. The [Step 03 backend run](STEP_03_VERIFICATION.md) recorded 1,241 passes, four skips and 14 warnings. An intermediate full run here caught two regressions in Content Studio publication and legacy answer linkage. Both paths now recognize the explicit schema 1 marker.

Commands ran in `apps/api` unless indicated. Counts overlap. The full run used the disposable concurrency database via TEST_POSTGRES_URL, with DATABASE_URL and DIRECT_DATABASE_URL unset. The PostgreSQL migration and publication checks used a distinct loopback database in a disposable postgres:17-alpine container. The temporary migrated fixture substituted its async session for the SQLite test session, with autoflush disabled. No provider credentials or production data were used.

```bash
uv run pytest tests/test_{glps_evidence_contracts,question_lifecycle,bulk_question_operations,content_studio,question_bank_foundation,assessment_management,question_v2_scoring,writing}.py -q --tb=short --show-capture=no --log-disable=aiosqlite
uv run pytest tests/test_{glps_evidence_contracts,question_lifecycle,bulk_question_operations,content_studio,question_bank_foundation,assessment_management,question_v2_scoring,writing,task_metadata}.py -q --tb=short --show-capture=no --log-disable=aiosqlite
uv run ruff check .
uv run ruff format --check .
uv run mypy app
uv run bandit -r app
uv run pip-audit
source /tmp/tef04/pgenv
unset DATABASE_URL DIRECT_DATABASE_URL
uv run pytest -q -rs --tb=short --show-capture=no --log-disable=aiosqlite
git diff --check
```

The migration checks ran before the PostgreSQL publication tests. The inventory below ran from the repository root. The temporary environment, container ID file and pytest plugin paths belong to this run only.

```bash
source /tmp/tef04/pgenv
uv run alembic heads
uv run alembic upgrade head
uv run alembic downgrade 0074_evidence_events_and_contributions
uv run alembic upgrade head
uv run alembic current
PYTHONPATH=/tmp/tef03:$PWD:$PWD/tests uv run pytest -p migrated tests/test_question_lifecycle.py tests/test_task_metadata.py -k 'versioned_publication or publication_pins_rubric or publication_freezes_criteria' -q --tb=short --show-capture=no
cd ../..
sed -n '/^BEGIN READ ONLY;/,/^ROLLBACK;/p' docs/tef-platform-specs/audit/STEP_04_METADATA.md | docker exec -i "$(cat /tmp/tef04/pgid)" psql -U postgres -v ON_ERROR_STOP=1
```

- The full backend rerun passed 1,260 tests with four pre-existing skips and 14 warnings. Two cases require live provider opt-in, one checks SQLite foreign keys and one depends on a generated recommendation. No tests were disabled. After extending the adaptive historical-read assertions, the focused rerun passed 166 tests with two warnings and the migrated PostgreSQL subset passed all 12 selected tests.
- Ruff checked the repository backend and confirmed formatting across 523 files. Mypy passed for 316 app files with two existing notes about untyped bodies. Bandit reported zero issues and pip-audit reported no known vulnerabilities.
- PostgreSQL upgraded to 0075, downgraded to 0074 and returned to the single 0075 head. The inventory query executed successfully against six fixture revisions. SQLite migration tests retained existing rows through both upgrades and the downgrade.
- No frontend, browser product QA, live provider calls or production migration. This step changed backend behavior and its tests only.
