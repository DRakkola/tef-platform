# TEF Canada data standard 2.1

**Contract:** `tef.bank.v2.1.0`
**Catalog:** `tef.canada.catalog.v1.0.0`  
**Normative terms:** MUST is mandatory; SHOULD needs a documented reason to depart;
MAY is optional. JSON Schema controls shape; this document and semantic validation control
meaning. A malformed or contradictory record MUST NOT be silently repaired by an importer.

## 1. Purpose and scope

This is the interchange and authoring standard for French learning content targeting TEF
Canada. It covers CE, CO, EE and EO, shared materials, separately scored objective items,
production tasks, editorial enrichment and explicit practice extensions. It does not
prescribe database table names or HTTP payloads. It supersedes earlier proposed portable
question formats for this replacement-importer project; existing data requires an adapter.

French is implicit. There is no `language` or nested `original_data` property. Original
wording, metadata labels, numbering, provenance and meaningful presentation MUST remain
available in their designated fields. Source documents may be retained as separate assets
or external source references; that is not a nested copy of every original record.

There are two activity modes:

* `TEF_CANADA_FORMAT`: content intended to follow a verified module/task profile. This is
  a format-compatibility claim, not a claim that an item was issued or calibrated by CCI.
* `PRACTICE_EXTENSION`: an educational interaction outside those profiles. It MUST NOT
  be presented as an official examination item. Its `profile_code` is null.

## 2. Examination reference and limits

The public examination rules establish this baseline:

| Profile | Required examination behavior |
| --- | --- |
| `CA_CE` | 40 single-choice items, four options each, 60 minutes, free navigation |
| `CA_CO` | 40 single-choice items, four options each, 40 minutes, forward navigation, one automatic playback per recording |
| `CA_EE_A` | Article continuation; 25 minutes; at least 80 added words |
| `CA_EE_B` | Opinion letter to a newspaper; 35 minutes; at least 200 words and three arguments |
| `CA_EO_A` | Interactive information-seeking role-play; 5 minutes |
| `CA_EO_B` | Interactive persuasion role-play; 10 minutes |

These profiles summarize the [official examination format](https://www.lefrancaisdesaffaires.fr/candidat/test-evaluation-francais/tef-canada/passation/),
[writing examples](https://www.lefrancaisdesaffaires.fr/wp-content/uploads/2024/10/tef-exemples-epreuve-ee.pdf)
and [speaking examples](https://www.lefrancaisdesaffaires.fr/wp-content/uploads/2024/10/tef-exemples-epreuve-eo.pdf).

The [reading booklet](https://www.lefrancaisdesaffaires.fr/wp-content/uploads/2024/10/tef-exemples-epreuves-ce.pdf)
demonstrates shared documents, separately numbered blanks, document sets and graphs.
The [listening booklet](https://www.lefrancaisdesaffaires.fr/wp-content/uploads/2024/10/tef-exemples-epreuves-co.pdf)
demonstrates drawing-based options and recordings supporting multiple questions. Its
activity timings vary. A timing taken from one activity MUST NOT become a universal default.
These are example booklets, not complete test forms or difficulty-calibrated item banks.

CE/CO raw scoring is 1 for correct and 0 for incorrect or unanswered. Raw totals are not
official TEF scores. Official results use calibrated scoring; production is assessed using
standardized evaluation grids. This package defines platform practice rubrics only and no
official score conversion. See [official evaluation information](https://www.lefrancaisdesaffaires.fr/candidat/test-evaluation-francais/tef-canada/resultats/).

`catalog.json` is the machine-readable snapshot of these requirements, with source URLs
and verification date. Every task, format and skill code in it is **our internal identifier**.
The task dictionary is a practical classification of the cited examples, not a claim to
reproduce an official coded taxonomy or confidential test blueprint. Public rules may
change; a changed profile requires a new catalog version and compatibility review.

## 3. Envelope and identity

Every export is one UTF-8 JSON object with the following required fields:

| Field | Meaning |
| --- | --- |
| `schema_version` | Exactly `tef.bank.v2.1.0` |
| `catalog_version` | Exactly `tef.canada.catalog.v1.0.0` |
| `export_id` | Stable identifier of this export artifact; new export, new ID |
| `exported_at` | Actual export timestamp with timezone, RFC 3339 |
| `export_purpose` | `DATA` or `EXAMPLE`; examples are never delivery-ready |
| `sources` | Source publications/collections, not learner question material |
| `assets` | Binary asset manifests; no binary/base64 content in JSON |
| `rubrics` | Versioned platform evaluation criteria |
| `stimuli` | Shared materials |
| `question_groups` | Ordered activities and their context |
| `questions` | Objective items or whole production tasks |

IDs MUST be stable strings matching the schema pattern, maximum 128 characters. A
namespaced ID such as `COLLECTION42:Q:001` is recommended. IDs MUST NOT be generated from
array positions or mutable question text. Internal application UUIDs are assigned by the
importer and are not source identifiers.

An entity identity is `(entity type, id)`; a snapshot identity additionally includes
`revision`, an integer starting at 1. No duplicate snapshot may occur within a collection.
Every cross-record reference is exactly `{"id":"...","revision":1}`. References are typed
by their property, or explicitly by `entity_type` in derivations. Block, field, gap and
option IDs are local to their documented parent, not globally unique bank identities.

An export MUST be self-contained for referenced entity snapshots, including ancestors in
`derived_from`. External bibliographic URLs and declared external asset locators are the
only external references. Import deduplication MUST key on snapshot identity; different
content at the same snapshot is a conflict, not an upsert.

All entity revisions, including sources and assets, are immutable in interchange. Any
change produces a new revision. New group revisions reference changed question/stimulus
revisions explicitly. A delivered attempt MUST retain its resolved snapshot bundle. It
MUST NOT load "the latest" stimulus when reviewing an old answer. `--previous` detects
conflicting reuse against one earlier valid export; the production registry must enforce
immutability across its complete history.

An empty envelope is a valid preparation artifact, not a usable learning activity.

## 4. Shared entity metadata

Assets, rubrics, stimuli, groups and questions contain:

| Field | Meaning |
| --- | --- |
| `id`, `revision` | Identity and immutable revision |
| `provenance` | Entity-level authorship, sources, derivation and changes |
| `review` | Content review assertion, independent of answer and classification review |
| `source_metadata` | Exact original metadata names and values not otherwise represented |

Free-form `source_metadata` and `additional_metadata` MUST NOT contain credentials, raw
binaries, executable content or a replacement nested original record. They MUST NOT supply
shadow values for controlled fields. Preserve unfamiliar labels here and flag their
mapping as unresolved. Changing a label into a controlled code does not erase the label.

### Provenance

`origin` is `SOURCE_AUTHORED`, `HUMAN_AUTHORED`, `AI_AUTHORED`, `ADAPTED` or `UNKNOWN`.
Imported does not mean human-authored; copying an AI source does not change its authorship.
Unknown authorship remains `UNKNOWN`.

`creator_ref` and `created_at` preserve the creator identity and original creation time
when known; otherwise they are null. Newly HUMAN_AUTHORED content needs creator attribution
before delivery. Imported source attribution may instead reside in the source publication.
Do not substitute import time for an unknown original creation time.

`source_refs` holds locators with `source`, `pages` (printed one-based pages),
`item_reference`, `section_label`, and `question_number`. The latter three are nullable
strings: preserve numbering such as `14bis`, and never derive section labels from numbers.
A source entity records `title`, `kind`, `uri`, `file_label`, optional file `sha256`,
`attribution`, `usage` (`PERMITTED`, `UNKNOWN`, `RESTRICTED`) and `usage_note`.
Source locators identify evidence; they do not establish permission by themselves.

`derived_from` holds typed snapshot references. Rewritten questions, translations of task
wording, changed options and newly generated questions based on an existing record require
derivation/source attribution. Self-links and derivation cycles are invalid. Unchanged
shared source material is a stimulus reference, not a claim that a new question appeared
in that source.

`generator` is null or contains nullable `provider`, `model`, `prompt_version`, and
`parameters`. Unknown values remain null. AI-authored content or AI changes cannot be
delivery-ready without generator identification. Do not reconstruct unknown model names.

`changes` records JSON-pointer `field_path`, change `kind` (`NORMALIZATION`, `CORRECTION`,
`ENRICHMENT`, `GENERATION`), `method` (`DETERMINISTIC`, `HUMAN`, `AI`), explanatory `note`
and a `review`. Store the earlier content as its source/previous revision; a change note
does not substitute for retaining that evidence. Generated examples or distractors must
be recorded as generation/enrichment, not transcription.

### Reviews

A review has `status` (`PENDING`, `REVIEWED`, `REJECTED`), `reviewer_ref`, `reviewed_at`
and `notes`. REVIEWED requires reviewer and timestamp. PENDING and REJECTED block delivery.
The data validator checks consistency of this assertion, not a reviewer's identity or
competence. The importer MUST authenticate reviewers and validate authorization; it MUST
NOT trust an uploaded claim to approve publication automatically.

## 5. Stimuli, blocks and assets

A stimulus has `editorial_title` (bank-only), `content_type`, nullable `content_subtype`,
and ordered `blocks`. Its editorial title MUST NOT automatically appear to candidates;
candidate-visible source headings are `heading` blocks. A bank title such as "reservation
confirmation" can reveal an answer about the document's purpose.

`content_type`: DOCUMENT, TEXT, AUDIO, IMAGE, GRAPH or MIXED. Non-null subtypes must exist
in the catalog. An unclassified subtype is null with its original label in source metadata.

In the v2.1 contract, an `AUDIO` stimulus may explicitly set
`student_presentation` to null: its candidate material is the audio block, and its
transcript remains `REVIEW_ONLY`. Other content types still require their structured
written presentation. Never create a candidate-visible transcript to satisfy a
written-document presentation requirement.

Every block has a stimulus-local `block_id`, `type`, and `audience`:
`CANDIDATE`, `REVIEW_ONLY`, `INTERLOCUTOR` or `EVALUATOR`.

| Block | Required body |
| --- | --- |
| `paragraph` | Ordered `runs`: text or explicit gap markers |
| `heading` | `level` from 1 to 6 and literal `text` |
| `list` | `ordered` plus entries with stable `item_id` and `runs` |
| `field_group` | Fields with `field_id`, original `label`, literal `value` |
| `table` | Columns (`column_id`, `label`), rows (`row_id`, cells by column ID, `runs`) |
| `image` | Asset revision, nullable caption, alternative text and its exposure policy |
| `audio` | Asset revision and null/full or explicit segment bounds |
| `dialogue` | Stable turn IDs, speaker labels, text, optional timestamps and audio asset |

A text run has `type: "text"` and `text`. A gap run has `type: "gap"`, `gap_id`, nullable
`source_label`. Runs avoid ambiguous placeholder parsing. Empty text runs are omitted.
Text runs MAY include unique `marks`: STRONG, EMPHASIS, UNDERLINE, STRIKETHROUGH,
SUPERSCRIPT or SUBSCRIPT. Omitted marks mean no emphasis; preserve meaningful source marks.
Gap IDs MUST be unique across the stimulus; list/table/field IDs are unique in their
parent. Every table row supplies each column exactly once. Array order is presentation
order. Raw HTML/Markdown is not an alternative block representation in this version.
Typography beyond these blocks and marks requires a versioned extension, not HTML hidden in text.

Dialogue timestamps are null in pairs or increasing intervals. Audio time is always
milliseconds from the beginning of the original asset, including when a block plays a
segment. Dialogue transcripts for CO MUST be REVIEW_ONLY. Private transcript assets must
be access-controlled; marking a block private while exposing its file URL is insufficient.

Image alternative text MUST state an exposure policy: DISPLAY, ASSISTIVE_ONLY or
REVIEW_ONLY. A description that reveals a visual answer MUST NOT be sent as hidden DOM
text or an ARIA label in the normal exam simulation. Accessible practice must be designed
and labeled deliberately; an altered task MUST NOT silently claim equivalent examination
conditions. The examples use REVIEW_ONLY descriptions to make that boundary explicit.

Asset manifests contain kind (IMAGE/AUDIO), declared MIME type, locator, checksum, byte
size, duration and dimensions. Null properties preserve missing measurements; they are
delivery blockers. IMAGE requires dimensions; AUDIO requires duration. `sha256` is the
lowercase hash of actual binary bytes. Do not fabricate checksums or measurements.

Locators are either PACKAGE with a safe relative POSIX `path`, or EXTERNAL_REFERENCE with
a stable HTTPS URI. Absolute paths, `..`, Windows backslashes, embedded credentials,
signed/expiring query strings and data URLs are forbidden. External references are staging
only; materialize verified media before delivery. Package paths are interchange paths,
never trusted storage keys. The importer validates size, real MIME, dimensions/duration,
malware/active content and checksum, then assigns private server-generated object keys.
SVGs require sanitization or safe rasterization. Local SVG checks here are a conservative
lint, not a substitute for the production media pipeline.

## 6. Groups, context and presentation

A group carries shared `instruction`, `mode`, `classification`, `profile_code`, ordered
`stimuli` entries, ordered question revision references, `assembly_policy`, and
`presentation`. A stimulus entry includes `stimulus` and nullable candidate-visible
`display_label` preserving labels such as "Document 2". Do not derive those labels from
IDs. Group questions and stimulus entries MUST NOT repeat the same revision.

`classification` contains `exam_code: TEF`, nullable `exam_variant_code: TEF_CANADA`,
`module_code` (CE/CO/EE/EO), nullable internal `task_code`, `mapping_status` (PENDING or
REVIEWED), and nullable `section_code` (A/B). CE/CO use null section codes here; source
section headings live in locators. EE/EO require the actual task section. Unknown variant
or mapping is ingestible but cannot pass TEF Canada readiness.

The catalog restricts task/module/section/profile/format combinations. Skill codes identify
educational skills, task codes classify activity families, format codes define material
and response arrangements, and response types define learner input. They are distinct.

All question targets, evidence and option stimulus references MUST resolve inside every
group that uses that question revision. Reuse of the same question revision is permitted
only with identical module, task, profile and mode, with all its required material present.
Different task wording or context that changes meaning requires a derived question revision
or a new question identity. Reusing the stimulus alone does not imply question reuse.

`assembly_policy` is KEEP_TOGETHER, MAY_SPLIT or UNKNOWN. UNKNOWN blocks readiness.
MAY_SPLIT authorizes smaller delivered groups; it does not remove stimulus or playback
dependencies. The assembler MUST preserve all referenced materials and event timing for
each selected question. A shared-audio question subset may need a newly authored playback
event and group revision. Never duplicate playback merely because several questions use
one recording. Counts are derived; there is no stored `question_count` or global bank order.

For CO, `presentation.playback_events` is an ordered array. Each event has `event_id`,
`audio_target` (BLOCK selector to an audio block), ordered `question_refs`, nullable
`preview_ms`, nullable `response_ms`, `timing_basis` (SOURCE, EDITORIAL_PRACTICE, UNKNOWN),
and `timing_source_refs`. One event can serve several questions. All group questions must
be covered; a question may depend on several different events. The same asset/segment
must not be replayed under an examination profile. Preview shows instructions/questions,
then automatic playback occurs, then the response phase. Candidate transcripts/evidence
are unavailable during these phases. SOURCE timings require locators. Unknown or editorial
timings cannot pass examination-format readiness. Exact screen transitions are a delivery
implementation responsibility; group identity is not screen identity.

Full exams require a separate, versioned assembly blueprint containing ordered groups,
module/section limits and transition behavior. This bank standard does not establish the
official distribution of every item family. Reading/listening modules count questions,
not groups. The profile duration is module-wide, never a fresh timer for each group.
Writing section durations and speaking role-play durations come from the profile.
All enforced deadlines are server-side. The platform's default 25-minute speaking coaching
session is separate from the 5/10-minute examination section durations.

## 7. Questions and response definitions

A question contains shared entity fields plus `instruction`, ordered `prompt` blocks,
`response_type`, nullable controlled `format_code`, `targets`, typed `response_config`,
ordered `options`, `answer_key`, `evaluation`, `answer_review`, `feedback`, and `metadata`.
Prompt blocks follow the same safe block grammar. The candidate prompt combines group
instruction, question instruction and question blocks without duplicated text. A numbered
gap can use an empty prompt and its explicit GAP target. No empty synthetic prompt such as
"Question" should be invented to satisfy an old database requirement.

Options have local `option_id`, nullable original `source_label`, ordered `blocks`, and
nullable `stimulus_target`. Arrays define display order; there is no competing order number.
Text, image choices and document references use one option structure. Candidate option
content cannot expose feedback. Options and the correct key are separate; do not duplicate
correctness as option `is_correct` flags. Source letters and IDs remain stable when a
practice player randomizes presentation; exam presentation preserves source order.

| Response | Configuration | Answer/evaluation |
| --- | --- | --- |
| SINGLE_CHOICE | Empty object; exactly one selection implied | `correct_option_ids` containing exactly one existing ID |
| MULTIPLE_CHOICE | min/max selections; scoring policy | Unique correct option IDs within selection bounds |
| MATCHING | Left/right item IDs with content blocks; reuse policy; scoring policy | One pair per left item; valid right IDs; reuse only when allowed |
| ORDERING | At least two uniquely identified items; EXACT scoring | One or more complete accepted sequences, each item exactly once |
| GAP_FILL | Named gaps with CHOICE options or TEXT input; scoring policy | Exactly one solution per gap; one option for CHOICE or accepted strings plus normalization for TEXT |
| SHORT_TEXT | Nullable max characters | Accepted strings plus explicit normalization |
| LONG_TEXT | Min/max words, minimum arguments, genre, audience, purpose, requirements | No objective answer key; evaluation of WHOLE_TASK |
| SPOKEN_RESPONSE | Preparation/min/max recording seconds, requirements | No objective answer key; evaluation of WHOLE_TASK |
| INTERACTION | AUDIO channel, both roles, objective, requirements, OPEN_ENDED turns | No objective answer key; evaluation of WHOLE_INTERACTION |

Only SINGLE_CHOICE belongs to the CE/CO examination profiles; LONG_TEXT belongs to EE;
INTERACTION belongs to EO. Other types are practice extensions. A source with missing
objective answers may have `answer_key: null` in staging. An unresolved production rubric
may have `evaluation: null` in staging. Neither condition is delivery-ready.

For CE cloze tasks, each separately numbered source blank is one SINGLE_CHOICE question
with exactly one GAP target. Several blanks in a shared passage stay several questions.
Practice GAP_FILL can intentionally combine several gaps; the result must be labeled a
practice adaptation, with derivation recorded.

Short-text normalization explicitly chooses NFC, trimming, whitespace collapsing, case,
accent and punctuation sensitivity. Only enabled transformations may be applied, to both
the learner response and accepted strings. Accent-insensitive comparison removes Unicode
combining marks after NFD; case-insensitive comparison uses Unicode casefold; punctuation
insensitivity removes Unicode category P characters, not symbols/numbers. Apply
this transformation order: NFC, casefold if enabled, accent removal if enabled,
punctuation removal if enabled, whitespace collapsing if enabled, trimming if enabled,
then final NFC. The reference implementation is `normalize_answer` in the validator.
Accepted answers that normalize to empty are invalid; duplicate normalized alternatives
produce an editorial warning. Alternatives
require editorial review. Do not silently treat semantic paraphrases or misspellings as
accepted answers. SHORT_TEXT v2 is objective, finite-key practice; interpretation-based
short writing should be represented as a rubric-assessed LONG_TEXT task.

EXACT extension scoring is 1 for the whole accepted response, otherwise 0. For
PARTIAL_BY_CORRECT_UNIT: MULTIPLE_CHOICE uses `max(0, (correct selections - incorrect
selections) / correct-key count)`; MATCHING uses correct left/right pairs divided by the
required left-item count; GAP_FILL uses correct gaps divided by the required gap count.
Missing units receive 0. Submissions violating configuration are invalid, not partially
scored. These formulas are platform practice policy and never override CE/CO raw scoring.

EE profile minimum word/argument requirements are task requirements, not input truncation
or automatic zero-score rules. This schema invents no official maximum word count.
Practice word counting uses NFC text, strips surrounding whitespace, and counts nonempty
Unicode-whitespace-separated tokens; it is a disclosed platform convention, not a claim
about the confidential assessment process. Preserve the submitted text unchanged.

EO is an open exchange, not a list of ten keyed questions. Evaluation assesses the whole
interaction. Task constraints, interlocutor role and private guidance MUST be available
to the relevant evaluator, while remaining separate from candidate-visible content.

## 8. Evaluation, feedback and evidence

An evaluation references an immutable rubric and defines its assessment unit, nullable
sample response, private interlocutor guidance and evaluation note. An illustrative sample
is never the only valid production. Rubrics in this contract have authority
PLATFORM_PRACTICE, stable criteria and band IDs, descriptions, descriptive aggregation,
and `official_score_conversion: null`. The supplied rubrics are modest explanatory
examples, not official CCI grids or calibrated CEFR/NCLC instruments.

Feedback contains a nullable explanation, evidence entries, and option feedback keyed by
existing option IDs. Each option can have at most one feedback entry. An objective item
requires a reviewed explanation for delivery. CE/CO format items require supporting
evidence. Distractor explanations are strongly recommended but not mandatory.

Every selector includes the stimulus revision and block ID. Additional fields depend on kind:

| Kind | Extra target fields |
| --- | --- |
| BLOCK | None |
| FIELD | field_id |
| GAP | gap_id |
| TABLE_CELL | row_id, column_id |
| AUDIO_INTERVAL | start_ms, end_ms, asset-absolute and within the referenced block segment |
| IMAGE_REGION | x, y, width, height, normalized 0–1 coordinates from image top-left |

Evidence adds nullable `quote` and `note`. A non-null quote MUST occur literally at the
selected textual target. FIELD quotes match the field value, not a synthesized label/value
sentence. TABLE_CELL quotes match that cell's text. Audio and image selectors use a note,
not an unverifiable quote. A transcript BLOCK can be quoted separately. Quotes in paragraph
runs concatenate adjacent text; a gap contributes no invented answer text. Evidence for
inference identifies relevant material and explains the inference; it is not fabricated
source wording. Bounds and literal correspondence are mechanical checks; whether evidence
actually supports the answer remains an editorial responsibility.

## 9. Educational metadata

`metadata.level` preserves nullable `source_value` and normalized A1–C2 value, basis
(SOURCE, EDITORIAL_ESTIMATE, AI_ESTIMATE, UNKNOWN), status and note. Source `A2.1` may
normalize to `A2` with the original retained and the mapping recorded. A normalized label
with unknown or pending basis blocks readiness. Null level is acceptable even for ready
content; it is preferable to an invented level. Every displayed estimate must say estimated.

`difficulty` is nullable 1–5; `difficulty_basis` records its origin. It is an editorial/source
label, never a psychometric rating or official score. Keep source difficulty wording in
source metadata. `skill_tags` contains catalog code and PRIMARY/SECONDARY role. Delivery
requires exactly one primary educational skill, no duplicate codes. The catalog is a
starter educational taxonomy, not the existing platform taxonomy; the new importer must
use an explicit reviewed mapping rather than assume string equivalence. Array order is
not a substitute for skill role. `tags` are unique editorial search labels.

## 10. Cleaning and enrichment rules

* Decode correctly, use NFC and preserve French accents, punctuation, meaningful line
  breaks, lists, tables, source headings, graph labels and source order.
* Do not repair OCR ambiguity, ambiguous answers or mismatched source answer keys by
  guessing. Retain the source and flag the unresolved issue for an editor.
* Unknown scalar = null; no entries = []; known empty string is not an unknown value.
  Required properties remain present. Unknown codes remain null, with original text kept.
* Do not inject B1, difficulty 3, a first-option answer, assumed audio times, invented
  provenance or an unsupported TEF variant as fallback values.
* Dedupe exact bytes with asset hashes; dedupe content using declared normalized content
  comparisons plus editorial review. Similar prompts can be legitimate distinct items.
  Cosmetic normalization must not merge different options, answer keys or document revisions.
* Enrichment is attributed separately from source facts. Document-level metadata does not
  automatically establish question-level difficulty or level for newly authored questions.
* Preserve source answers while recording contradictions and reviewed corrections in new
  revisions. Never silently replace the original source with an AI-generated correction.

## 11. Validation and handoff gates

There are two validator modes, both read-only:

**Ingest:** reject malformed shape, duplicate keys/IDs, invalid controlled values, broken
references, contradictions, malformed answer keys, invalid selectors and asset tampering.
Missing answers/media/reviews/mappings are readiness warnings so incomplete source data
can be staged. Schema validates shape; `validate_bank.py` adds cross-record checks.

**Ready:** all ingest errors and all reported readiness blockers fail. Required entity,
answer and change reviews must be complete; assigned estimates need their stated basis;
TEF mode needs reviewed classification and matching profiles; media must resolve locally
with metadata; source usage and provenance must be resolved. Example exports are blocked.
The gate covers every entity in the export, including unused artifacts. A ready handoff
should export only its resolved dependency closure. An empty export still contains no
delivery activity even if it passes vacuous field checks.

The validator does not claim to detect every bad question. Human review must assess
answer uniqueness, distractor plausibility, source fidelity, evidence quality, difficulty,
accessibility decisions and substantive rubric adequacy. It checks WAV duration and
conservative SVG safety locally; other media require production decoding and sanitization.
Passing validation is neither an official TEF endorsement nor a publication authorization.

The future importer MUST validate server-side, authenticate administrative permissions,
stage candidates and report per-entity issues. Expensive media/enrichment work goes to
background jobs. No payload can set trusted publication state, reviewer authorization,
storage keys, calibrated scores or examination deadlines. PostgreSQL stores business
metadata, private object storage stores binaries, and Redis remains ephemeral.

The authoring export is privileged. A separate server serializer MUST send candidates only
the relevant public instructions, prompt, options and permitted stimulus blocks. Never
send answer keys, private blocks, evidence, explanations, sample responses, bank titles,
private asset URLs or evaluator guidance before the relevant feedback release. Hide-in-CSS
does not protect those fields.

## 12. Version policy and acceptance cases

Major version changes may break field meanings; minor versions add explicitly negotiated
capabilities; patch versions clarify or fix compatible rules. Unknown schema/catalog
versions MUST fail closed. Source labels cannot be converted by an unversioned alias list.
Adding task/skill/subtype codes or changing profile requirements requires a catalog version.
The schema and catalog constants in this release deliberately accept one exact version.

Before integrating a replacement importer, it must pass the supplied positive/negative
contract tests and independently demonstrate:

1. One short document with one question.
2. One document with several independently keyed questions.
3. One shared passage with independently targeted numbered blanks.
4. Several documents compared within one group.
5. Graph-based materials and visual option references.
6. One recording shared by multiple questions, played once.
7. Audio with four image options, without exposed transcripts or answer-revealing alt text.
8. EE A and B tasks with their profile requirements and rubric references.
9. EO A and B scenarios evaluated as whole interactions.
10. Practice extensions that cannot pass as examination-format CE/CO items.
11. Missing data staged honestly and blocked from delivery when required.
12. Revision conflicts, missing assets, unsafe paths and out-of-group evidence rejected.

The bundled examples exercise these structures. They deliberately require review and two
real recordings before becoming usable content. Full-exam assembly and importer retirement
are separate implementation work; this standard does not claim those changes are done.

## Portable source taxonomy binding

Bank structure: `tef.bank.v2.1.0`. Companion catalog: `tef.canada.catalog.v2.1.0`.

This catalog replaces the earlier temporary uppercase educational skill dictionary with
the exact assessable leaves of the project's **TEF Canonical Taxonomy V1**. It is a new
catalog major version because existing skill codes were replaced. The bank's structural
fields remain unchanged. The companion JSON Schema binds that structure to this catalog
using a distinct schema `$id`; the earlier bank/catalog export remains preserved separately.
This binding takes precedence over the base specification's original catalog-version
constant and starter skill dictionary. Examination profiles, response types and format
codes from the base standard are unchanged.

Authoritative local source:
`apps/api/app/modules/admin/seed/taxonomy_v1.yaml`.

Taxonomy version ID: `00000000-0000-4000-a000-000000000001`.
Taxonomy code: `v1`. Name: `TEF Canonical Taxonomy V1`.

`taxonomy.snapshot.json` preserves the version, all 57 hierarchy nodes (43 assessable),
canonical task/skill associations and the original YAML checksum. `taxonomy_v1.yaml` is
the exact source snapshot. Labels, descriptions, dimensions and parent codes in the catalog
come from that source. Neither the older reading-specific prefixed taxonomy nor the
provisional broad tags from the first conversion are used as current assignments.

The portable `metadata.skill_tags` array remains the authoritative list of question tags:
`code` and `role`. Each question has one source-derived primary leaf. Supplementary
`metadata.additional_metadata` contains:

* `taxonomy_binding`: taxonomy identity/version and source checksum.
* `skill_weights`: weights keyed by the codes actually attached in `skill_tags`.
* `skill_annotation`: assignment basis, rationale, compatible canonical task codes and
  pending semantic-review status.

The catalog supplies skill dimension, domain and hierarchy; no database skill UUIDs were
invented. Weight 1.0 routes evidence to the sole attached skill. It is not an empirically
calibrated measurement. The API's per-dimension primary/weight constraints are satisfied;
the portable format's one-primary-per-question rule is also retained. No speculative
secondary skill has been added merely because reading a passage involves general language
knowledge.

The format family's `CE_ADMIN_PRO` maps to the two canonical activity codes
`administrative_document` and `professional_document` for skill compatibility. Other
families map explicitly to their corresponding canonical activity. These associations
do not rewrite the examination's input interaction: document/graph choice items remain
SINGLE_CHOICE regardless of older task-default response labels in the taxonomy source.

## Student document presentation

Bank version: `tef.bank.v2.1.0`. Catalog: `tef.canada.catalog.v2.1.0`.
Presentation version: `tef.stimulus.presentation.v1.0.0`.

This extension adds a derived, learner-facing `student_presentation` to every stimulus.
It does not replace the structured source `blocks`. The accompanying schema and catalog
are the exact version binding for this export, extending the base standard and project
taxonomy binding retained in this directory. Consumers must explicitly support this
version; the importer applies this contract when staging draft content.

### Fields

| Field | Contract |
| --- | --- |
| `version` | Exact presentation contract version |
| `format` | GFM; raw HTML is disabled |
| `document_type` | Versioned template code from `catalog.document_presentations` |
| `markdown` | Authoritative student-facing body, already excluding private blocks |
| `source_block_ids` | Audit linkage to source blocks; not instructions to reconstruct their entire original text |
| `gap_tokens` | Stable gap ID, exact Markdown token, and the original visible placeholder |
| `asset_refs` | Generated/attached asset revisions used by this presentation |
| `data_basis` | SOURCE_TEXT, SOURCE_VALUES or ILLUSTRATIVE_TREND |

The renderer selects the document template, parses safe Markdown, and displays the result
inside `source-document doc-{document_type}`. `document-templates.css` supplies the portable
reference styles; the gallery's surrounding review controls are separate. Template codes
are layout hints and are not headings that should be inserted into the document.

GFM includes headings, paragraphs, lists, emphasis, tables and local image references.
Source text is Markdown-escaped before deliberate formatting. Raw HTML, event attributes,
scripts and arbitrary embedded objects are not accepted. Typography emphasizes source
headings and field labels uniformly; it does not highlight the correct answer. Dates,
senders, subjects, bylines, brand names, contact details, identifiers, prices and publication
names are not invented for visual realism. Missing header information is omitted.

Blank markers retain the source placeholder text and a stable `gap_id`. Their emphasis is
identical across gaps; no accepted answer is inserted. A future interactive player may
replace a declared token with a response control while preserving server-side attempt rules.

The original 2.0 rule against replacing source blocks with raw Markdown remains in force.
This 2.1 view is a separately versioned derived presentation, with original blocks retained.

### Chart rules

All four alternatives in an activity use the same layout, palette, percentage scale where
applicable, and typography. No color, filename, caption, accessible label or source-derived
trend description identifies the correct option. Percentage labels and categories are
part of the graph's intended visible information.

Thirty-six charts use exactly the supplied percentage values. Twelve trend charts use
explicitly illustrative relative series, as requested by the user. Every illustrative
asset is visibly titled "Courbe illustrative" and states that no measured values are
shown. Those assets have no numeric y-axis or invented calendar years. Their original
qualitative descriptions and synthetic indices are retained only in the privileged
generation report, not in student Markdown or SVG metadata. Known January–June labels
are retained for the chocolate-sales example; unspecified years become relative year labels.

All 48 assets are local SVGs with actual SHA-256, byte size and pixel viewport dimensions.
No external resource, script, style block, active object or event handler occurs in an SVG.
Image alt text is neutral, e.g. "Graphique A", rather than a textual statement of the trend.
The manifest uses existing private-storage interfaces when eventually imported; package
paths are never trusted server object keys.

### Source boundaries and delivery

Only CANDIDATE blocks contribute to the presentation. REVIEW_ONLY tables, graph trend
descriptions, explanations, answer keys, item levels, skill tags, source metadata and
review notes are not copied into the student view. One compiler/editorial suffix embedded
inside source sentence B34 is excluded from its presentation, with the exact removed span
recorded privately in `presentation-report.json`. Its original canonical block is unchanged.

`student-stimuli.json` is the allowlisted document-content projection. The full authoring
bank MUST NOT be serialized to learners. Actual delivery must still enforce authorization,
private asset access and feedback-release policy. Local staging assets are not a deployed
public resource and this package does not mark any item as editorially approved.

## Application taxonomy and delivery

The portable source binding above remains V1 for imported source identity. The
application's active diagnostic release is `v2-diagnostic`. The importer can stage
archived source tags in drafts, with an explicit warning. Publication requires
reviewed targets from the active taxonomy. Apply the
[diagnostic contract](../DIAGNOSTIC_TAXONOMY_V2.md) for active leaves, evidence types,
and question-wide weights. Preserve original portable snapshots and record
retagging as a reviewed versioned authoring action.
