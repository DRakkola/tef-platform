"""Transactional persistence for verified, versioned objective responses."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.modules.learning.evidence_contracts import ObjectiveResponse, build_objective_evidence
from app.modules.learning.evidence_models import EvidenceContribution, EvidenceEvent


async def persist_objective_evidence(db: AsyncSession, response: ObjectiveResponse) -> str:
    """Write a whole event or verify an identical retry. The caller owns the transaction."""
    event = build_objective_evidence(response)
    parent = event.model_dump(exclude={"attempt_item_id", "target_cefr", "contributions"})
    # Preserve even mappings that produced no children (e.g. an omission).
    parent["policy_snapshot"] = response.model_dump(mode="json")
    children = [
        {**child.model_dump(), "stimulus_id": event.stimulus_id} for child in event.contributions
    ]

    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    statement = (
        insert(EvidenceEvent)
        .values(**parent, created_at=datetime.now(UTC))
        .on_conflict_do_nothing(index_elements=["event_key"])
        .returning(EvidenceEvent.id)
    )
    event_id = await db.scalar(statement)
    if event_id is not None:
        db.add_all(EvidenceContribution(event_id=event_id, **child) for child in children)
        await db.flush()
        return event.event_key

    stored = (
        (
            await db.execute(
                select(EvidenceEvent.__table__).where(EvidenceEvent.event_key == event.event_key)
            )
        )
        .mappings()
        .one()
    )
    rows = (
        (
            await db.execute(
                select(EvidenceContribution.__table__).where(
                    EvidenceContribution.event_id == stored["id"]
                )
            )
        )
        .mappings()
        .all()
    )
    expected = {(c["skill_code"], c["cefr_level"]): c for c in children}
    actual = {
        (row["skill_code"], row["cefr_level"]): {
            k: v for k, v in row.items() if k not in {"id", "event_id"}
        }
        for row in rows
    }
    if any(stored[key] != value for key, value in parent.items()) or actual != expected:
        raise AppException("Conflicting evidence retry", "EVIDENCE_DUPLICATE_CONFLICT", 409)
    return event.event_key
