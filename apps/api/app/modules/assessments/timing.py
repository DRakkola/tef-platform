"""Server clock primitives. All intervals are half-open, including audio phases."""

import datetime as dt
import math
from typing import Any

from app.core.exceptions import AppException

CO_MS = 2_400_000
DURATIONS = {"CE": 3600, "CO": 2400, "EE_A": 1500, "EE_B": 2100, "EO_A": 300, "EO_B": 600}
PRACTICE_PREP = 60


def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def remaining(end: dt.datetime, now: dt.datetime) -> int:
    return max(0, math.ceil((end - now).total_seconds()))


def invalid() -> AppException:
    return AppException("Calendrier d’écoute invalide ou trop long.", "CO_SCHEDULE_INVALID", 409)


def schedule(
    events: list[dict[str, Any]], *, budget_ms: int = CO_MS, source: bool = True
) -> list[dict[str, Any]]:
    """Collapse question references to one event and reject inconsistent shared audio."""
    unique: dict[str, dict[str, Any]] = {}
    total = 0
    for event in events:
        key = event.get("event_id")
        if (
            not isinstance(key, str)
            or not key
            or (source and event.get("timing_basis") != "SOURCE")
        ):
            raise invalid()
        times = [
            event.get("preview_ms"),
            event.get("audio_duration_ms"),
            event.get("response_ms"),
            event.get("transition_gap_ms", 0),
        ]
        if any(type(v) is not int or v < 0 for v in times) or not times[1] or not times[2]:
            raise invalid()
        if key in unique:
            if unique[key] != event:
                raise invalid()
            continue
        total += sum(times)
        if total > budget_ms:
            raise invalid()
        unique[key] = event
    if source and not unique:
        raise invalid()
    return list(unique.values())
