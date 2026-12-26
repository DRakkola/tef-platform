"""Preserve draft writing criteria and pin published scenario rubrics."""

import sqlalchemy as sa

from alembic import op

revision = "0075_task_metadata"
down_revision = "0074_evidence_events_and_contributions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Null means unknown, not an inferred empty rubric or today's latest revision.
    op.add_column("writing_tasks", sa.Column("evaluation_criteria", sa.JSON(), nullable=True))
    op.add_column("speaking_revisions", sa.Column("rubric_revision_id", sa.Uuid(), nullable=True))
    with op.batch_alter_table("speaking_revisions") as batch:
        batch.create_foreign_key(
            "fk_speaking_rubric_revision",
            "speaking_revisions",
            ["rubric_revision_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    with op.batch_alter_table("speaking_revisions") as batch:
        batch.drop_constraint("fk_speaking_rubric_revision", type_="foreignkey")
        batch.drop_column("rubric_revision_id")
    op.drop_column("writing_tasks", "evaluation_criteria")
