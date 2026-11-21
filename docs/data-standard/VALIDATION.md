# Verification record

Verified on 16 November 2026 with Python 3.14.

| Check | Result |
| --- | --- |
| Contract regression suite | 64 passed |
| Ruff lint | Passed |
| Ruff formatting | Passed |
| Mypy, standalone validator | Passed |
| Bandit, standalone validator | Passed |
| Reference TEF-format bank, CLI ingest | 0 errors; 138 readiness warnings |
| Practice-extension bank, CLI ingest | 0 errors; 38 readiness warnings |
| Empty envelope, CLI ingest | 0 errors; 0 warnings; contains no activity |
| Reference bank, CLI ready | Correctly rejected: 139 blockers including EXAMPLE purpose |

The readiness warnings are deliberate: example reviews and classification mappings are
pending, actual AI generator model identification is unavailable, two audio recordings
are not supplied, and a public reference source has unresolved usage metadata. They are
represented in the JSON. They do not prevent using the examples to understand the contract.

The suite covers all nine response types and includes a resolved test-only dependency
closure that passes readiness. Negative cases exercise broken references, invalid keys,
context reuse, evidence, gaps, playback dependencies, production requirements, revision
conflicts, normalization, unsafe SVGs/paths and media tampering.

This verification concerns the new portable standard and its local validator. It does
not verify or change the existing API importers, application database or exam player.
No data was imported, deleted or published while preparing this package.
