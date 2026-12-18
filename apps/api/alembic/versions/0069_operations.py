"""Release policy, provider measurements and expense register."""

import sqlalchemy as sa

from alembic import op

revision = "0069_operations"
down_revision = "0068_learning_profile"
branch_labels = depends_on = None
payments = ("orders", "subscriptions", "billing_ledger_entries", "payment_webhook_events")


def field(name, datatype, **kwargs):
    return sa.Column(name, datatype, nullable=False, **kwargs)


def timestamps():
    return [
        field("id", sa.Uuid(), primary_key=True, index=True),
        field("created_at", sa.DateTime(timezone=True)),
        field("updated_at", sa.DateTime(timezone=True)),
    ]


def upgrade():
    for name in payments:
        op.add_column(name, field("payment_environment", sa.String(16), server_default="unknown"))
    op.create_table(
        "platform_controls",
        field("key", sa.String(120), primary_key=True),
        field("value", sa.JSON()),
    )
    op.create_table(
        "provider_attempts",
        *timestamps(),
        sa.Column("actor_id", sa.Uuid(), index=True),
        field("category", sa.String(24), index=True),
        field("operation", sa.String(120), index=True),
        field("feature", sa.String(64), index=True),
        field("model", sa.String(128)),
        field("plan", sa.String(64), index=True),
        field("stage", sa.String(32)),
        field("environment", sa.String(16)),
        field("performed_at", sa.DateTime(timezone=True), index=True),
    )
    op.create_table(
        "provider_receipts",
        field("attempt_id", sa.Uuid(), primary_key=True),
        field("outcome", sa.String(24)),
        field("latency_ms", sa.Integer()),
        field("tokens", sa.JSON()),
        field("prices", sa.JSON()),
        sa.Column("usd", sa.Numeric(24, 12)),
        sa.Column("audio_seconds", sa.Float()),
    )
    op.create_table(
        "operating_entries",
        *timestamps(),
        field("reference", sa.String(160), unique=True),
        field("kind", sa.String(24), index=True),
        field("label", sa.String(120)),
        field("day", sa.Date(), index=True),
        sa.Column("through", sa.Date()),
        field("currency", sa.String(3)),
        field("amount", sa.Numeric(24, 9)),
        field("rate", sa.Numeric(20, 9)),
        field("source", sa.String(24)),
    )
    if op.get_bind().dialect.name == "postgresql":
        for name in (
            "platform_controls",
            "provider_attempts",
            "provider_receipts",
            "operating_entries",
        ):
            op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
        op.execute("""
          DO $access$
          BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='tef_local_app' AND rolbypassrls
              AND has_table_privilege(oid,'public.learning_usage','SELECT')) THEN
              GRANT SELECT, INSERT ON provider_attempts, provider_receipts TO tef_local_app;
              GRANT SELECT, INSERT, UPDATE ON operating_entries TO tef_local_app;
              GRANT SELECT, INSERT, UPDATE, DELETE ON platform_controls TO tef_local_app;
            END IF;
          END $access$;
        """)
        op.execute(
            """INSERT INTO platform_controls(key,value) VALUES ('release', json_build_object('stage','closed_alpha','live',false,'started',now(),'targets',json_build_object('closed_alpha',25,'invited_beta',60,'paid_launch',null),'paused',json_build_array()))"""
        )


def downgrade():
    for name in (
        "operating_entries",
        "provider_receipts",
        "provider_attempts",
        "platform_controls",
    ):
        op.drop_table(name)
    for name in payments:
        op.drop_column(name, "payment_environment")
