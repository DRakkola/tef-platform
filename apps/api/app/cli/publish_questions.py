"""Validate every question and publish passing items using the canonical lifecycle."""

import argparse
import asyncio
import json
import uuid
from collections import Counter
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import AppException
from app.modules.admin.question_publication import validate_and_publish
from app.modules.assessments.models import Question


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actor-id", required=True, type=uuid.UUID)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--concurrency", type=int, default=6, choices=range(1, 9))
    args = parser.parse_args()
    import app.main  # noqa:F401
    from app.core.database import async_session_factory, engine

    async def run():
        try:
            async with async_session_factory() as db:
                ids = list((await db.scalars(select(Question.id).order_by(Question.id))).all())
            semaphore = asyncio.Semaphore(args.concurrency)
            completed = []

            async def publish(qid):
                async with semaphore, async_session_factory() as db:
                    try:
                        result = await validate_and_publish(db, qid, args.actor_id)
                    except (AppException, SQLAlchemyError) as error:
                        await db.rollback()
                        result = {
                            "id": str(qid),
                            "outcome": "failed",
                            "error_type": type(error).__name__,
                            "code": getattr(error, "code", None),
                            "message": error.message
                            if isinstance(error, AppException)
                            else "Database transaction failed and was rolled back.",
                        }
                    completed.append(result)
                    # Durable progress supports inspection and safe reruns after interruption.
                    args.report.parent.mkdir(parents=True, exist_ok=True)
                    args.report.write_text(
                        json.dumps(
                            {
                                "complete": False,
                                "questions": len(ids),
                                "outcomes": dict(Counter(item["outcome"] for item in completed)),
                                "items": completed,
                            },
                            ensure_ascii=False,
                            indent=2,
                        ),
                        encoding="utf-8",
                    )
                    if len(completed) % 10 == 0:
                        print(
                            json.dumps(
                                {
                                    "checked": len(completed),
                                    "total": len(ids),
                                    "outcomes": dict(
                                        Counter(item["outcome"] for item in completed)
                                    ),
                                }
                            ),
                            flush=True,
                        )

            await asyncio.gather(*(publish(qid) for qid in ids))
            result = {
                "complete": True,
                "questions": len(ids),
                "outcomes": dict(Counter(item["outcome"] for item in completed)),
                "items": sorted(completed, key=lambda item: item["id"]),
            }
            args.report.write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(json.dumps({k: v for k, v in result.items() if k != "items"}))
        finally:
            await engine.dispose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
