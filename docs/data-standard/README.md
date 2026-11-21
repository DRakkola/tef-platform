# TEF Canada data standard — 2.0.0

The prepared bank now uses the [version 2.1 contract](v2.1/README.md), which adds the
canonical project taxonomy binding and rich student presentations. This directory retains
the original 2.0 contract and its examples. See the [database/API foundation](../architecture/QUESTION_BANK_FOUNDATION.md)
for implementation status and the mapping between portable files and application records.

Status: normative data-preparation contract for the replacement question-bank importer.
Verified against public TEF Canada materials on **16 November 2026**.
This package defines data; it neither imports records nor changes the running application.
Existing importers and database tables are not implementations of this contract.

## Start here

1. Read [the standard](TEF_CANADA_DATA_STANDARD.md).
2. Prepare data using [the authoring checklist](AUTHORING_CHECKLIST.md).
3. Use [the JSON Schema](bank.schema.json) and [the versioned catalog](catalog.json).
4. Compare with [the TEF Canada reference bank](examples/tef-canada-reference.bank.json).
5. Validate structure **and** cross-record meaning with [the validator](validate_bank.py).

From the repository root, with Python available through uv:

```powershell
uv run --no-project --python 3.14 --with-requirements docs/data-standard/requirements.txt python docs/data-standard/validate_bank.py docs/data-standard/examples/tef-canada-reference.bank.json
```

The example passes ingestion validation with readiness warnings. Its question content is
newly authored with AI assistance, not reproduced official examination material. The actual
generator model is unknown, all editorial reviews are pending, and its two recordings are
not supplied. Those facts are represented in the records, not hidden in a comment.

```powershell
# Replace BANK.json with your actual prepared export.
uv run --no-project --python 3.14 --with-requirements docs/data-standard/requirements.txt python docs/data-standard/validate_bank.py BANK.json --ready --json

# Compare immutable revisions against an earlier valid export.
uv run --no-project --python 3.14 --with-requirements docs/data-standard/requirements.txt python docs/data-standard/validate_bank.py BANK.json --previous PREVIOUS.json

# Contract regression checks; no database or application configuration required.
uv run --no-project --python 3.14 --with-requirements docs/data-standard/requirements.txt --with pytest python -m pytest docs/data-standard/tests -q
```

Exit code 0 means the chosen validation mode passed; 1 means it failed. `--json` returns
issues with a code, JSON pointer, severity and category. `--package-root` defaults to the
bank file's directory. No validator command downloads media or writes to the database.

| File | Purpose |
| --- | --- |
| `TEF_CANADA_DATA_STANDARD.md` | Normative meanings, invariants, official references and delivery boundaries |
| `AUTHORING_CHECKLIST.md` | Practical cleaning, enrichment and handoff workflow |
| `bank.schema.json` | JSON Schema Draft 2020-12; fields and response-specific shapes |
| `catalog.json` | Internal task/format/skill codes and sourced examination profiles |
| `validate_bank.py` | Structural, referential, answer, evidence, profile and package checks |
| `requirements.txt` | Standalone validator dependencies; no application dependency changes |
| `VALIDATION.md` | Recorded checks and the intentional readiness limitations of examples |
| `examples/empty.bank.json` | Empty envelope to begin a new collection |
| `examples/tef-canada-reference.bank.json` | 14 independently identified tasks/items across 11 groups |
| `examples/practice-extensions.bank.json` | Six additional response interactions, explicitly outside the exam profiles |
| `examples/assets/` | Eight supplied SVG illustrations/graphs with checksums |
| `tests/` | Positive and negative executable examples of the contract |

The examples are partial banks, not full mock examinations. Passing `--ready` is a data
gate, not certification of official item equivalence, educational quality, legal rights,
asset decoding by the production stack, or a full-exam assembly blueprint. Review records
are assertions that the importing system must authenticate against its editorial workflow.
