"""Persist full simulation reservations and versioned modality calibration."""

import sqlalchemy as sa

from alembic import op

revision = "0064_learning_simulations"
down_revision = "0063_practice_modes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table, column in (
        ("assessments", "cefr_calibration"),
        ("assessment_versions", "cefr_calibration"),
        ("attempt_scores", "modality_estimates"),
    ):
        op.add_column(table, sa.Column(column, sa.JSON(), nullable=True))
    op.create_table(
        "learning_simulations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("reservation_deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "request_id", name="uq_simulation_request"),
    )
    op.create_index("ix_learning_simulations_user_id", "learning_simulations", ["user_id"])
    op.create_index(
        "ix_learning_simulations_reservation_deadline",
        "learning_simulations",
        ["reservation_deadline"],
    )
    op.create_table(
        "learning_simulation_parts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "simulation_id",
            sa.Uuid(),
            sa.ForeignKey("learning_simulations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("content_id", sa.Uuid()),
        sa.Column("content_version", sa.Integer()),
        sa.Column("activity_id", sa.Uuid(), unique=True),
        sa.Column("usage_reference", sa.String(100), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("simulation_id", "kind", name="uq_simulation_component"),
    )
    op.create_index(
        "ix_learning_simulation_parts_simulation_id", "learning_simulation_parts", ["simulation_id"]
    )


def downgrade() -> None:
    op.drop_table("learning_simulation_parts")
    op.drop_table("learning_simulations")
    op.drop_column("attempt_scores", "modality_estimates")
    op.drop_column("assessment_versions", "cefr_calibration")
    op.drop_column("assessments", "cefr_calibration")
