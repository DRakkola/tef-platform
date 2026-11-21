"""Opt-in question-wide weighting contract; legacy per-dimension tags stay compatible."""

from __future__ import annotations

import math
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select

from app.modules.admin.diagnostic_taxonomy import VERSION_ID, WEIGHTING_MODEL, DiagnosticTagContext
from app.modules.assessments.models import Skill


def value(tag: Any, field: str, default=None):
    return tag.get(field, default) if isinstance(tag, dict) else getattr(tag, field, default)


def is_diagnostic(tag: Any) -> bool:
    return (value(tag, "context") or {}).get("weighting_model") == WEIGHTING_MODEL


async def audit_diagnostic_tags(db, tags, skills):
    issues = []

    def issue(code, message):
        issues.append(
            {
                "code": code,
                "message": message,
                "severity": "blocking",
                "field": "skill_tags",
                "rule": "taxonomy",
                "status_code": 422,
            }
        )

    if not any(is_diagnostic(t) for t in tags):
        if any(str(skill.taxonomy_version_id) == VERSION_ID for skill in skills):
            issue(
                "DIAGNOSTIC_MODEL_REQUIRED",
                "Use the diagnostic weighting contract for this release; legacy per-dimension tags cannot be used.",
            )
            return issues
        return None
    if len(tags) > 5:
        issue("DIAGNOSTIC_TAG_LIMIT", "A question can measure at most five diagnostic targets.")
    weights = []
    primaries = []
    for tag in tags:
        if not is_diagnostic(tag):
            issue(
                "MIXED_WEIGHTING_MODELS",
                "Convert all question tags together; do not mix legacy and diagnostic weights.",
            )
            continue
        try:
            context = DiagnosticTagContext.model_validate(value(tag, "context"))
        except ValidationError:
            issue(
                "INVALID_DIAGNOSTIC_CONTEXT",
                "Each diagnostic tag needs an evidence type and a meaningful rationale.",
            )
            continue
        weight = float(value(tag, "weight", 0))
        weights.append(weight)
        role = value(tag, "role", "primary")
        role = role.value if hasattr(role, "value") else role
        if role not in ("primary", "secondary"):
            issue("INVALID_DIAGNOSTIC_ROLE", "Use primary or secondary for each target.")
        if role == "primary":
            primaries.append(weight)
            if context.evidence_type != "DIRECT":
                issue(
                    "PRIMARY_EVIDENCE_REQUIRED",
                    "The primary target must be directly assessed by the question.",
                )
    if any(not math.isfinite(w) or w <= 0 or w > 1 for w in weights) or not math.isclose(
        sum(weights), 1, abs_tol=0.001
    ):
        issue(
            "INVALID_TAG_WEIGHT",
            "Diagnostic weights must be finite, positive and sum to 1.0 across the whole question.",
        )
    if len(primaries) != 1:
        issue("DIAGNOSTIC_PRIMARY_COUNT", "Assign exactly one primary target per question.")
    elif weights and primaries[0] < max(weights):
        issue(
            "DIAGNOSTIC_PRIMARY_WEIGHT",
            "The primary target must have the largest weight (ties are allowed).",
        )
    versions = {s.taxonomy_version_id for s in skills}
    if len(versions) > 1 or None in versions:
        issue(
            "MIXED_TAXONOMY_VERSIONS",
            "Diagnostic tags must belong to one explicit taxonomy release.",
        )
    ids = [s.id for s in skills]
    parents = (
        set(
            (
                await db.scalars(
                    select(Skill.parent_id).where(
                        Skill.parent_id.in_(ids), Skill.is_active.is_(True)
                    )
                )
            ).all()
        )
        if ids
        else set()
    )
    for skill in skills:
        if not skill.is_assessable or skill.id in parents:
            issue(
                "DIAGNOSTIC_LEAF_REQUIRED",
                f"'{skill.code}' is a family/container; select an assessable leaf target.",
            )
    return issues
