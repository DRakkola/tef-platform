"""Persist quick rounds alongside standard practice sessions."""

import sqlalchemy as sa

from alembic import op

revision = "0063_practice_modes"
down_revision = "0062_billing_runtime_grants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "learning_practice_sessions",
        sa.Column("mode", sa.String(12), nullable=False, server_default="standard"),
    )
    op.add_column(
        "learning_practice_items",
        sa.Column("is_review", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "learning_quick_practice_launches",
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("request_key", sa.String(100), primary_key=True),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("learning_practice_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_learning_quick_practice_launches_session_id",
        "learning_quick_practice_launches",
        ["session_id"],
    )


def downgrade() -> None:
    op.drop_table("learning_quick_practice_launches")
    op.drop_column("learning_practice_items", "is_review")
    op.drop_column("learning_practice_sessions", "mode")
