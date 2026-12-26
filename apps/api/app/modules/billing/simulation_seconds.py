"""Hold the existing oral allowance once per simulation, across reconnects.

All writers hold the learner row lock. Connection rows record elapsed seconds
but have zero quota units. The parent owns both included and pack allocations.
"""

import datetime as dt

from sqlalchemy import select

from app.core.exceptions import AppException
from app.modules.billing.learning_access_models import LearningUsage
from app.modules.billing.learning_pack import allocate_pack_units, pack_allocations

SECONDS = "ai_oral_practice"
MARKER = "oral_practice_session"
CAP = 900


async def hold_seconds(db, user, session_id, reference, decision):
    if decision["unlimited"]:
        hold = await db.scalar(
            select(LearningUsage).where(
                LearningUsage.user_id == user.id,
                LearningUsage.target_id == session_id,
                LearningUsage.feature == MARKER,
                LearningUsage.reference == reference,
            )
        )
    else:
        included = min(CAP, decision["remaining"])
        hold = LearningUsage(
            user_id=user.id,
            target_id=session_id,
            feature=SECONDS,
            reference=reference,
            period=decision["period"],
            units=included,
            status="reserved",
        )
        db.add(hold)
        await db.flush()
        if included < CAP:
            await allocate_pack_units(db, hold, CAP - included)
    hold.assessment_terms = {"reserved_seconds": CAP, "billable_seconds": 0}
    await db.flush()


async def find_hold(db, user_id, session_id):
    return await db.scalar(
        select(LearningUsage)
        .where(
            LearningUsage.user_id == user_id,
            LearningUsage.target_id == session_id,
            LearningUsage.feature.in_([SECONDS, MARKER]),
            LearningUsage.assessment_terms["reserved_seconds"].as_integer().is_not(None),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def reserve_connection(db, hold, reference, maximum):
    terms = hold.assessment_terms
    available = terms["reserved_seconds"] - terms["billable_seconds"]
    seconds = min(maximum, available)
    if (
        seconds <= 0
        or terms.get("closing")
        or "released_seconds" in terms
        or hold.status == "released"
    ):
        raise AppException("Temps de simulation épuisé.", "LEARNING_LIMIT_REACHED", 402)
    db.add(
        LearningUsage(
            user_id=hold.user_id,
            feature=SECONDS,
            target_id=hold.target_id,
            source_entity_id=hold.id,
            reference=reference,
            period=hold.period,
            units=0,
            status="reserved",
            created_at=dt.datetime.now(dt.UTC),
            assessment_terms={"cap": seconds},
        )
    )
    await db.flush()
    return seconds


async def settle_connection(db, record, elapsed):
    hold = await db.get(
        LearningUsage, record.source_entity_id, with_for_update=True, populate_existing=True
    )
    terms = hold.assessment_terms
    billed = min(
        max(0, elapsed),
        record.assessment_terms["cap"],
        terms["reserved_seconds"] - terms["billable_seconds"],
    )
    record.assessment_terms = {**record.assessment_terms, "billable_seconds": billed}
    record.status = "consumed"
    hold.assessment_terms = {**terms, "billable_seconds": terms["billable_seconds"] + billed}
    await db.flush()
    if terms.get("closing"):
        await close_seconds(db, hold)


async def close_seconds(db, hold):
    terms = hold.assessment_terms
    if "released_seconds" in terms:
        return
    # A connection that was live at close must report its actual usage first.
    if await db.scalar(
        select(LearningUsage.id)
        .where(
            LearningUsage.user_id == hold.user_id,
            LearningUsage.feature == SECONDS,
            LearningUsage.source_entity_id == hold.id,
            LearningUsage.status == "reserved",
        )
        .limit(1)
    ):
        hold.assessment_terms = {**terms, "closing": True}
        return
    actual = terms["billable_seconds"]
    hold.units = min(actual, hold.units)
    remainder = actual - hold.units
    for allocation in (await pack_allocations(db, [hold])).get(hold.id, []):
        allocation.units = min(remainder, allocation.units)
        remainder -= allocation.units
    hold.assessment_terms = {
        **terms,
        "closing": False,
        "released_seconds": terms["reserved_seconds"] - actual,
    }
    if hold.feature == SECONDS:
        hold.status = "consumed" if actual else "released"
    await db.flush()
