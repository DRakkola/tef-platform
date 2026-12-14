"""Separate retention for oral case evidence. Progress lives in evaluation snapshots."""

import sqlalchemy as sa

from alembic import op

revision = "0067_speaking_incidents"
down_revision = "0066_speaking_studio"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "speaking_incidents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("speaking_sessions.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("category", sa.String(30), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("strike", sa.Integer(), nullable=False),
        sa.Column("excerpt", sa.String(180)),
        sa.Column("reviews", sa.JSON(), nullable=False),
    )
    op.create_index("ix_speaking_incidents_created", "speaking_incidents", ["created_at"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE speaking_incidents ENABLE ROW LEVEL SECURITY")
        op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='tef_local_app' AND rolbypassrls AND has_table_privilege(oid,'public.speaking_exams','INSERT')) THEN
        GRANT SELECT,INSERT,UPDATE,DELETE ON speaking_incidents TO tef_local_app;
        END IF; END $$""")
    # Never copy unredacted legacy text. Transfer only real, still-retained event metadata.
    import datetime as dt
    import uuid

    conn = op.get_bind()
    old = sa.table(
        "speaking_revisions",
        sa.column("id", sa.Uuid()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("kind", sa.String()),
        sa.column("data", sa.JSON()),
    )
    events = sa.table(
        "speaking_incidents",
        sa.column("id", sa.Uuid()),
        sa.column("session_id", sa.Uuid()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
        sa.column("category"),
        sa.column("title"),
        sa.column("strike", sa.Integer()),
        sa.column("reviews", sa.JSON()),
    )
    sessions = sa.table("speaking_sessions", sa.column("id", sa.Uuid()))
    if not op.get_context().as_sql:
        for row in conn.execute(
            sa.select(old).where(
                old.c.kind == "incident",
                old.c.created_at > dt.datetime.now(dt.UTC) - dt.timedelta(days=90),
            )
        ):
            session = uuid.UUID(row.data["session"])
            if conn.scalar(sa.select(sessions.c.id).where(sessions.c.id == session)):
                conn.execute(
                    events.insert().values(
                        id=row.id,
                        session_id=session,
                        created_at=row.created_at,
                        updated_at=row.created_at,
                        category="legacy",
                        title=row.data["title"][:200],
                        strike=row.data["count"],
                        reviews=[],
                    )
                )
        conn.execute(old.delete().where(old.c.kind == "incident"))


def downgrade():
    op.drop_table("speaking_incidents")
