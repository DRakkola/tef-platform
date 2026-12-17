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
from app.modules.learning.models import SkillEvidence, StudentSkill
from app.modules.learning.profile_models import Observation, ProfileSnapshot
from app.modules.learning.profile_sources import sources
from app.modules.learning.readiness_engine import ReadinessEngine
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


async def repair_accuracy(db, uid, *, apply):
    """Repair only missing success counts where the projection denominator reconciles."""
    if apply:
        await db.scalar(select(User.id).where(User.id == uid).with_for_update())
    counts = Counter(students=1)
    if await db.scalar(
        select(LearningCompletion.id)
        .where(LearningCompletion.user_id == uid, LearningCompletion.projected_at.is_(None))
        .limit(1)
    ):
        counts["pending"] += 1
        return counts
    evidence = (
        await db.scalars(
            select(SkillEvidence)
            .where(SkillEvidence.student_id == uid)
            .order_by(SkillEvidence.observed_at.desc())
            .limit(10001)
        )
    ).all()
    if len(evidence) > 10000:
        counts["oversized"] += 1
        return counts
    groups = {}
    for row in evidence:
        groups.setdefault(row.skill_id, []).append(row)
    query = select(StudentSkill).where(StudentSkill.user_id == uid)
    for skill in await db.scalars(query.with_for_update() if apply else query):
        estimate = ReadinessEngine.calculate_skill_estimate(groups.get(skill.skill_id, []))
        success = estimate["successful_observations"]
        if skill.attempts_count != estimate["observation_count"]:
            counts["incompatible"] += 1
        elif skill.successful_attempts == success:
            counts["unchanged"] += 1
        elif skill.successful_attempts != 0:
            counts["conflicting"] += 1
        else:
            counts["missing_counts"] += 1
            counts["successes"] += success
            if apply:
                skill.successful_attempts = success
    return counts


async def run(apply=False, student=None, *, verify=False, accuracy=False):
    if (apply or accuracy) and verify:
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
                if accuracy:
                    totals.update(await repair_accuracy(db, uid, apply=apply))
                    if apply:
                        await db.commit()
                    continue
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
    parser.add_argument(
        "--accuracy",
        action="store_true",
        help="Audit practice success counts only. Add --apply to restore missing counts.",
    )
    parser.add_argument("--student", type=uuid.UUID)
    options = parser.parse_args()
    result = asyncio.run(
        run(options.apply, options.student, verify=options.verify, accuracy=options.accuracy)
    )
    if options.verify and verification_failed(result):
        raise SystemExit(1)
