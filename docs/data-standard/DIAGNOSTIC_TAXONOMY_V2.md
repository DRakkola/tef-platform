# Diagnostic taxonomy V2 and weighted question tagging

Status: **active in the configured database**, 20 November 2026.
V2 was staged on 19 November, then explicitly activated after the 80 published
legacy exercises were migrated. V1 is deprecated and retained for historical
records. All 214 imported questions have confirmed V2 targets and were published
after automated validation and five explicitly approved, versioned corrections. See
[the rollout and inline review workflow](../architecture/DIAGNOSTIC_TAXONOMY_ROLLOUT.md).

Release: `v2-diagnostic`, UUID `f8f352b8-f56f-4ed3-bf7d-e74c2fb8a8b1`.
Question weighting contract: `question_diagnostic_v1`.

## Purpose and TEF Canada reference

The model connects an assessment item to a specific operation the learner can
practise. It is authored by the platform. Its weights are editorial priors,
which need calibration against student evidence; they are not probabilities of
why a student failed or official TEF scoring coefficients.

The provider describes reading as understanding and processing written information,
with everyday documents, cloze items, text/graph reading, administrative/professional
texts and press articles. These task families inform coverage; they are separate
from the diagnostic skills. See the [official reading preparation reference](https://www.lefrancaisdesaffaires.fr/se-preparer-a-lepreuve-de-comprehension-ecrite-du-tef/).

The [official TEF Canada presentation](https://www.lefrancaisdesaffaires.fr/candidat/test-evaluation-francais/tef-canada/presentation/)
describes reading, listening, writing and speaking. `lexique_structure` is retained
in the legacy platform for practice compatibility; it is not introduced as a fifth
TEF Canada exam module in this release.

## Audit of the current bank

A read-only audit found 214 questions and 214 question tags: one tag per question,
using 29 codes. The live catalog has 97 active nodes, 83 marked assessable, including
legacy trees that overlap with the canonical hierarchy. The canonical V1 seed
contains 43 assessable skills and 14 organizing containers. The larger live count
therefore does not mean there are 83 distinct useful diagnostic targets.

The prior editor evenly redistributed weights on addition/removal and exposed only
a shallow catalog. Its AI-labelled suggestion was a client-side keyword heuristic.
The assessment scoring path also used live tags even when answer scoring used a
frozen delivered version. These behaviors are corrected for the new workflow.

## Hierarchy

Use one `Skill` table with `parent_id`, scoped by `taxonomy_version_id`:

1. Organizing domain/container, such as grammar or information retrieval.
2. Competency family, such as pronoun usage or identifying a specific detail.
3. Assessable micro-skill, such as choosing a direct-object pronoun or interpreting
   an advance-notice deadline.

V2 has 174 assessable leaves and 58 containers. All assessable targets are leaves;
containers remain available for navigation and derived summaries. The catalog is
reusable across the four modalities; a skill carries explicit modality applicability.
Reading is the first question-bank mapping. Oral-specific production and interaction
rubric expansion can be added through subsequent reviewed releases.

Examples:

| Family | Distinct training targets |
| --- | --- |
| Pronouns | Coordinated subject/person; direct object; indirect object; y/en; stressed pronoun |
| Agreements | Noun/adjective; subject/verb; past participle with être; past participle with avoir |
| Verb system | Recognizing a form; selecting a time reference; past habit; background/event; anteriority; future in reported speech |
| Connectors | Cause; consequence; concession; addition; chronology |
| Practical information | Deadline/duration; conditions/exceptions; inclusion/exclusion; required action; scope of a rule |
| Arguments | Central claim; argumentative contrast; quality/limits of evidence; concession; rebuttal |
| Graphs | Proportions; relative ranking; curve descriptions; continuous trends; fluctuations |
| Lexicon | Trainable semantic fields, local meaning, quantified expressions and contextual reformulation |

Do not create one skill for every word, document title or source question. Lexical
fields are tagged when distinguishing vocabulary is necessary to solve the item.
The presence of a housing advertisement alone does not establish a housing-vocabulary
target. Task format, topic, difficulty and estimated CEFR remain separate facets.

The complete source definitions are in
[diagnostic_micro_skills.yaml](../../apps/api/app/modules/admin/seed/diagnostic_micro_skills.yaml).
The offline preparation command emits full JSON/YAML catalogs and a human-readable
catalog can be generated from the same release data.

## Weighted question contract

Each new-style question has:

- One to five active, assessable leaf targets from one taxonomy release.
- Exactly one primary target, with a weight at least as large as the others.
- Finite positive weights totaling **1.0 across the whole question**, tolerance 0.001.
- `DIRECT` or `SUPPORTING` evidence type for each target; the primary is `DIRECT`.
- A rationale explaining the observable contrast and an optional document/option quote.
- An editorial basis: `EDITORIAL_PROPOSAL` until checked, then `REVIEWED`.

A narrow item can have one target at 100%. Add another target only when the answer
contrast needs it. There is no required reasoning/language split. Ancestor nodes
are not tagged alongside their descendants.

Example for a reservation-cancellation item:

| Target | Role | Initial weight | Evidence |
| --- | --- | --- | --- |
| `identify_specific_detail.deadline_duration` | Primary | 0.80 | Direct: interpreting the advance-notice requirement |
| `paraphrase_and_synonym_recognition.sentence_equivalence` | Secondary | 0.20 | Supporting: relating the answer formulation to the document |

The runtime tag resolves the leaf code to a version-specific UUID:

```json
{
  "skill_id": "<version-specific skill UUID>",
  "role": "primary",
  "weight": 0.8,
  "context": {
    "weighting_model": "question_diagnostic_v1",
    "evidence_type": "DIRECT",
    "rationale": "The answer requires interpreting the advance-notice deadline.",
    "evidence_quote": "prévenir au moins 24 heures à l’avance",
    "basis": "EDITORIAL_PROPOSAL"
  }
}
```

Legacy records keep their per-dimension weighting semantics. Conversion is explicit
and converts the whole list together. Adding/removing a target does not silently
rebalance the remaining weights. Publication requires reviewed contexts and an active
release, while draft authoring can use an explicitly selected draft release.

## Evidence and student guidance

New evidence and snapshots record calculation version `v2.1.0-diagnostic`.
Historical rows retain their original calculation version.

The exam/practice item mark stays unchanged. Skill contribution uses its tag weight.
For example, a learner who fails an item carrying 0.8 of a skill and succeeds on an
item carrying 0.2 has a 20% weighted result for that skill; their item score is 50%.

Delivered versions freeze skill IDs, weights and context. Later author edits do not
move previous answers into newly created subskills. Broad historical scores are
retained in the old release rather than copied into each new child.

A joint item outcome is associated evidence, not proof of a causal error in every
tag. Supporting targets carry lower observation trust and are not automatically
recorded as individual mistakes. Precisely reviewed distractor-level attribution
would provide stronger information; the current model does not infer it from a
wrong option automatically.

For new diagnostic evidence:

- Correlated questions and retakes on the same document form one evidence cluster.
- Weighted performance is averaged inside that cluster; the document's influence
  is capped at one observation.
- Default diagnosis calibration requires at least three independent document clusters,
  adequate existing confidence, and enough effective weighted exposure. The confidence
  cap uses total exposure rather than giving a tiny supporting tag a full observation.
- Item evidence and its assessment summary are not counted twice for diagnostic leaves.
- Answers awaiting correction contribute no failed diagnostic skill result.
- Uncalibrated results stay in calibration. A strengths/weaknesses list does not invent
  a weakness just to fill its slots when no sufficiently supported weakness exists.

These are conservative platform defaults, not empirically validated psychometric
thresholds. Question variants should also vary their wording, template and context.
Three cosmetically different copies are not a substitute for independent assessment.

Weakness summaries consume the calibrated diagnostic projection. Recommendations
use the same document-aware estimate and reduce overstated priorities when evidence
is insufficient. Diagnostic recommendations match the exact leaf; when no mapped
drill exists, the competency is named directly rather than substituting a broad
parent exercise. The active release scopes actionable guidance while historical
mastery and recommendation records are retained.

Practice content should tag the same leaf UUIDs. Recommendations can then name an
operation such as choosing COD versus COI or distinguishing a deadline from a
duration, with an estimated confidence and a matching drill. Source document/topic
coverage is reported separately so missing practice content is visible.

## Prepared reading-bank overlay

All 214 supplied questions have proposed targets: 314 tags covering 105 micro-skills.
114 items have one target; 100 have two. The initial two-target editorial split is
80/20, ready for adjustment during review. All proposals remain `PENDING` with
`ready_for_apply=false`; they are not activated or written to the database.

Each proposal records the source question revision and a SHA-256 fingerprint,
original tags, candidate excerpt/options, proposed tags, rationale, and review flags.
It does not change the original portable bank, its immutable import registry,
answers, options, rich presentations or source provenance.

Nine items have additional review flags: B10/B22/B42 may admit an alternative
reading, B37 has an unresolved answer, B62 needs a naturalness check, B34 must retain
its excluded editorial suffix, and E3/E9/E12 use illustrative trend charts whose
invented values must not diagnose numerical precision.

Of the reading-applicable leaves, 113 have fewer than three distinct document
clusters in the proposed bank, including unrepresented targets. This is a curriculum
coverage gap. The release must not turn that missing evidence into student weakness.

## Prepare and introduce the release

From `apps/api`:

```powershell
uv run python -m app.cli.prepare_diagnostic_taxonomy --output <new-directory> --bank <tef-reading.bank.json>
```

The command validates the source bank offline and writes catalog JSON/YAML and a
separate tagging proposal. It never accesses the database. Replacing generated files
requires `--overwrite`; keep reviewed copies separately.

Review the catalog boundaries and representative items first, then the per-question
contrast, evidence and weights. Stage the generated YAML using the existing
`TaxonomySeeder.seed(session, yaml_path, force_archive_others=False)` data-seeding
service. It respects the YAML's draft status and preserves active task metadata.
Activate the release only through the existing taxonomy lifecycle after review.
Apply reviewed targets through version-checked question edits. Existing groups keep
their pinned question revisions until explicitly updated.

The overlay is not a replacement portable-bank import file. The current portable
importer keeps V1 source-catalog support for staging draft content, including after
V1 is archived. It warns that active-release retagging is needed; publication rejects
tags from an inactive release. New diagnostic assignments are a subsequent, reviewed
authoring operation. Supporting a new portable catalog version
is a separate versioned contract change.

The management UI has a paginated, version-scoped, leaf-only picker at
`GET /api/v1/admin/taxonomy/tagging-catalog`. Old releases remain consultable; archived
releases offer no new selectable leaves. The new editor removes the heuristic AI
suggestion and preserves explicit authored weights. Startup seeding preserves an
active newer release and cannot reinsert the legacy reading tree into managed V1/V2.

No database schema migration is needed: the release uses existing versioned skills,
parent relationships, question tag weights/context and frozen question snapshots.

## Verification recorded on 18 November 2026

- All 55 frontend test files pass: 487 tests. TypeScript, Oxlint and the production
  build pass; the repository retains existing lint/bundle-size warnings.
- The combined bank, scoring, taxonomy, readiness and learning regression selection
  passed 219 tests. Following the final pending-evaluation safeguard, an 86-test
  scoring/learning selection passed. The student-progress fixture was corrected to
  select a leaf; its 29-test progress/diagnostic rerun passes.
- The wider backend run reached 864 passing tests and 8 skips. Five existing test
  modules cannot collect because they import the removed `SubSkill` model. The one
  container-based progress fixture failure from that run is fixed and verified above.
- Targeted Ruff and Bandit checks pass. Mypy still reports 40 findings in existing
  imported modules; none are in the new diagnostic modules. The whole repository
  quality gate therefore remains blocked by existing issues.
- Desktop and 390px mobile browser verification passes with no page errors or
  horizontal overflow. A simulated question save preserves 70/30 weights, context
  and `expected_version` through the existing editor. These API writes were mocked.
- The actual source bank passes offline validation. All 314 proposed tag contexts
  validate, each question's weights total 1.0, and all 214 proposals remain pending.

No live taxonomy activation, question retagging, student-data backfill or deployment
was performed. The generated catalog/proposal files are review artifacts. Retired
records remain available for history rather than being deleted or relabelled.
