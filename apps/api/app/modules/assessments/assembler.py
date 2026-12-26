"""Bounded deterministic search over intact delivery units."""

import json
import math
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from uuid import UUID

from app.core.exceptions import AppException

from .template_config import Cell, TemplateConfig
from .timing import CO_MS

ALGORITHM = "bundle-v1"
EXPOSURE_POLICY = "last10-or-30days-v1"


@dataclass(frozen=True)
class Candidate:
    id: UUID
    revision: UUID
    category: str
    level: str
    difficulty: int
    response: str
    skills: tuple[str, ...]
    stimulus: UUID | None = None
    stimulus_version: UUID | None = None
    group_version: UUID | None = None
    enemies: tuple[UUID, ...] = ()
    audio_event: str | None = None
    source_ms: int | None = None

    def matches(self, cell: Cell) -> bool:
        return (
            self.category[:2] == cell.section
            and self.response == cell.response
            and (cell.category is None or cell.category == self.category)
            and (cell.level is None or cell.level == self.level)
            and (cell.difficulty is None or cell.difficulty == self.difficulty)
        )


@dataclass(frozen=True)
class Unit:
    key: str
    members: tuple[Candidate, ...]


def exposure_window(history, now: datetime):
    """History is ordered newest first, including attempts outside this template."""
    excluded = set()
    for i, (started, identities) in enumerate(history):
        if i < 10 or started.date() >= now.date() - timedelta(days=30):
            excluded.update(identities)
    return excluded


def infeasible(reason: str):
    return AppException(
        "Impossible de composer cette épreuve avec les contenus disponibles.",
        "ASSEMBLY_INFEASIBLE",
        409,
        details={"reason": reason},
    )


def extend_assignment(
    owners: dict[int, Candidate], members: tuple[Candidate, ...], slots: list[Cell]
) -> bool:
    """Augment the existing matching without counting an item in two quotas."""

    def place(q: Candidate, seen: set[int]) -> bool:
        choices = [i for i, c in enumerate(slots) if i not in seen and q.matches(c)]
        for i in choices:
            if i not in owners:
                owners[i] = q
                return True
        for i in choices:
            if i not in seen:
                seen.add(i)
                if place(owners[i], seen):
                    owners[i] = q
                    return True
        return False

    return all(place(q, set()) for q in members)


def assemble(
    config: TemplateConfig, pool: list[Unit], seed: str, excluded: set[UUID], counts: Counter
) -> list[Unit]:
    exam = config.kind == "SIMULATION_SECTION_CONFIG"

    def available(unit):
        return bool(unit.members) and all(
            q.id not in excluded
            and q.stimulus not in excluded
            and any(q.matches(c) for c in config.cells)
            and (
                not exam
                or q.category[:2] != "CO"
                or (q.audio_event and q.source_ms and q.source_ms > 0)
            )
            for q in unit.members
        )

    def rank(unit):
        # Exponential race weighted by inverse bank exposure. Level matching is hard.
        digest = sha256(json.dumps([ALGORITHM, seed, unit.key]).encode()).digest()
        uniform = (int.from_bytes(digest[:8], "big") + 1) / (2**64 + 1)
        coverage = len({s for q in unit.members for s in q.skills if s in config.skills})
        return (
            -coverage,
            -math.log(uniform) * (1 + max(counts[q.id] for q in unit.members)),
            unit.key,
        )

    units = sorted(filter(available, pool), key=rank)
    if sum(len(u.members) for u in units) < config.count:
        raise infeasible("pool")
    if any(sum(q.matches(c) for u in units for q in u.members) < c.count for c in config.cells):
        raise infeasible("quota")
    for skill, n in config.skills.items():
        if sum(skill in q.skills for u in units for q in u.members) < n:
            raise infeasible("skill")
    slots = [cell for cell in config.cells for _ in range(cell.count)]
    budget = 20000

    def search(start, chosen, items, seen, blocked, events, owners):
        nonlocal budget
        if len(items) == config.count:
            coverage = Counter(s for q in items for s in q.skills)
            if all(coverage[s] >= n for s, n in config.skills.items()):
                return chosen
            return None
        for i in range(start, len(units)):
            budget -= 1
            if budget < 0:
                raise infeasible("search_limit")
            unit = units[i]
            if len(items) + len(unit.members) > config.count:
                continue
            ids = {q.id for q in unit.members}
            stimuli = {q.stimulus for q in unit.members if q.stimulus}
            enemies = {e for q in unit.members for e in q.enemies}
            if (
                len(ids) != len(unit.members)
                or (ids | stimuli) & seen
                or enemies & (seen | ids)
                or ids & blocked
            ):
                continue
            schedule = events.copy()
            if exam:
                for q in unit.members:
                    if q.audio_event and q.source_ms:
                        schedule.setdefault(q.audio_event, q.source_ms)
                if sum(schedule.values()) > CO_MS:
                    continue
                if any(
                    q.audio_event and schedule.get(q.audio_event) != q.source_ms
                    for q in unit.members
                ):
                    continue
            trial = items + list(unit.members)
            updated = owners.copy()
            if not extend_assignment(updated, unit.members, slots):
                continue
            result = search(
                i + 1,
                [*chosen, unit],
                trial,
                seen | ids | stimuli,
                blocked | enemies,
                schedule,
                updated,
            )
            if result:
                return result
        return None

    selected = search(0, [], [], set(), set(), {}, {})
    if not selected:
        raise infeasible("intersection")
    return sorted(selected, key=lambda u: u.members[0].category[:2])
