"""Publish the one-time AI urgency pack and store usage against paid order items."""

import uuid

import sqlalchemy as sa

from alembic import op

revision = "0059_learning_urgency_pack"
down_revision = "0058_learning_plan_catalog"
branch_labels = None
depends_on = None

PRODUCT_ID = uuid.UUID("49a8f546-96dd-4516-8e0a-a2f695fb4d87")
PRICE_ID = uuid.UUID("7c32e3ad-84cd-48a8-98bc-efc4983cc04a")
products = sa.table(
    "products",
    sa.column("id", sa.Uuid()),
    sa.column("sku", sa.String()),
    sa.column("name", sa.String()),
    sa.column("description", sa.Text()),
    sa.column("product_type", sa.String()),
    sa.column("is_active", sa.Boolean()),
)
prices = sa.table(
    "product_prices",
    sa.column("id", sa.Uuid()),
    sa.column("product_id", sa.Uuid()),
    sa.column("amount_cents", sa.Integer()),
    sa.column("currency", sa.String()),
    sa.column("billing_interval", sa.String()),
    sa.column("is_active", sa.Boolean()),
)


def upgrade() -> None:
    op.create_table(
        "learning_pack_allocations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "usage_id",
            sa.Uuid(),
            sa.ForeignKey("learning_usage.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "order_item_id",
            sa.Uuid(),
            sa.ForeignKey("order_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.UniqueConstraint(
            "usage_id", "order_item_id", "generation", name="uq_learning_pack_allocation"
        ),
        sa.CheckConstraint("units >= 0", name="ck_learning_pack_units_nonnegative"),
    )
    op.create_index(
        "ix_learning_pack_allocations_order_item_id", "learning_pack_allocations", ["order_item_id"]
    )
    op.execute("ALTER TABLE learning_pack_allocations ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON TABLE learning_pack_allocations FROM PUBLIC")
    op.execute(
        sa.text("""
        INSERT INTO products (id, sku, name, description, product_type, is_active)
        VALUES (:id, 'tef-pack-urgence-ia', 'Pack Urgence IA',
                '45 minutes de conversation IA et 10 corrections écrites IA.',
                'ONE_TIME', true)
        ON CONFLICT (id) DO UPDATE SET is_active = true
    """).bindparams(id=PRODUCT_ID)
    )
    op.execute(
        sa.text("""
        INSERT INTO product_prices (id, product_id, amount_cents, currency, billing_interval, is_active)
        VALUES (:id, :product_id, 1200, 'EUR', 'ONE_TIME', true)
        ON CONFLICT (id) DO UPDATE SET is_active = true
    """).bindparams(id=PRICE_ID, product_id=PRODUCT_ID)
    )


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM learning_pack_allocations)
               OR EXISTS (
                   SELECT 1 FROM order_items JOIN orders ON orders.id = order_items.order_id
                   JOIN products ON products.id = order_items.product_id
                   WHERE products.sku = 'tef-pack-urgence-ia'
                     AND orders.status IN ('PAID', 'PARTIALLY_REFUNDED')
               ) THEN
                RAISE EXCEPTION 'Cannot remove the AI urgency pack while paid balances or usage exist';
            END IF;
        END $$;
    """)
    op.execute(prices.update().where(prices.c.id == PRICE_ID).values(is_active=False))
    op.execute(products.update().where(products.c.id == PRODUCT_ID).values(is_active=False))
    op.drop_table("learning_pack_allocations")
