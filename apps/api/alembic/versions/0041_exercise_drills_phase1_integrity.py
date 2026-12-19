"""Exercise drills Phase 1: data integrity, exercise metadata, version association, and attempt idempotency.

Revision ID: 0041_exercise_drills_phase1_integrity
Revises: 0040_ai_generation_jobs
Create Date: 2026-10-16 03:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0041_exercise_drills_phase1_integrity"
down_revision: str | None = "0040_ai_generation_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # 1. Add backward-compatible metadata to exercises table
    if is_postgres:
        op.execute(
            "ALTER TABLE exercises ADD COLUMN IF NOT EXISTS response_type VARCHAR(50) NOT NULL DEFAULT 'single_choice';"
        )
        op.execute("ALTER TABLE exercises ADD COLUMN IF NOT EXISTS passage_text TEXT;")
        op.execute("ALTER TABLE exercises ADD COLUMN IF NOT EXISTS media_url VARCHAR(500);")
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_exercises_response_type ON exercises(response_type);"
        )
    else:
        with op.batch_alter_table("exercises") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "response_type",
                    sa.String(50),
                    nullable=False,
                    server_default=sa.text("'single_choice'"),
                )
            )
            batch_op.add_column(sa.Column("passage_text", sa.Text(), nullable=True))
            batch_op.add_column(sa.Column("media_url", sa.String(500), nullable=True))
            batch_op.create_index("ix_exercises_response_type", ["response_type"])

    # 2. Add metadata to exercise_versions snapshot table
    if is_postgres:
        op.execute(
            "ALTER TABLE exercise_versions ADD COLUMN IF NOT EXISTS response_type VARCHAR(50) NOT NULL DEFAULT 'single_choice';"
        )
        op.execute("ALTER TABLE exercise_versions ADD COLUMN IF NOT EXISTS passage_text TEXT;")
        op.execute("ALTER TABLE exercise_versions ADD COLUMN IF NOT EXISTS media_url VARCHAR(500);")
    else:
        with op.batch_alter_table("exercise_versions") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "response_type",
                    sa.String(50),
                    nullable=False,
                    server_default=sa.text("'single_choice'"),
                )
            )
            batch_op.add_column(sa.Column("passage_text", sa.Text(), nullable=True))
            batch_op.add_column(sa.Column("media_url", sa.String(500), nullable=True))

    # 3. Ensure subskill_id on exercise_skills table
    if is_postgres:
        op.execute(
            "ALTER TABLE exercise_skills ADD COLUMN IF NOT EXISTS subskill_id UUID REFERENCES skills(id) ON DELETE RESTRICT;"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_exercise_skills_subskill_id ON exercise_skills(subskill_id);"
        )
    else:
        with op.batch_alter_table("exercise_skills") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "subskill_id",
                    sa.UUID(as_uuid=True),
                    sa.ForeignKey("skills.id", ondelete="RESTRICT"),
                    nullable=True,
                )
            )
            batch_op.create_index("ix_exercise_skills_subskill_id", ["subskill_id"])

    # 4. Add version association and idempotency tracking to exercise_attempts
    if is_postgres:
        op.execute(
            "ALTER TABLE exercise_attempts ADD COLUMN IF NOT EXISTS exercise_version_id UUID REFERENCES exercise_versions(id) ON DELETE SET NULL;"
        )
        op.execute(
            "ALTER TABLE exercise_attempts ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(128);"
        )
        op.execute(
            "ALTER TABLE exercise_attempts ADD COLUMN IF NOT EXISTS payload_hash VARCHAR(64);"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_exercise_attempts_exercise_version_id ON exercise_attempts(exercise_version_id);"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_exercise_attempts_idempotency_key ON exercise_attempts(idempotency_key);"
        )
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_exercise_attempts_user_idempotency ON exercise_attempts (user_id, exercise_id, idempotency_key) WHERE idempotency_key IS NOT NULL;"
        )
    else:
        with op.batch_alter_table("exercise_attempts") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "exercise_version_id",
                    sa.UUID(as_uuid=True),
                    sa.ForeignKey("exercise_versions.id", ondelete="SET NULL"),
                    nullable=True,
                )
            )
            batch_op.add_column(sa.Column("idempotency_key", sa.String(128), nullable=True))
            batch_op.add_column(sa.Column("payload_hash", sa.String(64), nullable=True))
            batch_op.create_index(
                "ix_exercise_attempts_exercise_version_id", ["exercise_version_id"]
            )
            batch_op.create_index("ix_exercise_attempts_idempotency_key", ["idempotency_key"])
            batch_op.create_index(
                "ix_exercise_attempts_user_idempotency",
                ["user_id", "exercise_id", "idempotency_key"],
                unique=True,
                sqlite_where=sa.text("idempotency_key IS NOT NULL"),
            )


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # Downgrade exercise_attempts
    if is_postgres:
        op.execute("DROP INDEX IF EXISTS ix_exercise_attempts_user_idempotency;")
        op.execute("DROP INDEX IF EXISTS ix_exercise_attempts_idempotency_key;")
        op.execute("DROP INDEX IF EXISTS ix_exercise_attempts_exercise_version_id;")
        op.execute("ALTER TABLE exercise_attempts DROP COLUMN IF EXISTS payload_hash;")
        op.execute("ALTER TABLE exercise_attempts DROP COLUMN IF EXISTS idempotency_key;")
        op.execute("ALTER TABLE exercise_attempts DROP COLUMN IF EXISTS exercise_version_id;")
    else:
        with op.batch_alter_table("exercise_attempts") as batch_op:
            batch_op.drop_index("ix_exercise_attempts_user_idempotency")
            batch_op.drop_index("ix_exercise_attempts_idempotency_key")
            batch_op.drop_index("ix_exercise_attempts_exercise_version_id")
            batch_op.drop_column("payload_hash")
            batch_op.drop_column("idempotency_key")
            batch_op.drop_column("exercise_version_id")

    # Downgrade exercise_skills
    if is_postgres:
        op.execute("DROP INDEX IF EXISTS ix_exercise_skills_subskill_id;")
        op.execute("ALTER TABLE exercise_skills DROP COLUMN IF EXISTS subskill_id;")
    else:
        with op.batch_alter_table("exercise_skills") as batch_op:
            batch_op.drop_index("ix_exercise_skills_subskill_id")
            batch_op.drop_column("subskill_id")

    # Downgrade exercise_versions
    if is_postgres:
        op.execute("ALTER TABLE exercise_versions DROP COLUMN IF EXISTS media_url;")
        op.execute("ALTER TABLE exercise_versions DROP COLUMN IF EXISTS passage_text;")
        op.execute("ALTER TABLE exercise_versions DROP COLUMN IF EXISTS response_type;")
    else:
        with op.batch_alter_table("exercise_versions") as batch_op:
            batch_op.drop_column("media_url")
            batch_op.drop_column("passage_text")
            batch_op.drop_column("response_type")

    # Downgrade exercises
    if is_postgres:
        op.execute("DROP INDEX IF EXISTS ix_exercises_response_type;")
        op.execute("ALTER TABLE exercises DROP COLUMN IF EXISTS media_url;")
        op.execute("ALTER TABLE exercises DROP COLUMN IF EXISTS passage_text;")
        op.execute("ALTER TABLE exercises DROP COLUMN IF EXISTS response_type;")
    else:
        with op.batch_alter_table("exercises") as batch_op:
            batch_op.drop_index("ix_exercises_response_type")
            batch_op.drop_column("media_url")
            batch_op.drop_column("passage_text")
            batch_op.drop_column("response_type")
