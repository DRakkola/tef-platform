"""Audit by default. Use --apply only after reviewing the discrepancy counts."""

import argparse
import asyncio
import uuid
from collections import Counter

from sqlalchemy import select

from app.core.database import async_session_factory
from app.modules.learning.profile_sources import sources
from app.modules.learning.simulations import latest_bands
from app.modules.learning.unified import profile, project
from app.modules.users.models import User, UserRole
from app.workers.model_registry import register_domain_models


async def run(apply=False, student=None):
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
    print("Applied" if apply else "Rolled back", dict(totals))
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--student", type=uuid.UUID)
    options = parser.parse_args()
    asyncio.run(run(options.apply, options.student))
