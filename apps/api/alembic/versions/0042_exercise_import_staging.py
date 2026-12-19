"""Exercise drills Phase 1: isolated staging architecture for mass exercise import.

Revision ID: 0042_exercise_import_staging
Revises: 0041_exercise_drills_phase1_integrity
Create Date: 2026-10-17 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0042_exercise_import_staging"
down_revision: str | None = "0041_exercise_drills_phase1_integrity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"
    json_type = sa.JSON().with_variant(postgresql.JSONB, "postgresql")

    # 1. Staging Jobs Table
    op.create_table(
        "exercise_import_jobs",
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
        ),
        sa.Column(
            "created_by_user_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_format", sa.String(length=10), nullable=False),
        sa.Column(
            "status",
            sa.String(length=30),
            nullable=False,
            server_default="staged",
        ),
        sa.Column(
            "schema_version",
            sa.String(length=50),
            nullable=False,
            server_default="tef.exercise.import.v1",
        ),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("valid_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("invalid_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("committed_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_summary", json_type, nullable=True),
        sa.Column("import_metadata", json_type, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.create_index(
        "ix_exercise_import_jobs_created_by_user_id",
        "exercise_import_jobs",
        ["created_by_user_id"],
    )
    op.create_index(
        "ix_exercise_import_jobs_status",
        "exercise_import_jobs",
        ["status"],
    )
    op.create_index(
        "ix_exercise_import_jobs_status_created",
        "exercise_import_jobs",
        ["status", "created_at"],
    )

    # 2. Staged Rows Table
    default_empty_array = sa.text("'[]'::jsonb") if is_postgres else sa.text("'[]'")

    op.create_table(
        "exercise_import_rows",
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()") if is_postgres else None,
        ),
        sa.Column(
            "job_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("exercise_import_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("external_id", sa.String(length=100), nullable=True),
        sa.Column("raw_payload", json_type, nullable=False),
        sa.Column("normalized_payload", json_type, nullable=True),
        sa.Column(
            "validation_status",
            sa.String(length=30),
            nullable=False,
            server_default="pending",
        ),
        sa.Column(
            "validation_errors",
            json_type,
            nullable=False,
            server_default=default_empty_array,
        ),
        sa.Column(
            "taxonomy_status",
            sa.String(length=30),
            nullable=False,
            server_default="unverified",
        ),
        sa.Column(
            "resolved_skill_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("skills.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "resolved_subskill_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("skills.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("ai_confidence", sa.Float(), nullable=True),
        sa.Column("ai_rationale", sa.Text(), nullable=True),
        sa.Column(
            "created_exercise_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("exercises.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.create_index(
        "ix_exercise_import_rows_job_id",
        "exercise_import_rows",
        ["job_id"],
    )
    op.create_index(
        "ix_exercise_import_rows_job_status",
        "exercise_import_rows",
        ["job_id", "validation_status"],
    )
    op.create_index(
        "ix_exercise_import_rows_job_row",
        "exercise_import_rows",
        ["job_id", "row_number"],
    )
    op.create_index(
        "ix_exercise_import_rows_external_id",
        "exercise_import_rows",
        ["external_id"],
    )

    # Partial unique index: external_id must be unique within a job when present
    if is_postgres:
        op.execute(
            """
            CREATE UNIQUE INDEX uq_exercise_import_rows_job_external_id
            ON exercise_import_rows (job_id, external_id)
            WHERE external_id IS NOT NULL;
            """
        )
    else:
        op.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_exercise_import_rows_job_external_id
            ON exercise_import_rows (job_id, external_id)
            WHERE external_id IS NOT NULL;
            """
        )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_exercise_import_rows_job_external_id;")
    op.drop_index("ix_exercise_import_rows_external_id", table_name="exercise_import_rows")
    op.drop_index("ix_exercise_import_rows_job_row", table_name="exercise_import_rows")
    op.drop_index("ix_exercise_import_rows_job_status", table_name="exercise_import_rows")
    op.drop_index("ix_exercise_import_rows_job_id", table_name="exercise_import_rows")
    op.drop_table("exercise_import_rows")

    op.drop_index("ix_exercise_import_jobs_status_created", table_name="exercise_import_jobs")
    op.drop_index("ix_exercise_import_jobs_status", table_name="exercise_import_jobs")
    op.drop_index("ix_exercise_import_jobs_created_by_user_id", table_name="exercise_import_jobs")
    op.drop_table("exercise_import_jobs")
