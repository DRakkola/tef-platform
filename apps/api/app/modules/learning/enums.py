"""Enums for the learning intelligence domain."""

from enum import Enum


class SkillDomain(str, Enum):
    """Canonical skill and exercise domains supported by the TEF preparation platform."""

    READING = "reading"
    LISTENING = "listening"
    WRITING = "writing"
    SPEAKING = "speaking"
    VOCABULARY = "vocabulary"
    GRAMMAR = "grammar"
    CONJUGATION = "conjugation"


# Backward-compatible alias for existing imports
SkillCategory = SkillDomain


class RecommendationType(str, Enum):
    """Types of learning recommendations."""

    EXERCISE = "exercise"
    REVIEW = "review"
    PRACTICE = "practice"


class RecommendationStatus(str, Enum):
    """Lifecycle status of a recommendation."""

    PENDING = "pending"
    STARTED = "started"
    ACTIVE = "active"
    COMPLETED = "completed"
    DISMISSED = "dismissed"
