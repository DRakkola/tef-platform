"""Shadow mastery projection rebuild from persisted evidence events.

This rebuild is shadow-only: it reads the persisted ``evidence_events``
and ``evidence_contributions`` rows (Alembic 0074) and recomputes the
Beta-Bernoulli mastery projections per ``(learner_id, skill_code,
cefr_level)``. It never writes to learner progress, readiness profiles,
or recommendations.

Authority: ``docs/tef-platform-specs/05_SCORING_AND_FORMULAS.md``
(§4-§7) and ``12_DATA_MODEL_AND_EVENTS.md`` (§5).
"""

from __future__ import annotations

import uuid
from collections import defaultdict

from sqlalchemy import text

from app.modules.assessments.enums import CEFRLevel
from app.modules.learning.evidence_contracts import (
    ContributionState,
    EvidenceContribution,
    project_mastery,
)


async def rebuild_shadow_mastery_projections(db) -> list:
    """Rebuild mastery projections from persisted evidence (idempotent, deterministic).

    Reads the immutable evidence events and contributions, groups by
    ``(learner_id, skill_code, cefr_level)``, and computes the Beta(1,1)
    projection per group via ``project_mastery``. Voided / superseded
    contributions are excluded by ``project_mastery``; groups with no
    active contributions yield ``NOT_ASSESSED`` (distinct from a numeric
    zero). The result is deterministically sorted.

    Returns a sorted list of ``MasteryProjection``.
    """
    rows_result = await db.execute(
        text(
            """
            SELECT c.event_id, c.skill_code, c.cefr_level, c.skill_weight,
                   c.observation_weight, c.contribution_weight, c.outcome,
                   c.weighted_success, c.weighted_failure, c.activation_state,
                   c.event_key, e.learner_id
            FROM evidence_contributions c
            JOIN evidence_events e ON c.event_id = e.id
            """
        )
    )
    rows = rows_result.all()

    # Group all contribution rows (including voided/superseded) by
    # (learner_id, skill_code, cefr_level) so groups with no active
    # contributions still surface as NOT_ASSESSED.
    grouped: dict[tuple, list[EvidenceContribution]] = defaultdict(list)
    for row in rows:
        cefr_level = (
            row.cefr_level
            if isinstance(row.cefr_level, CEFRLevel)
            else CEFRLevel(row.cefr_level)
        )
        activation_state = (
            row.activation_state
            if isinstance(row.activation_state, ContributionState)
            else ContributionState(row.activation_state)
        )
        learner_id = (
            row.learner_id
            if isinstance(row.learner_id, uuid.UUID)
            else uuid.UUID(str(row.learner_id))
        )
        grouped[(learner_id, row.skill_code, cefr_level)].append(
            EvidenceContribution(
                event_key=row.event_key,
                skill_code=row.skill_code,
                cefr_level=cefr_level,
                skill_weight=row.skill_weight,
                observation_weight=row.observation_weight,
                contribution_weight=row.contribution_weight,
                outcome=row.outcome,
                weighted_success=row.weighted_success,
                weighted_failure=row.weighted_failure,
                activation_state=activation_state,
            )
        )

    projections = []
    for key in sorted(grouped, key=lambda k: (str(k[0]), k[1], k[2].value)):
        learner_id, skill_code, cefr_level = key
        projections.append(
            project_mastery(learner_id, skill_code, cefr_level, grouped[key])
        )
    return projections
