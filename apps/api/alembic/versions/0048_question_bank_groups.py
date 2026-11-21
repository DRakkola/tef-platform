"""Add rich stimulus revisions, portable identities and ordered question groups.

Revision ID: 0048_question_bank_groups
Revises: 0047_guest_sessions
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0048_question_bank_groups"
down_revision = "0047_guest_sessions"
branch_labels = None
depends_on = None

JSON = sa.JSON().with_variant(postgresql.JSONB, "postgresql")
UUID = postgresql.UUID(as_uuid=True)
SNAPSHOTS = (
    "stimulus_versions",
    "question_group_versions",
    "question_bank_sources",
    "question_bank_assets",
)


def _id():
    return sa.Column("id", UUID, primary_key=True)


def _created():
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False)


def _author():
    return sa.Column(
        "created_by_user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


def upgrade():
    for table in ("stimuli", "questions"):
        op.add_column(table, sa.Column("external_id", sa.String(128), nullable=True))
        op.add_column(table, sa.Column("source_revision", sa.Integer(), nullable=True))
        op.create_index(f"uq_{table}_external_id", table, ["external_id"], unique=True)
    op.add_column("questions", sa.Column("bank_payload", JSON, nullable=True))
    op.add_column("stimuli", sa.Column("version", sa.Integer(), server_default="1", nullable=False))
    op.add_column("stimuli", sa.Column("content_type", sa.String(30), nullable=True))
    for column in (
        "content_blocks",
        "student_presentation",
        "source_metadata",
        "provenance_payload",
    ):
        op.add_column("stimuli", sa.Column(column, JSON, nullable=True))
    op.create_index(
        "uq_question_version_identity", "question_versions", ["question_id", "id"], unique=True
    )

    op.create_table(
        "question_bank_sources",
        _id(),
        sa.Column("external_id", sa.String(128), nullable=False),
        sa.Column("source_revision", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("snapshot_payload", JSON, nullable=False),
        _author(),
        _created(),
        sa.UniqueConstraint("external_id", "source_revision", name="uq_bank_source_revision"),
        sa.CheckConstraint("source_revision >= 1", name="ck_bank_source_revision"),
    )
    op.create_table(
        "question_bank_assets",
        _id(),
        sa.Column("external_id", sa.String(128), nullable=False),
        sa.Column("source_revision", sa.Integer(), nullable=False),
        sa.Column(
            "media_asset_id",
            UUID,
            sa.ForeignKey("media_assets.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        _created(),
        sa.UniqueConstraint("external_id", "source_revision", name="uq_bank_asset_revision"),
        sa.CheckConstraint("source_revision >= 1", name="ck_bank_asset_revision"),
    )
    op.create_table(
        "stimulus_versions",
        _id(),
        sa.Column(
            "stimulus_id", UUID, sa.ForeignKey("stimuli.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot_payload", JSON, nullable=False),
        _author(),
        _created(),
        sa.UniqueConstraint("stimulus_id", "version", name="uq_stimulus_version"),
        sa.UniqueConstraint("stimulus_id", "id", name="uq_stimulus_version_identity"),
        sa.CheckConstraint("version >= 1", name="ck_stimulus_version_positive"),
    )
    op.create_table(
        "question_groups",
        _id(),
        sa.Column("external_id", sa.String(128), unique=True, nullable=True),
        sa.Column("source_revision", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("instruction", sa.Text(), nullable=True),
        sa.Column("modality", sa.String(30), nullable=False),
        sa.Column(
            "task_type_id", UUID, sa.ForeignKey("task_types.id", ondelete="RESTRICT"), nullable=True
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("assembly_policy", sa.String(30), nullable=False),
        sa.Column("classification", JSON, nullable=False),
        sa.Column("presentation", JSON, nullable=False),
        sa.Column("source_metadata", JSON, nullable=False),
        _created(),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name="ck_question_group_version_positive"),
        sa.CheckConstraint(
            "modality IN ('reading','listening','writing','speaking')",
            name="ck_question_group_modality",
        ),
        sa.CheckConstraint(
            "assembly_policy IN ('KEEP_TOGETHER','MAY_SPLIT','UNKNOWN')",
            name="ck_question_group_assembly",
        ),
    )
    op.create_table(
        "question_group_stimuli",
        _id(),
        sa.Column(
            "group_id",
            UUID,
            sa.ForeignKey("question_groups.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("stimulus_id", UUID, nullable=False),
        sa.Column("stimulus_version_id", UUID, nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("display_label", sa.String(255), nullable=True),
        sa.UniqueConstraint("group_id", "position", name="uq_group_stimulus_position"),
        sa.UniqueConstraint("group_id", "stimulus_id", name="uq_group_stimulus_member"),
        sa.ForeignKeyConstraint(
            ["stimulus_id", "stimulus_version_id"],
            ["stimulus_versions.stimulus_id", "stimulus_versions.id"],
            ondelete="RESTRICT",
            name="fk_group_stimulus_version_identity",
        ),
        sa.CheckConstraint("position >= 0", name="ck_group_stimulus_position"),
    )
    op.create_table(
        "question_group_questions",
        _id(),
        sa.Column(
            "group_id",
            UUID,
            sa.ForeignKey("question_groups.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("question_id", UUID, nullable=False),
        sa.Column("question_version_id", UUID, nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.UniqueConstraint("group_id", "position", name="uq_group_question_position"),
        sa.UniqueConstraint("group_id", "question_id", name="uq_group_question_member"),
        sa.ForeignKeyConstraint(
            ["question_id", "question_version_id"],
            ["question_versions.question_id", "question_versions.id"],
            ondelete="RESTRICT",
            name="fk_group_question_version_identity",
        ),
        sa.CheckConstraint("position >= 0", name="ck_group_question_position"),
    )
    op.create_table(
        "question_group_versions",
        _id(),
        sa.Column(
            "group_id",
            UUID,
            sa.ForeignKey("question_groups.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot_payload", JSON, nullable=False),
        _author(),
        _created(),
        sa.UniqueConstraint("group_id", "version", name="uq_question_group_version"),
        sa.CheckConstraint("version >= 1", name="ck_question_group_snapshot_version"),
    )
    indexed = {
        "question_bank_sources": ["external_id"],
        "question_bank_assets": ["external_id"],
        "stimulus_versions": ["stimulus_id"],
        "question_groups": [],
        "question_group_stimuli": ["group_id"],
        "question_group_questions": ["group_id"],
        "question_group_versions": ["group_id"],
    }
    for table, columns in indexed.items():
        op.create_index(f"ix_{table}_id", table, ["id"])
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column])

    # Preserve every existing stimulus as version 1; no questions/attempts are rewritten.
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""
            INSERT INTO stimulus_versions (id, stimulus_id, version, snapshot_payload, created_at)
            SELECT gen_random_uuid(), id, 1, jsonb_build_object(
                'id', id::text, 'version', 1, 'title', title, 'modality', modality,
                'content_text', content_text, 'text_format', text_format, 'word_count', word_count,
                'register', register, 'media_url', media_url, 'source_citation', source_citation,
                'content_hash', content_hash, 'external_id', NULL, 'source_revision', NULL,
                'content_type', NULL, 'content_blocks', NULL, 'student_presentation', NULL,
                'source_metadata', NULL, 'provenance_payload', NULL
            ), created_at FROM stimuli
        """)
        op.execute("""
            CREATE FUNCTION reject_bank_snapshot_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'UPDATE'
                   AND (to_jsonb(NEW) - 'created_by_user_id') = (to_jsonb(OLD) - 'created_by_user_id')
                   AND to_jsonb(NEW)->'created_by_user_id' = 'null'::jsonb THEN
                    RETURN NEW;
                END IF;
                RAISE EXCEPTION 'Question bank snapshots are append-only';
            END; $$
        """)
        for table in SNAPSHOTS:
            op.execute(
                f"CREATE TRIGGER immutable_{table} BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION reject_bank_snapshot_mutation()"
            )
    else:
        op.execute("""
            INSERT INTO stimulus_versions (id, stimulus_id, version, snapshot_payload, created_at)
            SELECT lower(hex(randomblob(16))), id, 1, json_object(
                'id', id, 'version', 1, 'title', title, 'modality', modality,
                'content_text', content_text, 'text_format', text_format, 'word_count', word_count,
                'register', register, 'media_url', media_url, 'source_citation', source_citation,
                'content_hash', content_hash, 'external_id', NULL, 'source_revision', NULL,
                'content_type', NULL, 'content_blocks', NULL, 'student_presentation', NULL,
                'source_metadata', NULL, 'provenance_payload', NULL
            ), created_at FROM stimuli
        """)
        for table in SNAPSHOTS:
            for action in ("UPDATE", "DELETE"):
                columns = {
                    "stimulus_versions": (
                        "id",
                        "stimulus_id",
                        "version",
                        "snapshot_payload",
                        "created_at",
                    ),
                    "question_group_versions": (
                        "id",
                        "group_id",
                        "version",
                        "snapshot_payload",
                        "created_at",
                    ),
                    "question_bank_sources": (
                        "id",
                        "external_id",
                        "source_revision",
                        "title",
                        "snapshot_payload",
                        "created_at",
                    ),
                }.get(table)
                # Account deletion may unlink attribution without rewriting frozen content.
                guard = ""
                if action == "UPDATE" and columns:
                    same = " AND ".join(f"NEW.{column} IS OLD.{column}" for column in columns)
                    guard = f" WHEN NOT (NEW.created_by_user_id IS NULL AND {same})"
                op.execute(
                    f"CREATE TRIGGER immutable_{table}_{action.lower()} BEFORE {action} ON {table}{guard} BEGIN SELECT RAISE(ABORT, 'Question bank snapshots are append-only'); END"
                )


def downgrade():
    postgres = op.get_bind().dialect.name == "postgresql"
    for table in SNAPSHOTS:
        if postgres:
            op.execute(f"DROP TRIGGER IF EXISTS immutable_{table} ON {table}")
        else:
            for action in ("update", "delete"):
                op.execute(f"DROP TRIGGER IF EXISTS immutable_{table}_{action}")
    if postgres:
        op.execute("DROP FUNCTION IF EXISTS reject_bank_snapshot_mutation()")
    for table in (
        "question_group_versions",
        "question_group_questions",
        "question_group_stimuli",
        "question_groups",
        "stimulus_versions",
        "question_bank_assets",
        "question_bank_sources",
    ):
        op.drop_table(table)
    op.drop_index("uq_question_version_identity", table_name="question_versions")
    for column in (
        "provenance_payload",
        "source_metadata",
        "student_presentation",
        "content_blocks",
        "content_type",
        "version",
    ):
        op.drop_column("stimuli", column)
    op.drop_column("questions", "bank_payload")
    for table in ("questions", "stimuli"):
        op.drop_index(f"uq_{table}_external_id", table_name=table)
        op.drop_column(table, "source_revision")
        op.drop_column(table, "external_id")
