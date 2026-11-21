"""Register immutable portable revisions independently of working content.

Revision ID: 0049_bank_import_registry
Revises: 0048_question_bank_groups
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0049_bank_import_registry"
down_revision = "0048_question_bank_groups"
branch_labels = None
depends_on = None


def upgrade():
    uuid = postgresql.UUID(as_uuid=True)
    op.create_table(
        "question_bank_revisions",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("entity_kind", sa.String(30), nullable=False),
        sa.Column("external_id", sa.String(128), nullable=False),
        sa.Column("source_revision", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column(
            "canonical_payload",
            sa.JSON().with_variant(postgresql.JSONB, "postgresql"),
            nullable=False,
        ),
        sa.Column("target_id", uuid, nullable=False),
        sa.Column("target_version", sa.Integer(), nullable=True),
        sa.Column("runtime_hash", sa.String(64), nullable=True),
        sa.Column("created_by_user_id", uuid, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "entity_kind", "external_id", "source_revision", name="uq_bank_revision_identity"
        ),
        sa.CheckConstraint("source_revision >= 1", name="ck_bank_registry_revision"),
        sa.CheckConstraint(
            "entity_kind IN ('sources','assets','rubrics','stimuli','questions','question_groups')",
            name="ck_bank_registry_kind",
        ),
    )
    op.create_index("ix_question_bank_revisions_id", "question_bank_revisions", ["id"])
    op.create_index(
        "ix_question_bank_revisions_external_id", "question_bank_revisions", ["external_id"]
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "CREATE TRIGGER immutable_bank_revision BEFORE UPDATE OR DELETE ON question_bank_revisions FOR EACH ROW EXECUTE FUNCTION reject_bank_snapshot_mutation()"
        )
    else:
        op.execute("""CREATE TRIGGER immutable_bank_revision_update BEFORE UPDATE ON question_bank_revisions
            WHEN NOT (NEW.created_by_user_id IS NULL AND NEW.id IS OLD.id
                AND NEW.entity_kind IS OLD.entity_kind AND NEW.external_id IS OLD.external_id
                AND NEW.source_revision IS OLD.source_revision AND NEW.content_hash IS OLD.content_hash
                AND NEW.canonical_payload IS OLD.canonical_payload AND NEW.target_id IS OLD.target_id
                AND NEW.target_version IS OLD.target_version AND NEW.runtime_hash IS OLD.runtime_hash
                AND NEW.created_at IS OLD.created_at)
            BEGIN SELECT RAISE(ABORT, 'Question bank revisions are append-only'); END""")
        op.execute(
            "CREATE TRIGGER immutable_bank_revision_delete BEFORE DELETE ON question_bank_revisions BEGIN SELECT RAISE(ABORT, 'Question bank revisions are append-only'); END"
        )


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS immutable_bank_revision ON question_bank_revisions")
    else:
        op.execute("DROP TRIGGER IF EXISTS immutable_bank_revision_update")
        op.execute("DROP TRIGGER IF EXISTS immutable_bank_revision_delete")
    op.drop_table("question_bank_revisions")
