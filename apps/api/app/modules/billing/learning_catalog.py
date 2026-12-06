"""Public availability and price display for the TEF learning catalog."""

from app.core.config import settings
from app.integrations.payments.factory import configured_stripe_key

VIP_PLAN_SKU = "tef-vip-examen"
LEARNING_PLAN_SKUS = ("tef-essentiel", "tef-intensif", VIP_PLAN_SKU)
RETIRED_PRODUCT_SKUS = (
    "tef-premium",
    "credit-pack-small",
    "credit-pack-medium",
    "credit-pack-large",
)
PREP_SKUS = ("prep", "tef-prep", "prep_monthly", "prep-monthly")
URGENCY_PACK_SKU = "tef-pack-urgence-ia"
URGENCY_PACK_CENTS = 1200
URGENCY_PACK_ORAL_SECONDS = 45 * 60
URGENCY_PACK_WRITING = 10

# Fixed local offers. Stripe Checkout is only enabled for EUR.
TND_MONTHLY = dict(zip(LEARNING_PLAN_SKUS, (45, 85, 145), strict=True))
EUR_MONTHLY = dict(zip(LEARNING_PLAN_SKUS, (1900, 3900, 6900), strict=True))


def learning_ai_available() -> bool:
    return bool(
        settings.GEMINI_API_KEY and settings.AI_WRITING_ENABLED and settings.AI_SPEAKING_ENABLED
    )


def stripe_available() -> bool:
    return bool(
        settings.PAYMENT_PROVIDER == "stripe"
        and configured_stripe_key()
        and settings.STRIPE_WEBHOOK_SECRET
    )


def learning_stripe_price_id(sku: str, catalog_price_id: str | None) -> str | None:
    return settings.STRIPE_LEARNING_PRICE_IDS.get(sku) or catalog_price_id
