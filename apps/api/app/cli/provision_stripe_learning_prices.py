"""Provision the three EUR monthly learning prices for the configured Stripe account.

Run after applying Alembic migrations. Stripe IDs are stored in the local billing catalog.
"""

import argparse
import asyncio

import stripe
from sqlalchemy import select

from app.core.config import settings
from app.core.database import async_session_factory
from app.modules.billing.enums import BillingInterval
from app.modules.billing.learning_catalog import LEARNING_PLAN_SKUS
from app.modules.billing.models import Product, ProductPrice


async def provision(live: bool) -> None:
    api_key = settings.STRIPE_SECRET_KEY
    key_mode = "live" if live else "test"
    if not api_key or not api_key.startswith((f"sk_{key_mode}_", f"rk_{key_mode}_")):
        raise SystemExit(f"Configure a Stripe {key_mode} API key before provisioning prices.")

    client = stripe.StripeClient(api_key)
    async with async_session_factory() as db:
        rows = (
            await db.execute(
                select(Product, ProductPrice)
                .join(ProductPrice)
                .where(
                    Product.sku.in_(LEARNING_PLAN_SKUS),
                    Product.is_active.is_(True),
                    ProductPrice.currency == "EUR",
                    ProductPrice.billing_interval == BillingInterval.MONTHLY,
                    ProductPrice.is_active.is_(True),
                )
                .with_for_update(of=ProductPrice)
            )
        ).all()
        if len(rows) != len(LEARNING_PLAN_SKUS) or {p.sku for p, _ in rows} != set(
            LEARNING_PLAN_SKUS
        ):
            raise SystemExit("Expected one active monthly EUR price for each learning plan.")

        for product, price in rows:
            lookup_key = f"{product.sku}-eur-month-{price.amount_cents}"
            matches = await client.v1.prices.list_async({"lookup_keys": [lookup_key], "limit": 2})
            if len(matches.data) > 1:
                raise SystemExit(f"Multiple Stripe prices match {lookup_key}.")
            if matches.data:
                remote = matches.data[0]
            else:
                remote = await client.v1.prices.create_async(
                    {
                        "lookup_key": lookup_key,
                        "currency": "eur",
                        "unit_amount": price.amount_cents,
                        "recurring": {"interval": "month"},
                        "product_data": {
                            "name": product.name,
                            "metadata": {"tef_sku": product.sku},
                        },
                    },
                    options={"idempotency_key": lookup_key},
                )
            if (
                not remote.active
                or remote.currency != "eur"
                or remote.unit_amount != price.amount_cents
                or remote.recurring is None
                or remote.recurring.interval != "month"
                or remote.recurring.interval_count != 1
                or remote.livemode != live
            ):
                raise SystemExit(f"Stripe returned an incompatible price for {product.sku}.")
            price.provider_price_id = remote.id
        await db.commit()
    print(f"Configured {len(rows)} Stripe monthly EUR prices in {key_mode} mode.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Provision prices in the live account.")
    asyncio.run(provision(parser.parse_args().live))
