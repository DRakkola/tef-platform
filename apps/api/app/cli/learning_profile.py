"""Dry run by default. Backfill with --apply, then reconcile read-only with --verify."""

import argparse
import asyncio
import datetime as dt
import uuid
from collections import Counter

from sqlalchemy import func, select, text

from app.core.database import async_session_factory
from app.modules.billing.learning_access import utc
from app.modules.learning.journey_models import LearningCompletion
from app.modules.learning.profile_models import Observation, ProfileSnapshot
from app.modules.learning.profile_sources import sources
from app.modules.learning.simulations import latest_bands
from app.modules.learning.unified import profile, project, snapshot_skills
from app.modules.users.models import User, UserRole
from app.workers.model_registry import register_domain_models


def evidence(row):
    return (
        row.user_id,
        row.source_id,
        row.modality,
        row.kind,
        row.code,
        row.section,
        utc(row.observed_at),
        row.data,
    )


async def verify_student(db, uid):
    """Reconcile within one consistent database snapshot without running the projector."""
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
    counts = Counter()
    saved = list(
        await db.scalars(
            select(Observation)
            .where(Observation.user_id == uid)
            .order_by(Observation.observed_at, Observation.id)
        )
    )
    remaining = {row.id: row for row in saved}
    seen = set()
    async for row in sources(db, uid):
        if row.id in seen:
            counts["duplicate"] += 1
            continue
        seen.add(row.id)
        stored = remaining.pop(row.id, None)
        if stored is None:
            counts["missing"] += 1
        elif evidence(stored) != evidence(row):
            counts["mismatched"] += 1
        else:
            counts["matched"] += 1
    counts["unexpected"] = len(remaining)
    snapshot = await db.get(ProfileSnapshot, uid)
    if not snapshot or snapshot.user_id != uid:
        counts["missing_snapshot"] += 1
    elif snapshot.skills != snapshot_skills(saved, dt.datetime.now(dt.UTC)):
        counts["stale_snapshot"] += 1
    counts["pending"] = await db.scalar(
        select(func.count())
        .select_from(LearningCompletion)
        .where(LearningCompletion.user_id == uid, LearningCompletion.projected_at.is_(None))
    )
    counts["students"] = 1
    return counts


def verification_failed(counts):
    return not counts["students"] or any(
        n for key, n in counts.items() if key not in {"students", "matched"}
    )


async def run(apply=False, student=None, *, verify=False):
    if apply and verify:
        raise ValueError("Verification is read-only")
    register_domain_models()
    totals = Counter()
    cursor = None
    while True:
        async with async_session_factory() as db:
            q = select(User.id).where(User.is_active.is_(True), User.role == UserRole.STUDENT)
            if student:
                q = q.where(User.id == student)
            if cursor:
                q = q.where(User.id > cursor)
            users = list(await db.scalars(q.order_by(User.id).limit(100)))
        if not users:
            break
        for uid in users:
            async with async_session_factory() as db:
                if verify:
                    totals.update(await verify_student(db, uid))
                    continue
                previous = await latest_bands(db, uid)
                identities = set()
                materials = set()
                async for row in sources(db, uid):
                    totals[row.kind] += 1
                    identity = (row.kind, row.modality, row.code, row.data.get("material"))
                    if identity in materials:
                        totals["repeat_material"] += 1
                    materials.add(identity)
                    if row.id in identities:
                        totals["duplicate"] += 1
                    identities.add(row.id)
                    if not row.data.get("independent"):
                        totals["non_comparable"] += 1
                await project(db, uid)
                current = await profile(db, uid)
                for m in current["modalities"]:
                    if (m["current"] or {}).get("band") != previous.get(m["modality"], {}).get(
                        "band"
                    ):
                        totals["changed_" + m["modality"]] += 1
                if apply:
                    await db.commit()
                else:
                    await db.rollback()
                totals["students"] += 1
        cursor = users[-1]
    print("Reconciliation" if verify else "Applied" if apply else "Rolled back", dict(totals))
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--student", type=uuid.UUID)
    options = parser.parse_args()
    result = asyncio.run(run(options.apply, options.student, verify=options.verify))
    if options.verify and verification_failed(result):
        raise SystemExit(1)
