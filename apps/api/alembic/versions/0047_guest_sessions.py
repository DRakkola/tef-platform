"""Guest sessions: anonymous diagnostic attempt ownership.

Adds a persistent ``guest_sessions`` table and a nullable
``attempts.guest_session_id`` foreign key, relaxes ``attempts.user_id`` to
nullable, enforces a single-owner invariant (authenticated user XOR guest
session), and prevents duplicate in-flight attempts per owner and assessment.

Revision ID: 0047_guest_sessions
Revises: 0046_diagnostic_exam
Create Date: 2026-10-21 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0047_guest_sessions"
down_revision: str | None = "0046_diagnostic_exam"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The application treats both CREATED and STARTED as in-flight (see
# reassessment_engine and AssessmentService.get_attempt_results). The
# non-native SQLAlchemy Enum persists member NAMES, so the stored values
# are uppercase.
_ACTIVE_STATUSES = "('CREATED', 'STARTED')"

_SINGLE_OWNER_CHECK = (
    "(user_id IS NOT NULL AND guest_session_id IS NULL)"
    " OR (user_id IS NULL AND guest_session_id IS NOT NULL)"
)


def _find_duplicate_active_attempts(bind) -> list[sa.Row]:
    """Return (user_id, assessment_id, count) groups violating active uniqueness.

    Read-only pre-check: the migration must never delete or rewrite attempts,
    so duplicate remediation is left to the operator when this raises.
    """
    return list(
        bind.execute(
            sa.text(
                f"""
                SELECT user_id, assessment_id, COUNT(*) AS attempt_count
                FROM attempts
                WHERE user_id IS NOT NULL
                  AND status IN {_ACTIVE_STATUSES}
                GROUP BY user_id, assessment_id
                HAVING COUNT(*) > 1
                ORDER BY attempt_count DESC
                """
            )
        )
    )


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # 0. Guard: existing duplicate active attempts would make the unique
    #    index creation fail with an opaque error. Detect and stop with an
    #    actionable message instead of modifying any student data.
    duplicates = _find_duplicate_active_attempts(bind)
    if duplicates:
        detail = ", ".join(
            f"(user_id={row.user_id}, assessment_id={row.assessment_id}, count={row.attempt_count})"
            for row in duplicates
        )
        raise RuntimeError(
            "Cannot create unique active-attempt indexes: existing attempts "
            f"violate one-active-attempt-per-owner rules: {detail}. "
            "Inspect these attempts, expire or submit the superseded rows "
            "manually via a reviewed data fix, then re-run the migration. "
            "This migration never deletes or rewrites attempts."
        )

    # 1. guest_sessions table
    op.create_table(
        "guest_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_guest_sessions_id", "guest_sessions", ["id"])
    op.create_index("ix_guest_sessions_expires_at", "guest_sessions", ["expires_at"])

    # 2. attempts: guest_session_id FK + nullable user_id + single-owner CHECK.
    #    SQLite cannot ALTER constraints (or set NOT NULL) outside batch mode,
    #    so all attempts-table changes run in one copy-and-move batch there.
    if is_postgres:
        op.execute(
            """
            ALTER TABLE attempts
            ADD COLUMN IF NOT EXISTS guest_session_id UUID
            REFERENCES guest_sessions (id) ON DELETE CASCADE
            """
        )
        op.execute("ALTER TABLE attempts ALTER COLUMN user_id DROP NOT NULL;")
        # Single-owner invariant: authenticated user XOR guest session.
        # Existing rows all have user_id set and guest_session_id NULL, so
        # the first branch validates them without remediation.
        op.create_check_constraint(
            "ck_attempts_single_owner",
            "attempts",
            _SINGLE_OWNER_CHECK,
        )
    else:
        with op.batch_alter_table("attempts") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "guest_session_id",
                    postgresql.UUID(as_uuid=True),
                    nullable=True,
                )
            )
            batch_op.create_foreign_key(
                "fk_attempts_guest_session_id",
                "guest_sessions",
                ["guest_session_id"],
                ["id"],
                ondelete="CASCADE",
            )
            batch_op.alter_column(
                "user_id",
                existing_type=postgresql.UUID(as_uuid=True),
                nullable=True,
            )
            batch_op.create_check_constraint(
                "ck_attempts_single_owner",
                _SINGLE_OWNER_CHECK,
            )

    op.create_index(
        "ix_attempts_guest_session_id",
        "attempts",
        ["guest_session_id"],
    )

    # 3. One in-flight attempt per owner and assessment.
    op.create_index(
        "uq_attempts_active_user_assessment",
        "attempts",
        ["user_id", "assessment_id"],
        unique=True,
        postgresql_where=sa.text(f"user_id IS NOT NULL AND status IN {_ACTIVE_STATUSES}"),
        sqlite_where=sa.text(f"user_id IS NOT NULL AND status IN {_ACTIVE_STATUSES}"),
    )
    op.create_index(
        "uq_attempts_active_guest_assessment",
        "attempts",
        ["guest_session_id", "assessment_id"],
        unique=True,
        postgresql_where=sa.text(f"guest_session_id IS NOT NULL AND status IN {_ACTIVE_STATUSES}"),
        sqlite_where=sa.text(f"guest_session_id IS NOT NULL AND status IN {_ACTIVE_STATUSES}"),
    )


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # Restoring NOT NULL is only safe when no guest-owned attempts remain.
    # Checked before any destructive step so a refusal leaves the schema
    # fully intact. Never delete guest attempts to make this succeed.
    orphaned = bind.execute(
        sa.text("SELECT COUNT(*) AS n FROM attempts WHERE user_id IS NULL")
    ).scalar()
    if orphaned:
        raise RuntimeError(
            "Cannot restore attempts.user_id NOT NULL: "
            f"{orphaned} attempt(s) have no authenticated user (guest-owned). "
            "Claim these attempts into accounts or archive them via a reviewed "
            "data fix before downgrading. This migration never deletes attempts."
        )

    op.drop_index("uq_attempts_active_guest_assessment", table_name="attempts")
    op.drop_index("uq_attempts_active_user_assessment", table_name="attempts")
    op.drop_index("ix_attempts_guest_session_id", table_name="attempts")

    if is_postgres:
        op.drop_constraint("ck_attempts_single_owner", "attempts", type_="check")
        op.execute("ALTER TABLE attempts DROP COLUMN IF EXISTS guest_session_id;")
        op.execute("ALTER TABLE attempts ALTER COLUMN user_id SET NOT NULL;")
    else:
        # SQLite: constraint drops and NOT NULL restores require batch mode.
        with op.batch_alter_table("attempts") as batch_op:
            batch_op.drop_constraint("ck_attempts_single_owner", type_="check")
            batch_op.drop_column("guest_session_id")
            batch_op.alter_column(
                "user_id",
                existing_type=postgresql.UUID(as_uuid=True),
                nullable=False,
            )

    op.drop_index("ix_guest_sessions_expires_at", table_name="guest_sessions")
    op.drop_index("ix_guest_sessions_id", table_name="guest_sessions")
    op.drop_table("guest_sessions")
