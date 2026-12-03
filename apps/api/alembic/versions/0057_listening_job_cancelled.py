"""Allow administrators to cancel queued listening audio jobs.

Revision ID: 0057_listening_job_cancelled
Revises: 0056_listening_audio_jobs
"""

from alembic import op

revision = "0057_listening_job_cancelled"
down_revision = "0056_listening_audio_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("listening_audio_jobs") as batch:
        batch.drop_constraint("ck_listening_job_status", type_="check")
        batch.create_check_constraint(
            "ck_listening_job_status",
            "status IN ('queued','running','succeeded','failed','cancelled')",
        )


def downgrade() -> None:
    op.execute("UPDATE listening_audio_jobs SET status = 'failed' WHERE status = 'cancelled'")
    op.execute("UPDATE ai_generation_jobs SET status = 'failed' WHERE status = 'cancelled'")
    with op.batch_alter_table("listening_audio_jobs") as batch:
        batch.drop_constraint("ck_listening_job_status", type_="check")
        batch.create_check_constraint(
            "ck_listening_job_status", "status IN ('queued','running','succeeded','failed')"
        )
