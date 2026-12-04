"""Validate or transactionally import a versioned portable question bank.

Default is offline dry-run. Database reads and writes are explicit CLI modes.
"""

import argparse
import asyncio
import json
import logging
import sys
import uuid
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.modules.admin.bank_contract.validator import Issue
from app.modules.admin.bank_package import ImportReport, prepare_bank


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("bank", type=Path)
    result.add_argument("--package-root", type=Path)
    result.add_argument(
        "--allow-pending-audio",
        action="store_true",
        help="Stage listening authoring drafts whose AUDIO manifests are entirely unresolved; never create fake media or publish",
    )
    result.add_argument(
        "--allow-pending-images",
        action="store_true",
        help="Stage listening image choices with entirely unresolved manifests as authoring drafts",
    )
    mode = result.add_mutually_exclusive_group()
    mode.add_argument(
        "--check-database", action="store_true", help="Read-only conflict and taxonomy check"
    )
    mode.add_argument(
        "--commit", action="store_true", help="Import all records as drafts in one transaction"
    )
    result.add_argument(
        "--actor-id", type=uuid.UUID, help="Active administrator UUID; required for commit"
    )
    result.add_argument("--task-map", action="append", default=[], metavar="PORTABLE=CANONICAL")
    result.add_argument(
        "--report", type=Path, help="Write the private JSON report to this local file"
    )
    return result


async def run(args) -> ImportReport:
    task_map = {}
    for value in args.task_map:
        portable, separator, canonical = value.partition("=")
        if not separator or not portable or not canonical or portable in task_map:
            raise ValueError("Each --task-map must be a distinct PORTABLE=CANONICAL pair")
        task_map[portable] = canonical
    prepared = prepare_bank(
        args.bank,
        args.package_root,
        task_map,
        allow_pending_audio=args.allow_pending_audio,
        allow_pending_images=args.allow_pending_images,
    )
    report = prepared.report
    if not report.valid or not (args.check_database or args.commit):
        return report
    # Model registration and configured services are deliberately lazy: offline mode
    # must work without database credentials or a running database/object store.
    try:
        from app.core.database import async_session_factory, engine
        from app.main import app  # noqa: F401 -- register every ORM domain
        from app.modules.admin.bank_import_service import commit_import, database_dry_run
    except SQLAlchemyError, ValidationError, ValueError:
        report.mode = "commit" if args.commit else "database-dry-run"
        report.add(
            Issue(
                "CONFIGURATION_INVALID",
                "/",
                "Could not initialize configured services; check database and application settings",
            )
        )
        return report

    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.StreamHandler):
            handler.setStream(sys.stderr)
    logging.getLogger().setLevel(logging.INFO)
    for name in ("botocore", "boto3", "s3transfer", "urllib3", "httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)

    try:
        if args.commit:
            from app.core.storage import get_storage

            return await commit_import(
                async_session_factory, prepared, get_storage(), args.actor_id
            )
        return await database_dry_run(async_session_factory, prepared)
    finally:
        await engine.dispose()


def main() -> int:
    arg_parser = parser()
    args = arg_parser.parse_args()
    if args.commit and not args.actor_id:
        arg_parser.error("--commit requires --actor-id")
    if args.report and args.report.resolve() == args.bank.resolve():
        arg_parser.error("--report must not overwrite the source bank")
    try:
        report = asyncio.run(run(args))
    except ValueError as exc:
        arg_parser.error(str(exc))
    payload = json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(payload)
    if args.report:
        try:
            args.report.write_text(payload + "\n", encoding="utf-8")
        except OSError:
            print(
                "Could not save the report file; the JSON above records the import outcome.",
                file=sys.stderr,
            )
            return 2
    return 0 if report.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
