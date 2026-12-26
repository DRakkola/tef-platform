"""Pin versioned clocks without inferring timing rules for historical attempts."""

import sqlalchemy as sa

from alembic import op

revision = "0079_session_timing"
down_revision = "0078_assessment_usage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("attempts", "learning_simulations", "speaking_exams"):
        op.add_column(table, sa.Column("timing_snapshot", sa.JSON(), nullable=True))

    op.add_column(
        "learning_simulations",
        sa.Column("next_transition_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_learning_simulations_next_transition_at", "learning_simulations", ["next_transition_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_learning_simulations_next_transition_at", table_name="learning_simulations")
    op.drop_column("learning_simulations", "next_transition_at")
    for table in ("speaking_exams", "learning_simulations", "attempts"):
        op.drop_column(table, "timing_snapshot")
