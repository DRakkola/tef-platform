"""Persist the forward-only assessment cursor.

Revision ID: 0052_attempt_navigation
Revises: 0051_versioned_answer_option_ids
"""

import sqlalchemy as sa

from alembic import op

revision = "0052_attempt_navigation"
down_revision = "0051_versioned_answer_option_ids"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "attempts",
        sa.Column("current_question_index", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    with op.batch_alter_table("attempts") as batch:
        batch.drop_column("current_question_index")
