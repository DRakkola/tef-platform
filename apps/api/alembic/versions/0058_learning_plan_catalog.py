"""Add the monthly TEF learning plans."""

import uuid

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from alembic import op

revision = "0058_learning_plan_catalog"
down_revision = "0057_listening_job_cancelled"
branch_labels = None
depends_on = None

NAMESPACE = uuid.UUID("17c69200-a4e9-4cbf-8109-8b047f207fe3")
PLANS = (
    ("tef-essentiel", "Essentiel", 1900, 3, 5, 30),
    ("tef-intensif", "Intensif", 3900, 10, 20, 90),
    ("tef-vip-examen", "VIP Examen", 6900, None, 45, 200),
)


def identifier(key: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, key)


def upgrade() -> None:
    products = sa.table(
        "products",
        sa.column("id", sa.Uuid()),
        sa.column("sku", sa.String()),
        sa.column("is_active", sa.Boolean()),
        sa.column("name", sa.String()),
        sa.column("product_type", sa.String()),
        sa.column("metadata", sa.JSON()),
    )
    prices = sa.table(
        "product_prices",
        sa.column("id", sa.Uuid()),
        sa.column("product_id", sa.Uuid()),
        sa.column("currency", sa.String()),
        sa.column("amount_cents", sa.Integer()),
        sa.column("billing_interval", sa.String()),
    )
    entitlements = sa.table(
        "product_entitlements",
        sa.column("id", sa.Uuid()),
        sa.column("product_id", sa.Uuid()),
        sa.column("feature_key", sa.String()),
        sa.column("entitlement_type", sa.String()),
        sa.column("limit_units", sa.Integer()),
        sa.column("is_unlimited", sa.Boolean()),
    )
    # The initial data migration stored enum values. SQLAlchemy reads enum member names.
    for table, field, valid in (
        (
            products,
            products.c.product_type,
            (
                "subscription",
                "one_time",
                "credit_pack",
                "teacher_lesson",
                "writing_correction",
                "ai_usage",
            ),
        ),
        (prices, prices.c.billing_interval, ("monthly", "annual", "one_time")),
    ):
        op.execute(table.update().where(field.in_(valid)).values({field: sa.func.upper(field)}))

    for sku, name, cents, mocks, writing, oral_minutes in PLANS:
        product_id = identifier(sku)
        op.execute(
            insert(products)
            .values(
                id=product_id,
                sku=sku,
                name=name,
                product_type="SUBSCRIPTION",
                metadata=sa.text("""'{"learning_package": true}'"""),
                is_active=True,
            )
            .on_conflict_do_update(index_elements=["id"], set_={"is_active": True})
        )
        op.execute(
            insert(prices)
            .values(
                id=identifier(f"{sku}:EUR"),
                product_id=product_id,
                amount_cents=cents,
                currency="EUR",
                billing_interval="MONTHLY",
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )
        op.execute(
            insert(entitlements)
            .values(
                [
                    {
                        "id": identifier(f"{sku}:{feature}"),
                        "product_id": product_id,
                        "feature_key": feature,
                        "entitlement_type": "quota",
                        "limit_units": limit or 0,
                        "is_unlimited": limit is None,
                    }
                    for feature, limit in (
                        ("exercises", None),
                        ("mock_tests", mocks),
                        ("ai_writing", writing),
                        ("ai_oral_practice", oral_minutes * 60),
                    )
                ]
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )


def downgrade() -> None:
    # Keep rows referenced by purchase history. Disable catalog visibility instead.
    products = sa.table(
        "products", sa.column("sku", sa.String()), sa.column("is_active", sa.Boolean())
    )
    op.execute(
        products.update()
        .where(products.c.sku.in_([plan[0] for plan in PLANS]))
        .values(is_active=False)
    )
