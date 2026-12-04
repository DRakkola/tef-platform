"""Regression checks for recurring Euro checkout and standalone oral quotas."""

import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.exceptions import AppException
from app.integrations.payments.base import CheckoutSessionResult, SubscriptionResult
from app.integrations.payments.stripe_adapter import StripePaymentProvider
from app.modules.billing.enums import BillingInterval, ProductType, SubscriptionStatus
from app.modules.billing.learning_access import ORAL_PRACTICE, LearningAccess, utc
from app.modules.billing.models import Product, ProductEntitlement, ProductPrice, Subscription
from app.modules.billing.service import BillingService
from tests.test_assessment_management import auth


async def create_plan(db, sku="tef-essentiel", name="Essentiel"):
    product = Product(sku=sku, name=name, product_type=ProductType.SUBSCRIPTION)
    db.add(product)
    await db.flush()
    price = ProductPrice(
        product_id=product.id,
        currency="EUR",
        amount_cents=1900,
        billing_interval=BillingInterval.MONTHLY,
        provider_price_id="price_essentiel_unit",
    )
    db.add_all(
        [
            price,
            ProductEntitlement(product_id=product.id, feature_key="mock_tests", limit_units=3),
            ProductEntitlement(product_id=product.id, feature_key="ai_writing", limit_units=5),
            ProductEntitlement(product_id=product.id, feature_key=ORAL_PRACTICE, limit_units=1800),
        ]
    )
    await db.commit()
    return price


def configure_rollout(monkeypatch):
    monkeypatch.setattr(settings, "LEARNING_PAID_PACKAGES_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-ai")
    monkeypatch.setattr(settings, "AI_WRITING_ENABLED", True)
    monkeypatch.setattr(settings, "AI_SPEAKING_ENABLED", True)


@pytest.mark.asyncio
async def test_standalone_oral_meter_counts_only_connected_time(
    db_session, test_student, monkeypatch
):
    configure_rollout(monkeypatch)
    assert (await LearningAccess.decision(db_session, test_student, "exercises"))["remaining"] == 15
    assert (await LearningAccess.decision(db_session, test_student, "mock_tests"))[
        "reset_at"
    ] is None
    session = uuid.uuid4()
    reserved = await LearningAccess.reserve_oral_connection(
        db_session, test_student, session, "first", 1500
    )
    assert reserved == 180
    with pytest.raises(AppException) as blocked:
        await LearningAccess.reserve_oral_connection(
            db_session, test_student, session, "parallel", 80
        )
    assert blocked.value.code == "ORAL_ALREADY_ACTIVE"
    await LearningAccess.settle_oral_connection(db_session, test_student.id, "first", 45)
    await LearningAccess.settle_oral_connection(db_session, test_student.id, "first", 100)
    assert (await LearningAccess.decision(db_session, test_student, ORAL_PRACTICE))[
        "remaining"
    ] == 135
    assert (await LearningAccess.decision(db_session, test_student, "ai_speaking"))[
        "remaining"
    ] == 1


@pytest.mark.asyncio
async def test_eur_checkout_uses_stripe_price_and_invoice_refreshes_allowances(
    client, db_session, test_student, monkeypatch
):
    configure_rollout(monkeypatch)
    monkeypatch.setattr(settings, "PAYMENT_PROVIDER", "stripe")
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_unit")
    secret = "whsec_unit"
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", secret)
    price = await create_plan(db_session)
    adapter = StripePaymentProvider("sk_test_unit", secret)
    checkout = CheckoutSessionResult(
        session_id="cs_unit",
        checkout_url="https://checkout.stripe.com/unit",
        provider="stripe",
        status="open",
        amount_total=1900,
        currency="eur",
    )
    create_session = AsyncMock(return_value=checkout)
    get_subscription = AsyncMock()
    monkeypatch.setattr(adapter, "create_checkout_session", create_session)
    monkeypatch.setattr(adapter, "get_subscription", get_subscription)
    monkeypatch.setattr("app.modules.billing.service.get_payment_provider", lambda: adapter)

    response = await client.get("/api/v1/learning/packages")
    assert response.status_code == 200, response.text
    assert [plan["eur_cents"] for plan in response.json()["plans"]] == [1900, 3900, 6900]
    assert response.json()["plans"][0]["checkout_price_id"] == str(price.id)
    response = await client.post(
        "/api/v1/billing/checkout", headers=auth(test_student), json={"price_id": str(price.id)}
    )
    assert response.status_code == 201, response.text
    assert create_session.await_args.args[0].provider_price_id == price.provider_price_id
    assert create_session.await_args.args[0].currency == "EUR"
    await db_session.commit()
    order_id = response.json()["order_id"]

    async def send(event_type, data, event_id):
        now = int(datetime.now(UTC).timestamp())
        raw = json.dumps(
            {
                "object": "event",
                "created": now,
                "id": event_id,
                "type": event_type,
                "data": {"object": data},
            }
        ).encode()
        signature = hmac.new(secret.encode(), f"{now}.".encode() + raw, hashlib.sha256).hexdigest()
        return await BillingService.process_webhook(
            db_session, "stripe", raw, f"t={now},v1={signature}"
        )

    today = datetime.now(UTC)
    start, end = today - timedelta(days=30), today - timedelta(seconds=1)
    get_subscription.return_value = SubscriptionResult(
        "sub_unit", "cus_unit", "active", start, end, False
    )
    data = {
        "id": "cs_unit",
        "payment_status": "unpaid",
        "amount_total": 1900,
        "currency": "eur",
        "subscription": "sub_unit",
        "metadata": {"order_id": order_id},
    }
    await send("checkout.session.completed", data, "evt_unpaid")
    assert await db_session.scalar(select(Subscription.id)) is None
    data["payment_status"] = "paid"
    await send("checkout.session.async_payment_succeeded", data, "evt_paid")
    assert (await send("checkout.session.async_payment_succeeded", data, "evt_paid"))[
        "status"
    ] == "duplicate_ignored"

    active_start, active_end = end, today + timedelta(days=31)
    get_subscription.return_value = SubscriptionResult(
        "sub_unit", "cus_unit", "active", active_start, active_end, False
    )
    invoice = {"parent": {"subscription_details": {"subscription": "sub_unit"}}}
    await send("invoice.paid", invoice, "evt_renewal")
    subscription = await db_session.scalar(select(Subscription))
    assert utc(subscription.current_period_end) == active_end
    assert (await LearningAccess.decision(db_session, test_student, "mock_tests"))["remaining"] == 3
    assert (await LearningAccess.decision(db_session, test_student, "ai_writing"))["remaining"] == 5
    assert (await LearningAccess.decision(db_session, test_student, ORAL_PRACTICE))[
        "remaining"
    ] == 1800

    get_subscription.return_value = SubscriptionResult(
        "sub_unit", "cus_unit", "past_due", active_start, active_end, False
    )
    await send("invoice.payment_failed", invoice, "evt_failed")
    assert subscription.status == SubscriptionStatus.PAST_DUE
    assert (await LearningAccess.decision(db_session, test_student, ORAL_PRACTICE))[
        "remaining"
    ] == 180
