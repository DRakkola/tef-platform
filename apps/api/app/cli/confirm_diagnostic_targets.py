"""Confirm source-matched proposed targets on explicit user request; never publish."""

import argparse
import asyncio
import json
import uuid
from pathlib import Path

from app.modules.admin.diagnostic_confirmation import confirm_proposed_targets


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
                return await confirm_proposed_targets(
                    db,
                    args.actor_id,
                    apply=args.apply,
                    progress=lambda value: print(json.dumps(value), flush=True),
                )
        finally:
            await engine.dispose()

    report = asyncio.run(run())
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "mode",
                    "questions_to_confirm",
                    "targets_to_confirm",
                    "already_confirmed",
                    "committed",
                    "verified",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
