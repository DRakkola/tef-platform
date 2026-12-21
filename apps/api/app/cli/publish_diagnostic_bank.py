"""Publish the reading diagnostic item bank.

Selects the shared reading pool (see ``diagnostic_service.diagnostic_pool_where``),
validates each question through the bulk publish action, and flips eligible
drafts to ``published``. Idempotent: already-published items are skipped.

Usage (from apps/api):
    uv run python -m app.cli.publish_diagnostic_bank --dry-run
    uv run python -m app.cli.publish_diagnostic_bank
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy.ext.asyncio import AsyncSession

# Ensure all models are registered in the SQLAlchemy registry (mirrors validate_content).
import app.modules.admin.beta_models
import app.modules.admin.models
import app.modules.assessments.models
import app.modules.learning.models
import app.modules.practice_pool.models
import app.modules.teachers.models
import app.modules.users.models
import app.modules.writing.models  # noqa: F401
from app.core.database import async_session_factory
from app.modules.admin.bulk_question_schemas import BulkActionRequest, BulkActionType
from app.modules.admin.bulk_question_service import BulkQuestionService
from app.modules.assessments.diagnostic_service import DIAGNOSTIC_BANDS, reading_pool_statement
from app.modules.assessments.models import Question

CHUNK_SIZE = 200


async def collect_pool(db: AsyncSession, *, statuses: tuple[str, ...]) -> list[Question]:
    """Load pool questions for the given statuses ordered by band then difficulty."""
    stmt = reading_pool_statement(statuses=statuses).order_by(
        Question.target_cefr, Question.difficulty, Question.id
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def run(dry_run: bool, limit: int | None) -> int:
    """Run the publish pipeline. Returns process exit code."""
    async with async_session_factory() as db:
        pool = await collect_pool(db, statuses=("draft", "approved", "published"))
        already = [q for q in pool if q.status == "published"]
        to_publish = [q for q in pool if q.status != "published"]
        if limit is not None:
            to_publish = to_publish[:limit]

        print("=" * 70)
        print("   READING DIAGNOSTIC BANK — VALIDATION & PUBLICATION")
        print("=" * 70)
        print(f"Reading pool total      : {len(pool)}")
        print(f"  already published     : {len(already)}")
        print(f"  to publish            : {len(to_publish)}")
        for band in DIAGNOSTIC_BANDS:
            band_n = sum(1 for q in pool if q.target_cefr == band)
            print(f"    {band}: {band_n}")

        if dry_run:
            print("\n[dry-run] No changes written.")
            return 0

        if not to_publish:
            print("\nNothing to publish. Bank is up to date.")
            return 0

        published = 0
        failures: list[tuple[str, str]] = []
        for start in range(0, len(to_publish), CHUNK_SIZE):
            chunk = to_publish[start : start + CHUNK_SIZE]
            response = await BulkQuestionService.execute_bulk_action(
                db,
                BulkActionRequest(
                    question_ids=[q.id for q in chunk],
                    action=BulkActionType.PUBLISH,
                    notes="Publication du pool diagnostic lecture",
                ),
                actor_id=None,
            )
            published += response.success_count
            for err in response.errors:
                failures.append((str(err.question_id), err.message))
            print(
                f"chunk {start // CHUNK_SIZE + 1}: {response.success_count}/{len(chunk)} published"
            )

        print("-" * 70)
        print(f"Published: {published}  |  Failures: {len(failures)}")
        for qid, message in failures[:20]:
            print(f"  ! {qid}: {message}")
        if len(failures) > 20:
            print(f"  ... and {len(failures) - 20} more")
        return 1 if failures else 0


def main() -> None:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(
        description="Validate and publish the reading diagnostic question bank."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only report pool counts; publish nothing.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Publish at most N questions (for staged rollouts).",
    )
    args = parser.parse_args()
    sys.exit(asyncio.run(run(args.dry_run, args.limit)))


if __name__ == "__main__":
    main()
