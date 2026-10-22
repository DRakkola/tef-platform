"""Diagnostic exam: assessment flags, adaptive config, attempt delivery log.

Revision ID: 0046_diagnostic_exam
Revises: 0045_unify_exercise_domain_taxonomy
Create Date: 2026-10-20 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0046_diagnostic_exam"
down_revision: str | None = "0045_unify_exercise_domain_taxonomy"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # 1. assessments: is_diagnostic + adaptive_config
    if is_postgres:
        op.execute(
            "ALTER TABLE assessments ADD COLUMN IF NOT EXISTS is_diagnostic BOOLEAN NOT NULL DEFAULT false;"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_assessments_is_diagnostic ON assessments(is_diagnostic);"
        )
        op.execute("ALTER TABLE assessments ADD COLUMN IF NOT EXISTS adaptive_config JSONB;")
    else:
        with op.batch_alter_table("assessments") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "is_diagnostic",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.text("false"),
                )
            )
            batch_op.create_index("ix_assessments_is_diagnostic", ["is_diagnostic"])
            batch_op.add_column(sa.Column("adaptive_config", sa.JSON(), nullable=True))

    # 2. attempt_delivered_items table
    op.create_table(
        "attempt_delivered_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "attempt_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("attempts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.Column("stage", sa.Integer(), nullable=False),
        sa.Column("ability_before", sa.Float(), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("selection_meta", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("attempt_id", "order_index", name="uq_delivered_attempt_order"),
        sa.UniqueConstraint("attempt_id", "question_id", name="uq_delivered_attempt_question"),
    )
    op.create_index(
        "ix_attempt_delivered_items_id",
        "attempt_delivered_items",
        ["id"],
    )
    op.create_index(
        "ix_attempt_delivered_items_attempt_id",
        "attempt_delivered_items",
        ["attempt_id"],
    )
    op.create_index(
        "ix_attempt_delivered_items_question_id",
        "attempt_delivered_items",
        ["question_id"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    op.drop_index("ix_attempt_delivered_items_question_id", table_name="attempt_delivered_items")
    op.drop_index("ix_attempt_delivered_items_attempt_id", table_name="attempt_delivered_items")
    op.drop_index("ix_attempt_delivered_items_id", table_name="attempt_delivered_items")
    op.drop_table("attempt_delivered_items")

    if is_postgres:
        op.execute("ALTER TABLE assessments DROP COLUMN IF EXISTS adaptive_config;")
        op.execute("DROP INDEX IF EXISTS ix_assessments_is_diagnostic;")
        op.execute("ALTER TABLE assessments DROP COLUMN IF EXISTS is_diagnostic;")
    else:
        with op.batch_alter_table("assessments") as batch_op:
            batch_op.drop_column("adaptive_config")
            batch_op.drop_index("ix_assessments_is_diagnostic")
            batch_op.drop_column("is_diagnostic")
