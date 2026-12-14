# Skill system and taxonomy

This is the architecture entry point for taxonomy, question tagging, student
evidence, and recommendations. Current contracts live in the
[diagnostic taxonomy](docs/data-standard/DIAGNOSTIC_TAXONOMY_V2.md),
[question bank](docs/architecture/QUESTION_BANK_FOUNDATION.md), and
[learning guide](docs/LEARNING_ENGINE.md).

## Identity and hierarchy

Use the existing `Skill` model with `parent_id` and `taxonomy_version_id`.
Organizing domains and competency families support navigation. Active assessable
leaves represent trainable operations. Separate exam modality, task type, skill,
response format, topic, difficulty, and estimated CEFR level.

The application diagnostic release is `v2-diagnostic`, with 174 assessable leaves
and 58 containers. Its source is `apps/api/app/modules/admin/diagnostic_taxonomy.py`,
combining `seed/taxonomy_v1.yaml` with `seed/diagnostic_micro_skills.yaml`.
The V1 seed remains the portable source binding and historical baseline. Portable
imports may stage old source tags as drafts, while publication requires reviewed
active-release tags. Use the configured database's active release for runtime
validation and the packaged catalog for portable source identity.

Keep labels separate from stable codes and UUIDs. Resolve aliases explicitly and
reject ambiguous matches. Versioned source definitions and Alembic migrations
provide model history. A copied Markdown code table is unnecessary for consumers.

## Question tagging

The diagnostic weighting contract is `question_diagnostic_v1`. Each question has
one to five active assessable leaves from one release, exactly one primary target,
finite positive weights totaling 1.0 within tolerance 0.001, and a rationale.
The primary target is direct evidence and has a weight at least as large as every
other target. Other targets declare `DIRECT` or `SUPPORTING` evidence. Record
editorial proposal/review status and an optional grounded quotation.

Tag a skill when solving the item requires that operation. Document topic or a
word appearing in the passage alone does not justify a target. Containers remain
available for summaries and navigation. Skill modality and task compatibility are
validated server-side. Preserve the portable source tags and reviewed runtime
tags with explicit provenance when they differ.

## Lifecycle and history

Taxonomies move through draft, active, deprecated, and archived states under the
existing service rules. Activation is an explicit admin operation with validation
and audit. Preserve questions, attempts, evidence, and estimates associated with
older releases. Retagging creates reviewed revisions. Mastery does not silently
transfer across incompatible taxonomy releases.

Check usage across primary, secondary, child, exercise, writing, speaking, and
learning references before changing or deleting a competency. Prefer controlled
deprecation and explicit replacement relationships when history exists. Schema
changes use Alembic and register model imports in its environment.

## Evidence and estimates

Evidence records pin the scored question or production revision, source,
modality, taxonomy, calculation version, and available provenance. Repeated work
on one item or document does not create independent exposure. Teacher review of
an existing production supersedes its automated observation for estimation.
Activity completion, observed correctness, confidence, estimated proficiency,
and target readiness have separate meanings.

Celery projects learning state from durable PostgreSQL evidence and completion
records. Redis carries ephemeral transport/cache state. Use the shared assessment
and learning engines for reading and listening. Display missing evidence and
unassessed modalities explicitly. Describe all platform levels as estimates.

## Entry points and verification

Read `admin/taxonomy_service.py`, `taxonomy_seeder.py`, `diagnostic_taxonomy.py`,
`taxonomy_integrity.py`, the assessment models/serializer/validation engine, and
`learning/readiness_engine.py` in `apps/api/app/modules`. Use the existing taxonomy
router and schemas for API shapes and compatibility checks.

Verify seed determinism, active-release uniqueness, hierarchy integrity,
modality/task compatibility, weighted tags, historical replay, safe retirement,
admin authorization, and frozen revisions. Older audit concerns needing
reproduction are retained in [the debt register](docs/TECHNICAL_DEBT.md).
