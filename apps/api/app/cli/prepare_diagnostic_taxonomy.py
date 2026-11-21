"""Prepare a draft diagnostic catalog and a reviewable tagging plan without DB access."""

import argparse
import json
from pathlib import Path

import yaml

from app.modules.admin.bank_package import prepare_bank
from app.modules.admin.diagnostic_proposals import build_reading_proposal
from app.modules.admin.diagnostic_taxonomy import build_diagnostic_catalog, render_catalog_markdown


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bank", type=Path)
    parser.add_argument(
        "--overwrite", action="store_true", help="Replace the generated output files explicitly"
    )
    args = parser.parse_args()
    names = [
        "taxonomy-diagnostic-v2.yaml",
        "taxonomy-diagnostic-v2.json",
        "taxonomy-diagnostic-v2.md",
    ] + (["reading-tagging-proposal.json"] if args.bank else [])
    if not args.overwrite and any((args.output / name).exists() for name in names):
        parser.error("Output files already exist; choose another directory or use --overwrite")
    catalog = build_diagnostic_catalog()
    proposal = None
    if args.bank:
        prepared = prepare_bank(args.bank)
        if not prepared.report.valid:
            parser.error("The source bank failed offline validation; no output was written")
        proposal = build_reading_proposal(prepared.bank)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "taxonomy-diagnostic-v2.yaml").write_text(
        yaml.safe_dump(catalog, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    (args.output / "taxonomy-diagnostic-v2.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.output / "taxonomy-diagnostic-v2.md").write_text(
        render_catalog_markdown(catalog), encoding="utf-8"
    )
    if proposal:
        (args.output / "reading-tagging-proposal.json").write_text(
            json.dumps(proposal, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print(
        json.dumps(
            {
                "catalog_version": catalog["taxonomy_version"]["version"],
                "status": "draft",
                "micro_skills": sum(s.get("assessable", True) for s in catalog["skills"]),
                "database_writes": 0,
                "proposal": proposal["summary"] if proposal else None,
            }
        )
    )


if __name__ == "__main__":
    main()
