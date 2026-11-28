"""Persist listening audio generation jobs.

Revision ID: 0056_listening_audio_jobs
Revises: 0055_trusted_auth_roles
"""

import sqlalchemy as sa

from alembic import op

revision = "0056_listening_audio_jobs"
down_revision = "0055_trusted_auth_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "listening_audio_jobs",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "stimulus_id",
            sa.UUID(),
            sa.ForeignKey("stimuli.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("stimulus_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("request_payload", sa.JSON(), nullable=False),
        sa.Column(
            "media_asset_id", sa.UUID(), sa.ForeignKey("media_assets.id", ondelete="SET NULL")
        ),
        sa.Column("created_by_user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("error_message", sa.Text()),
        sa.Column("celery_task_id", sa.String(128)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "status IN ('queued','running','succeeded','failed')", name="ck_listening_job_status"
        ),
    )
    for column in ("id", "stimulus_id", "status"):
        op.create_index(f"ix_listening_audio_jobs_{column}", "listening_audio_jobs", [column])
    if op.get_bind().dialect.name == "postgresql":
        # Match the API-only boundary introduced in 0054. Job requests contain
        # private transcripts and must never be reachable through the Data API.
        op.execute("ALTER TABLE public.listening_audio_jobs ENABLE ROW LEVEL SECURITY")
        op.execute("REVOKE ALL ON TABLE public.listening_audio_jobs FROM PUBLIC")
        op.execute("""
            DO $listening_boundary$
            DECLARE browser_role text;
            BEGIN
                FOR browser_role IN SELECT rolname FROM pg_roles
                    WHERE rolname IN ('anon', 'authenticated')
                LOOP
                    EXECUTE format('REVOKE ALL ON TABLE public.listening_audio_jobs FROM %I', browser_role);
                END LOOP;
            END
            $listening_boundary$;
        """)


def downgrade() -> None:
    op.drop_table("listening_audio_jobs")
