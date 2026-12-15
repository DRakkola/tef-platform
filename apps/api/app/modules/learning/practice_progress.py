"""Compare independent observations of like difficulty and provenance."""

from app.modules.billing.learning_access import utc


def comparable_trend(scoped, *, require_verified=False):
    comparable = {}
    for ev in sorted(scoped, key=lambda row: utc(row.observed_at)):
        meta = ev.metadata_payload or {}
        if not meta.get("level") or meta.get("assisted") or meta.get("independent") is False:
            continue
        if require_verified and (
            meta.get("assisted") is not False
            or meta.get("difficulty") is None
            or not (meta.get("form") or meta.get("exercise_version_id"))
        ):
            continue
        group = (
            ev.skill_id,
            ev.taxonomy_version_id,
            meta["level"],
            ev.source_type,
            ev.calculation_version,
            meta.get("mode"),
            meta.get("difficulty"),
            meta.get("rubric"),
            meta.get("coach"),
        )
        document = meta.get(
            "document_cluster",
            meta.get("exercise_id", meta.get("submission_id", str(ev.source_id))),
        )
        comparable.setdefault(group, {}).setdefault(document, ev)
    pairs = []
    for independent in comparable.values():
        values = list(independent.values())
        if len(values) >= 4:
            midpoint = len(values) // 2
            pairs.append(
                (
                    sum(row.normalized_score for row in values[:midpoint]) / midpoint,
                    sum(row.normalized_score for row in values[midpoint:])
                    / (len(values) - midpoint),
                )
            )
    before = round(sum(pair[0] for pair in pairs) / len(pairs), 1) if pairs else None
    recent = round(sum(pair[1] for pair in pairs) / len(pairs), 1) if pairs else None
    trend = (
        "insufficient_data"
        if not pairs
        else "improving"
        if recent - before >= 5
        else "declining"
        if recent - before <= -5
        else "stable"
    )
    return {
        "trend": trend,
        "previous_accuracy": before,
        "recent_accuracy": recent,
        "fresh_observations": len(
            {document for independent in comparable.values() for document in independent}
        ),
    }
