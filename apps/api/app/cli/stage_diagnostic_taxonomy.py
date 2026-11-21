"""Dry-run or stage V2 as a draft while verifying the existing bank and results."""

import argparse
import asyncio
import json
from pathlib import Path

from app.modules.admin.diagnostic_staging import stage_diagnostic_catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Stage the draft; never activate it or change question tags",
    )
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument(
        "--verify-proposals",
        action="store_true",
        help="Read-only verification of each prepared question proposal",
    )
    args = parser.parse_args()
    # Register domain models before using the normal database session.
    import app.main  # noqa: F401
    from app.core.database import async_session_factory, engine

    async def operation():
        async with async_session_factory() as db:
            report = await stage_diagnostic_catalog(db, apply=args.apply)
            if args.verify_proposals and report["verified"]:
                from sqlalchemy import select

                from app.core.exceptions import AppException
                from app.modules.admin.diagnostic_review import review_proposal, source_fingerprints
                from app.modules.assessments.models import Question

                known = source_fingerprints()["questions"]
                rows = (
                    await db.execute(
                        select(Question.id, Question.external_id).where(
                            Question.external_id.in_(list(known))
                        )
                    )
                ).all()
                semaphore = asyncio.Semaphore(4)

                async def check(row):
                    async with semaphore, async_session_factory() as session:
                        try:
                            proposal = await review_proposal(session, row[0])
                            return {
                                "question_id": str(row[0]),
                                "external_id": row[1],
                                "applicable": proposal.applicable,
                                "flags": proposal.flags,
                                "reasons": proposal.reasons,
                                "tags": len(proposal.tags),
                                "all_pending": all(
                                    t.context.basis == "EDITORIAL_PROPOSAL" for t in proposal.tags
                                ),
                            }
                        except AppException as error:
                            return {
                                "question_id": str(row[0]),
                                "external_id": row[1],
                                "error": error.code,
                            }

                checks = await asyncio.gather(*(check(row) for row in rows))
                report["proposals"] = {
                    "checked": len(checks),
                    "applicable": sum(c.get("applicable", False) for c in checks),
                    "tags": sum(c.get("tags", 0) for c in checks),
                    "errors": [c for c in checks if "error" in c],
                    "protected_edits": [
                        c for c in checks if "error" not in c and not c["applicable"]
                    ],
                    "missing": sorted(set(known) - {row[1] for row in rows}),
                    "all_pending": all(c.get("all_pending", False) for c in checks),
                }
            return report

    async def run():
        try:
            return await operation()
        finally:
            await engine.dispose()

    report = asyncio.run(run())
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "mode",
                    "action",
                    "target_version",
                    "target_status",
                    "active_version",
                    "skills",
                    "assessable_skills",
                    "committed",
                    "verified",
                )
            }
        )
    )
    if not report["verified"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
