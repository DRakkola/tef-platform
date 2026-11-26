"""Durable student learning, refresh sessions, usage and referral attribution.

Revision ID: 0053_student_learning_journey
Revises: 0052_attempt_navigation
"""

import sqlalchemy as sa

from alembic import context, op

revision = "0053_student_learning_journey"
down_revision = "0052_attempt_navigation"
branch_labels = None
depends_on = None


def upgrade() -> None:

    op.create_table(
        "auth_refresh_sessions",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_auth_refresh_sessions_expires_at"),
        "auth_refresh_sessions",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_auth_refresh_sessions_id"), "auth_refresh_sessions", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_auth_refresh_sessions_token_hash"),
        "auth_refresh_sessions",
        ["token_hash"],
        unique=True,
    )
    op.create_index(
        op.f("ix_auth_refresh_sessions_user_id"), "auth_refresh_sessions", ["user_id"], unique=False
    )
    op.create_table(
        "study_plans",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("timezone", sa.String(length=50), nullable=False),
        sa.Column("budget_minutes", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "local_date", name="uq_study_plan_day"),
    )
    op.create_index(op.f("ix_study_plans_id"), "study_plans", ["id"], unique=False)
    op.create_index(op.f("ix_study_plans_user_id"), "study_plans", ["user_id"], unique=False)
    op.create_table(
        "study_tasks",
        sa.Column("plan_id", sa.UUID(), nullable=False),
        sa.Column("entity_type", sa.String(length=30), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("reason", sa.String(length=1000), nullable=False),
        sa.Column("modality", sa.String(length=30), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("completed_source_id", sa.Uuid(), nullable=True),
        sa.Column("replacement_reason", sa.String(length=255), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["plan_id"], ["study_plans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_study_tasks_entity_id"), "study_tasks", ["entity_id"], unique=False)
    op.create_index(op.f("ix_study_tasks_id"), "study_tasks", ["id"], unique=False)
    op.create_index(op.f("ix_study_tasks_plan_id"), "study_tasks", ["plan_id"], unique=False)
    op.create_index(op.f("ix_study_tasks_status"), "study_tasks", ["status"], unique=False)
    op.create_table(
        "learning_practice_sessions",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("request_key", sa.String(length=100), nullable=False),
        sa.Column("request_signature", sa.String(length=64), nullable=False),
        sa.Column("modality", sa.String(length=30), nullable=False),
        sa.Column("skill_id", sa.UUID(), nullable=True),
        sa.Column("task_id", sa.UUID(), nullable=True),
        sa.Column("review_id", sa.UUID(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["review_id"], ["spaced_review_items.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["skill_id"], ["skills.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["task_id"], ["study_tasks.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "request_key", name="uq_learning_session_request"),
    )
    op.create_index(
        op.f("ix_learning_practice_sessions_id"), "learning_practice_sessions", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_learning_practice_sessions_status"),
        "learning_practice_sessions",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_learning_practice_sessions_user_id"),
        "learning_practice_sessions",
        ["user_id"],
        unique=False,
    )
    op.create_table(
        "learning_practice_items",
        sa.Column("session_id", sa.UUID(), nullable=False),
        sa.Column("exercise_id", sa.UUID(), nullable=False),
        sa.Column("version_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("attempt_id", sa.UUID(), nullable=True),
        sa.Column("skill_tags", sa.JSON(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["attempt_id"], ["exercise_attempts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["exercise_id"], ["exercises.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["session_id"], ["learning_practice_sessions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["version_id"], ["exercise_versions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "position", name="uq_learning_session_position"),
    )
    op.create_index(
        op.f("ix_learning_practice_items_id"), "learning_practice_items", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_learning_practice_items_session_id"),
        "learning_practice_items",
        ["session_id"],
        unique=False,
    )
    op.create_table(
        "learning_review_outcomes",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("review_id", sa.UUID(), nullable=False),
        sa.Column("request_key", sa.String(length=100), nullable=False),
        sa.Column("outcome", sa.String(length=20), nullable=False),
        sa.Column("attempt_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["attempt_id"], ["exercise_attempts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["review_id"], ["spaced_review_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "request_key", name="uq_review_request"),
    )
    op.create_index(
        op.f("ix_learning_review_outcomes_id"), "learning_review_outcomes", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_learning_review_outcomes_review_id"),
        "learning_review_outcomes",
        ["review_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_learning_review_outcomes_user_id"),
        "learning_review_outcomes",
        ["user_id"],
        unique=False,
    )
    op.create_table(
        "learning_completions",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("source_type", sa.String(length=30), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("modality", sa.String(length=30), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("projected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "source_type", "source_id", name="uq_learning_completion"),
    )
    op.create_index(
        op.f("ix_learning_completions_id"), "learning_completions", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_learning_completions_projected_at"),
        "learning_completions",
        ["projected_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_learning_completions_source_id"),
        "learning_completions",
        ["source_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_learning_completions_user_id"), "learning_completions", ["user_id"], unique=False
    )
    op.create_table(
        "learning_feedback_jobs",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("feature", sa.String(length=30), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error_code", sa.String(length=60), nullable=True),
        sa.Column("result_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "feature", "entity_id", name="uq_learning_feedback_entity"),
    )
    op.create_index(
        op.f("ix_learning_feedback_jobs_entity_id"),
        "learning_feedback_jobs",
        ["entity_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_learning_feedback_jobs_id"), "learning_feedback_jobs", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_learning_feedback_jobs_status"), "learning_feedback_jobs", ["status"], unique=False
    )
    op.create_index(
        op.f("ix_learning_feedback_jobs_user_id"),
        "learning_feedback_jobs",
        ["user_id"],
        unique=False,
    )
    op.create_table(
        "learning_weekly_reminders",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "week_start", name="uq_learning_weekly_reminder"),
    )
    op.create_index(
        op.f("ix_learning_weekly_reminders_id"), "learning_weekly_reminders", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_learning_weekly_reminders_user_id"),
        "learning_weekly_reminders",
        ["user_id"],
        unique=False,
    )
    op.create_table(
        "learning_usage",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("feature", sa.String(length=40), nullable=False),
        sa.Column("reference", sa.String(length=100), nullable=False),
        sa.Column("source_entity_id", sa.Uuid(), nullable=True),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("period", sa.String(length=50), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("credits", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "feature", "reference", name="uq_learning_usage_reference"),
    )
    op.create_index(op.f("ix_learning_usage_feature"), "learning_usage", ["feature"], unique=False)
    op.create_index(op.f("ix_learning_usage_id"), "learning_usage", ["id"], unique=False)
    op.create_index(op.f("ix_learning_usage_period"), "learning_usage", ["period"], unique=False)
    op.create_index(
        op.f("ix_learning_usage_target_id"), "learning_usage", ["target_id"], unique=False
    )
    op.create_index(op.f("ix_learning_usage_user_id"), "learning_usage", ["user_id"], unique=False)
    op.create_table(
        "learning_referral_codes",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index(
        op.f("ix_learning_referral_codes_id"), "learning_referral_codes", ["id"], unique=False
    )
    op.create_table(
        "learning_referrals",
        sa.Column("inviter_id", sa.UUID(), nullable=False),
        sa.Column("invitee_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=25), nullable=False),
        sa.Column("qualifying_timezone", sa.String(length=50), nullable=False),
        sa.Column("reward_period", sa.String(length=10), nullable=True),
        sa.Column("reward_grant_id", sa.UUID(), nullable=True),
        sa.Column("rewarded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["invitee_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["inviter_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reward_grant_id"], ["credit_grants.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invitee_id"),
        sa.UniqueConstraint("reward_grant_id"),
    )
    op.create_index(op.f("ix_learning_referrals_id"), "learning_referrals", ["id"], unique=False)
    op.create_index(
        op.f("ix_learning_referrals_inviter_id"), "learning_referrals", ["inviter_id"], unique=False
    )
    op.add_column("credit_grants", sa.Column("allowed_features", sa.JSON(), nullable=True))
    op.add_column("writing_task_versions", sa.Column("stimulus_text", sa.Text(), nullable=True))


def downgrade() -> None:
    if context.is_offline_mode():
        raise RuntimeError("Learning downgrade requires an online check of live credits and jobs.")
    if not context.is_offline_mode():
        bind = op.get_bind()
        restricted = bind.execute(
            sa.text(
                "SELECT COUNT(*) FROM credit_grants WHERE allowed_features IS NOT NULL AND CAST(allowed_features AS TEXT) <> 'null' AND remaining_credits > 0"
            )
        ).scalar()
        reserved = bind.execute(
            sa.text("SELECT COUNT(*) FROM learning_usage WHERE status='reserved'")
        ).scalar()
        queued = bind.execute(
            sa.text(
                "SELECT COUNT(*) FROM learning_feedback_jobs WHERE status IN ('queued','processing')"
            )
        ).scalar()
        if restricted or reserved or queued:
            raise RuntimeError(
                "Finish or release pending learning usage and restricted credits before downgrading."
            )

    op.drop_column("writing_task_versions", "stimulus_text")
    op.drop_column("credit_grants", "allowed_features")
    op.drop_table("learning_referrals")
    op.drop_table("learning_referral_codes")
    op.drop_table("learning_usage")
    op.drop_table("learning_weekly_reminders")
    op.drop_table("learning_feedback_jobs")
    op.drop_table("learning_completions")
    op.drop_table("learning_review_outcomes")
    op.drop_table("learning_practice_items")
    op.drop_table("learning_practice_sessions")
    op.drop_table("study_tasks")
    op.drop_table("study_plans")
    op.drop_table("auth_refresh_sessions")
