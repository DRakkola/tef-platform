"""Assessments domain; pure contracts can be imported without database setup."""

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.modules.assessments.question_validation import (
        QuestionValidationEngine,
        ValidationIssue,
        ValidationResult,
        ValidationSeverity,
    )

__all__ = [
    "QuestionValidationEngine",
    "ValidationIssue",
    "ValidationResult",
    "ValidationSeverity",
]


def __getattr__(name: str):
    if name in __all__:
        return getattr(import_module("app.modules.assessments.question_validation"), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
