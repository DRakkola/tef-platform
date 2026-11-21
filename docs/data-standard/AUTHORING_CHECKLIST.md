# Prepare a collection for the replacement importer

Use this checklist together with the normative standard and reference JSON. Do not begin
by reshaping content to match an old importer.

## Pass 1 — inventory and preserve

- Start an envelope from `examples/empty.bank.json`; replace export ID and timestamp.
- Inventory books/files/collections in `sources`. Preserve original source item numbers,
  printed page numbers, section labels and metadata wording in locators/source metadata.
- Assign stable namespaced entity IDs and revision 1. Reuse IDs on later revisions.
- Identify which materials are shared. Put each document/recording/image once in `stimuli`
  and/or `assets`, then group its ordered questions. Do not merge near-duplicates by guess.
- Set unknown authorship to UNKNOWN. A supplied question is not necessarily human-authored.
- Retain source answer keys and identify missing or contradictory answers for review.

## Pass 2 — clean without inventing

- Repair encoding and normalize NFC. Preserve accents and meaningful document structure.
- Convert paragraphs, lists, tables, fields and diagrams to their actual block types.
- Separate editorial titles from candidate-visible source headings.
- Preserve option order and original letters. Give options stable local IDs.
- Convert numbered blanks into explicit gap runs and question GAP targets. Preserve one
  source exam question per separately scored blank.
- Add provenance changes for normalization, OCR corrections or editorial rewrites.
- Store unknown scalar values as null and empty collections as []. Never add guessed levels,
  difficulty, correct answers, task classifications or audio durations.

## Pass 3 — classify

- Choose mode TEF_CANADA_FORMAT or PRACTICE_EXTENSION for each group.
- Map module/task/format/response using `catalog.json`; preserve original labels.
- Leave uncertain mappings PENDING. Never call internal task codes official CCI codes.
- Assign the actual EE/EO section when known; preserve CE/CO source section labels separately.
- Choose one primary educational skill. Additional relevant skills are secondary.
- Preserve source level separately from normalized level. Label inferred levels as estimates.
- Leave difficulty null when it was neither supplied nor reviewed as an editorial estimate.

## Pass 4 — enrich and review answers

- Confirm exactly one correct answer among four choices for CE/CO exam-format items.
- Write an explanation grounded in the material. Add distractor feedback where useful.
- Anchor evidence with stimulus revision, block and field/cell/gap/time/region selectors.
- Use literal quotations only; put paraphrases and reasoning in notes/explanations.
- For newly authored questions on an existing document, record new authorship and derivation.
  Do not imply that they were present in the source.
- For EE, preserve audience, genre, purpose, word and argument requirements; attach a reviewed
  platform rubric. For EO, preserve both roles and assess the whole interactive task.
- Log AI enrichment and its known generator details; leave unknown details null.
- Obtain independent editorial content, answer and mapping reviews before delivery.

## Pass 5 — package media and presentation

- Include real binaries with relative POSIX paths, hashes, sizes and actual measurements.
- Keep audio transcripts REVIEW_ONLY in CO. Keep answer-revealing visual descriptions private.
- Associate playback events with the exact questions and audio block. One shared recording
  is one playback event, not one event per question.
- Preserve source-supported preview/response timings and their locator. Do not copy a timing
  from a different task family. Missing timing remains null and blocks exam-format readiness.
- Decide KEEP_TOGETHER or MAY_SPLIT. Splitting never removes material or playback dependencies.
- Resolve source usage and review assertions. Do not include unrelated unresolved entities
  in an otherwise ready handoff export.

## Pass 6 — validate and hand off

```powershell
uv run --no-project --python 3.14 --with-requirements docs/data-standard/requirements.txt python docs/data-standard/validate_bank.py PATH/TO/BANK.json --json
uv run --no-project --python 3.14 --with-requirements docs/data-standard/requirements.txt python docs/data-standard/validate_bank.py PATH/TO/BANK.json --ready --json
```

The first command accepts structurally sound incomplete data with readiness warnings.
The second requires the data gate to pass. Review every warning rather than treating an
ingest PASS as permission to publish. Use `--previous` when checking a revised collection.

Handoff includes JSON, referenced local media, validation report, and editorial decisions
that explain unresolved source ambiguities. Keep a separate staging export for unresolved
records. An importer must still authenticate approvals and validate actual uploads.

## Do not do these

- Do not replace unknown metadata with plausible defaults.
- Do not treat nine platform response types as nine official TEF Canada examination forms.
- Do not use a model response as the unique correct answer to writing or speaking.
- Do not turn every conversational turn into a separately scored speaking question.
- Do not flatten graphs/tables/documents into prose if that changes the task.
- Do not reuse an old revision ID for edited content or change historical attempts.
- Do not put answer keys, transcripts or evaluator notes in candidate-facing exports.
- Do not label practice percentages or rubric feedback as official TEF or NCLC results.
