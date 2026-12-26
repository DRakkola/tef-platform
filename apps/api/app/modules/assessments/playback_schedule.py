"""Resolve selected CO group revisions against immutable bank assets, never client media lengths."""

from uuid import UUID

from sqlalchemy import select, tuple_

from .bank_models import QuestionBankRevision, QuestionGroupVersion
from .timing import CO_MS, invalid, schedule


def ref(value):
    return value["id"], value["revision"]


async def playback_pool(db, pool):
    ids = {
        q.group_version
        for unit in pool
        for q in unit.members
        if q.category.startswith("CO") and q.group_version
    }
    return await group_events(db, ids)


async def fixed_schedule(db, sections, seconds):
    ids = dict.fromkeys(
        UUID(q["question_group_version_id"])
        for section in sections or []
        for q in section.get("questions", [])
        if q.get("question_group_version_id")
    )
    groups = await group_events(db, ids)
    return schedule(
        [event for key in ids for event in groups.get(key, [])],
        budget_ms=min(CO_MS, seconds * 1000),
        source=False,
    )


async def group_events(db, ids):
    if not ids:
        return {}
    groups = await db.scalars(
        select(QuestionGroupVersion).where(QuestionGroupVersion.id.in_(list(ids)))
    )
    groups = list(groups)
    if {group.id for group in groups} != set(ids):
        raise invalid()
    pending = []
    for group in groups:
        data = group.snapshot_payload
        events = (data.get("presentation") or {}).get("playback_events", [])
        blocks = {
            (
                s["snapshot"].get("external_id"),
                s["snapshot"].get("source_revision"),
                b.get("block_id"),
            ): b
            for s in data.get("stimuli", [])
            for b in s["snapshot"].get("content_blocks") or []
            if b.get("type") == "audio"
        }
        for event in events:
            if event.get("timing_basis") == "UNKNOWN":
                continue  # Unscheduled flexible practice has no enforced phases.
            target = event["audio_target"]
            block = blocks.get((*ref(target["stimulus"]), target["block_id"]))
            if not block:
                raise invalid()
            pending.append((group.id, event, block))
    if not pending:
        return {}
    revisions = await db.scalars(
        select(QuestionBankRevision).where(
            QuestionBankRevision.entity_kind == "assets",
            tuple_(QuestionBankRevision.external_id, QuestionBankRevision.source_revision).in_(
                {ref(b["asset"]) for _, _, b in pending}
            ),
        )
    )
    lengths = {
        (r.external_id, r.source_revision): r.canonical_payload.get("record", {}).get("duration_ms")
        for r in revisions
    }
    result = {}
    for group_id, event, block in pending:
        asset = ref(block["asset"])
        segment = block.get("segment")
        duration = lengths.get(asset)
        start = segment.get("start_ms") if segment is not None else 0
        end = segment.get("end_ms") if segment is not None else duration
        if (
            type(duration) is not int
            or type(start) is not int
            or type(end) is not int
            or not 0 <= start < end <= duration
        ):
            raise invalid()
        result.setdefault(group_id, []).append(
            {
                "event_id": f"{group_id}/{event['event_id']}",
                "timing_basis": event["timing_basis"],
                "preview_ms": event["preview_ms"],
                "response_ms": event["response_ms"],
                "audio_duration_ms": end - start,
                "transition_gap_ms": event.get("transition_gap_ms", 0),
                "asset": list(asset),
                "offset_ms": start,
            }
        )
    return result


def selected_schedule(selected, by_group, seconds):
    groups = dict.fromkeys(
        q.group_version for unit in selected for q in unit.members if q.category.startswith("CO")
    )
    events = [event for group in groups for event in by_group.get(group, [])]
    return schedule(events, budget_ms=min(CO_MS, seconds * 1000), source=False)
