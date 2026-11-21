# Rich question-bank contract — 2.1.0

This directory preserves the exact schema and catalog used for the prepared rich-stimulus
bank. Its effective contract is:

1. [Base meanings](TEF_CANADA_DATA_STANDARD.md), originally written for structural version 2.0.
2. [Canonical project taxonomy binding](PROJECT_TAXONOMY_BINDING.md), replacing the starter skill catalog.
3. [Student presentation extension](STUDENT_PRESENTATION_EXTENSION.md), establishing bank and catalog version 2.1.0.
4. [JSON Schema](bank.schema.json) and [catalog](catalog.json), which contain the current version constants.

The extensions take precedence over superseded constants in the base documents. References
in those documents to charts, taxonomy snapshots and reports describe the prepared export
package; those data/assets are not copied here or imported into the database.

`validate_bank.py` is the inherited structural/semantic validator. It reads the sibling
schema and catalog and accepts `--package-root`, `--previous`, `--ready` and `--json`.
Presentation-specific API checks are also enforced by the backend's typed contracts; the
new [CLI importer](../../architecture/QUESTION_BANK_IMPORTER.md) applies both validation
layers, canonical taxonomy checks and asset checks. Its default mode is offline dry-run.

From the repository root, substitute your prepared file and asset package paths:

```powershell
uv run --no-project --python 3.14 --with-requirements docs/data-standard/v2.1/requirements.txt python docs/data-standard/v2.1/validate_bank.py BANK.json --package-root PACKAGE_DIRECTORY --json
```

This command validates files only. It does not import content or modify the database.
