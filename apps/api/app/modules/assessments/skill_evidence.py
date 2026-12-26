"""Resolve diagnostic evidence from the delivered question revision, never later edits."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from app.core.exceptions import AppException


def tag_value(tag: Any, field: str, default=None):
    return tag.get(field, default) if isinstance(tag, dict) else getattr(tag, field, default)


def delivered_snapshot(answer) -> dict | None:
    version = getattr(answer, "question_version", None) if answer is not None else None
    if version is None:
        return None
    if (
        getattr(version, "question_id", None)
        and getattr(answer, "question_id", version.question_id) != version.question_id
    ):
        raise AppException(
            "Answer belongs to a different question revision.", "QUESTION_VERSION_MISMATCH", 409
        )
    return version.snapshot_payload


def delivered_tags(question, answer=None) -> list:
    snapshot = delivered_snapshot(answer)
    return (
        (snapshot.get("skill_tags") or []) if snapshot is not None else (question.skill_tags or [])
    )


def delivered_points(question, answer=None) -> float:
    snapshot = delivered_snapshot(answer)
    return float(
        snapshot.get("points", question.points) if snapshot is not None else question.points
    )


def document_cluster(question, answer=None) -> str:
    snapshot = delivered_snapshot(answer)
    if snapshot is not None:
        stimulus = snapshot.get("stimulus") or {}
        presentation = stimulus.get("student_presentation") or {}
        text = (
            presentation.get("markdown") or stimulus.get("content_text") or stimulus.get("content")
        )
    else:
        state = getattr(question, "__dict__", {})
        if "_sa_instance_state" in state and "stimulus" not in state:
            identity = state.get("stimulus_id")
            return "document-id:" + str(identity) if identity else "question:" + str(question.id)
        stimulus = getattr(question, "stimulus", None)
        presentation = getattr(stimulus, "student_presentation", None) or {}
        text = presentation.get("markdown") or getattr(stimulus, "content_text", None)
    if not text:
        return "question:" + str(question.id)
    normalized = re.sub(r"\s+", " ", text).strip()
    return "document:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def exercise_document_cluster(exercise) -> str:
    """Shared passages and repeated exercise versions count as one source."""
    text = exercise.passage_text or exercise.prompt
    if not text:
        return "exercise:" + str(exercise.id)
    normalized = re.sub(r"\s+", " ", text).strip()
    return "document:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest()
