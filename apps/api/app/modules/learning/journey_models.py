"""Durable daily learning plans, grouped practice, reviews and projection outbox."""

import datetime
import uuid
from typing import Any

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimeStampedUUIDModel


class StudyPlan(TimeStampedUUIDModel):
    __tablename__ = "study_plans"
    __table_args__ = (UniqueConstraint("user_id", "local_date", name="uq_study_plan_day"),)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    local_date: Mapped[datetime.date] = mapped_column(Date)
    timezone: Mapped[str] = mapped_column(String(50))
    budget_minutes: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer, default=1)


class StudyTask(TimeStampedUUIDModel):
    __tablename__ = "study_tasks"
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("study_plans.id", ondelete="CASCADE"), index=True
    )
    entity_type: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[uuid.UUID] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(255))
    reason: Mapped[str] = mapped_column(String(1000))
    modality: Mapped[str] = mapped_column(String(30), default="reading")
    minutes: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    completed_source_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    replacement_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class LearningPracticeSession(TimeStampedUUIDModel):
    __tablename__ = "learning_practice_sessions"
    __table_args__ = (
        UniqueConstraint("user_id", "request_key", name="uq_learning_session_request"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    request_key: Mapped[str] = mapped_column(String(100))
    request_signature: Mapped[str] = mapped_column(String(64))
    mode: Mapped[str] = mapped_column(String(12), default="standard", server_default="standard")
    modality: Mapped[str] = mapped_column(String(30))
    skill_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("skills.id", ondelete="SET NULL"), nullable=True
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("study_tasks.id", ondelete="SET NULL"), nullable=True
    )
    review_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("spaced_review_items.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), default="started", index=True)


class QuickPracticeLaunch(Base):
    __tablename__ = "learning_quick_practice_launches"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    request_key: Mapped[str] = mapped_column(String(100), primary_key=True)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_practice_sessions.id", ondelete="CASCADE"), index=True
    )


class LearningPracticeItem(TimeStampedUUIDModel):
    __tablename__ = "learning_practice_items"
    __table_args__ = (
        UniqueConstraint("session_id", "position", name="uq_learning_session_position"),
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_practice_sessions.id", ondelete="CASCADE"), index=True
    )
    exercise_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exercises.id", ondelete="RESTRICT"))
    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exercise_versions.id", ondelete="RESTRICT")
    )
    position: Mapped[int] = mapped_column(Integer)
    attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("exercise_attempts.id", ondelete="SET NULL"), nullable=True
    )
    skill_tags: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    is_review: Mapped[bool] = mapped_column(default=False, server_default="false")


class ReviewOutcome(TimeStampedUUIDModel):
    __tablename__ = "learning_review_outcomes"
    __table_args__ = (UniqueConstraint("user_id", "request_key", name="uq_review_request"),)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    review_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("spaced_review_items.id", ondelete="CASCADE"), index=True
    )
    request_key: Mapped[str] = mapped_column(String(100))
    outcome: Mapped[str] = mapped_column(String(20))
    attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("exercise_attempts.id", ondelete="SET NULL"), nullable=True
    )


class LearningCompletion(TimeStampedUUIDModel):
    __tablename__ = "learning_completions"
    __table_args__ = (
        UniqueConstraint("user_id", "source_type", "source_id", name="uq_learning_completion"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    source_type: Mapped[str] = mapped_column(String(30))
    source_id: Mapped[uuid.UUID] = mapped_column(index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column()
    modality: Mapped[str] = mapped_column(String(30))
    local_date: Mapped[datetime.date] = mapped_column(Date)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    next_retry_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    projected_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )


class ProductionFeedbackJob(TimeStampedUUIDModel):
    __tablename__ = "learning_feedback_jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "feature", "entity_id", name="uq_learning_feedback_entity"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    feature: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[uuid.UUID] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    result_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)


def _initial_transition(context):
    """An ordered run must wake even if its first state request never arrives."""
    plan = context.get_current_parameters().get("timing_snapshot") or {}
    if plan.get("order") and not plan["windows"]:
        return datetime.datetime.fromisoformat(plan["started"])
    return None


class SimulationRun(TimeStampedUUIDModel):
    __tablename__ = "learning_simulations"
    next_transition_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True), index=True, default=_initial_transition
    )
    timing_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        JSON(none_as_null=True), nullable=True
    )
    confirmation_id: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    __table_args__ = (UniqueConstraint("user_id", "request_id", name="uq_simulation_request"),)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    request_id: Mapped[uuid.UUID]
    reservation_deadline: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), index=True
    )
    closed_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(timezone=True))


class SimulationPart(TimeStampedUUIDModel):
    __tablename__ = "learning_simulation_parts"
    __table_args__ = (UniqueConstraint("simulation_id", "kind", name="uq_simulation_component"),)
    simulation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_simulations.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    content_id: Mapped[uuid.UUID | None]
    content_version: Mapped[int | None]
    activity_id: Mapped[uuid.UUID | None] = mapped_column(unique=True)
    usage_reference: Mapped[str] = mapped_column(String(100), unique=True)


class WeeklyReminderDelivery(TimeStampedUUIDModel):
    __tablename__ = "learning_weekly_reminders"
    __table_args__ = (
        UniqueConstraint("user_id", "week_start", name="uq_learning_weekly_reminder"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    week_start: Mapped[datetime.date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="pending")
