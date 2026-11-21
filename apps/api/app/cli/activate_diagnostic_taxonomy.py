"""Migrate the reviewed legacy exercise manifest and activate V2 atomically."""

import argparse
import asyncio
import json
import uuid
from pathlib import Path

from app.modules.admin.diagnostic_exercise_rollout import migrate_exercises_and_activate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actor-id", type=uuid.UUID, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    import app.main  # noqa:F401
    from app.core.database import async_session_factory, engine

    async def run():
        try:
            async with async_session_factory() as db:
                return await migrate_exercises_and_activate(
                    db,
                    args.actor_id,
                    apply=args.apply,
                    progress=lambda item: print(json.dumps(item), flush=True),
                )
        finally:
            await engine.dispose()

    result = asyncio.run(run())
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        json.dumps(
            {
                key: result[key]
                for key in (
                    "mode",
                    "exercises_migrated",
                    "already_migrated",
                    "targets",
                    "active_release",
                    "protected_records_unchanged",
                    "committed",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
