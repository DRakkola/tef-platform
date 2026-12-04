"""Factory and dependency injection for payment and payout providers."""

from functools import lru_cache

from app.core.config import settings
from app.integrations.payments.base import PaymentProvider, PayoutProvider
from app.integrations.payments.mock_adapter import MockPaymentProvider
from app.integrations.payments.stripe_adapter import StripePaymentProvider


class MockPayoutProvider(PayoutProvider):
    """In-memory placeholder payout provider for teacher earnings."""

    async def create_payout_recipient(self, teacher_id, email, details):
        return {"recipient_id": f"rec_mock_{str(teacher_id)[:8]}", "status": "active"}

    async def retrieve_recipient(self, recipient_id):
        return {"recipient_id": recipient_id, "status": "active"}

    async def create_payout(self, recipient_id, amount_cents, currency, reference):
        return {
            "payout_id": f"po_mock_{reference}",
            "amount_cents": amount_cents,
            "currency": currency,
            "status": "pending",
        }

    async def get_payout_status(self, payout_id):
        return {"payout_id": payout_id, "status": "paid"}


_mock_payment_provider: MockPaymentProvider | None = None


def get_mock_payment_provider() -> MockPaymentProvider:
    """Return a singleton mock provider instance for testing inspection."""
    global _mock_payment_provider
    if _mock_payment_provider is None:
        _mock_payment_provider = MockPaymentProvider()
    return _mock_payment_provider


def configured_stripe_key() -> str | None:
    key = settings.STRIPE_SECRET_KEY
    if settings.STRIPE_TEST_MODE_ONLY and key and not key.startswith(("sk_test_", "rk_test_")):
        return None
    return key


def get_payment_provider() -> PaymentProvider:
    """Resolve active payment provider based on configuration.

    A Stripe environment requires both a suitable API key and webhook signing secret.
    The mock provider remains available for explicitly non-Stripe environments.
    """
    if settings.PAYMENT_PROVIDER == "stripe":
        key = configured_stripe_key()
        if not key or not settings.STRIPE_WEBHOOK_SECRET:
            from app.core.exceptions import AppException

            raise AppException(
                "Le paiement est temporairement indisponible.", "PAYMENT_UNAVAILABLE", 503
            )
        return StripePaymentProvider(
            api_key=key,
            webhook_secret=settings.STRIPE_WEBHOOK_SECRET,
        )
    return get_mock_payment_provider()


@lru_cache
def get_payout_provider() -> PayoutProvider:
    """Resolve active payout provider for teacher marketplace."""
    return MockPayoutProvider()
