"""Rebuildable learning history and durable private-file removal queue."""

import sqlalchemy as sa

from alembic import op

revision = "0068_learning_profile"
down_revision = "0067_speaking_incidents"
branch_labels = None
depends_on = None


def col(name, datatype, **kw):
    return sa.Column(name, datatype, nullable=False, **kw)


def table(name, *fields):
    owner = (
        []
        if name == "learning_file_erasures"
        else [
            sa.Column(
                "user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
                index=True,
            )
        ]
    )
    op.create_table(
        name,
        col("id", sa.Uuid(), primary_key=True, index=True),
        col("created_at", sa.DateTime(timezone=True)),
        col("updated_at", sa.DateTime(timezone=True)),
        *owner,
        *fields,
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")


def upgrade():
    op.add_column(
        "writing_submissions", sa.Column("learning_version", sa.String(32), nullable=True)
    )

    def base():
        return [col("modality", sa.String(16)), col("code", sa.String(120)), col("data", sa.JSON())]

    table(
        "learning_observations",
        *base(),
        col("source_id", sa.Uuid()),
        col("kind", sa.String(16)),
        col("section", sa.String(30)),
        col("observed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint(
            "user_id", "source_id", "modality", "kind", "code", "section", name="uq_learning_signal"
        ),
    )
    op.create_index(
        "ix_learning_history",
        "learning_observations",
        ["user_id", "kind", "modality", "observed_at"],
    )
    table(
        "learning_difficulties",
        *base(),
        col("state", sa.String(24)),
        col("next_review_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("user_id", "modality", "code", name="uq_learning_difficulty"),
    )
    table(
        "learning_drills",
        *base(),
        col("trigger_id", sa.Uuid()),
        col("active", sa.Boolean()),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("outcome", sa.JSON()),
        sa.UniqueConstraint("user_id", "trigger_id", "code", name="uq_learning_drill"),
    )
    table(
        "learning_profile_snapshots",
        col("skills", sa.JSON()),
        sa.Column("refresh_at", sa.DateTime(timezone=True), index=True),
        sa.UniqueConstraint("user_id", name="uq_learning_snapshot_user"),
    )
    table("learning_file_erasures", col("object_key", sa.String(1024), unique=True))
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='tef_local_app' AND rolbypassrls AND has_table_privilege(oid,'public.skill_evidences','INSERT')) THEN
        GRANT SELECT,INSERT,UPDATE,DELETE ON learning_observations, learning_difficulties, learning_drills, learning_profile_snapshots, learning_file_erasures TO tef_local_app;
        END IF;
        END $$""")


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM learning_file_erasures")):
        raise RuntimeError("Drain private file deletions before downgrading.")
    op.drop_column("writing_submissions", "learning_version")
    for name in (
        "learning_profile_snapshots",
        "learning_file_erasures",
        "learning_drills",
        "learning_difficulties",
        "learning_observations",
    ):
        op.drop_table(name)
