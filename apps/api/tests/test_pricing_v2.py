"""Regression checks for recurring Euro checkout and standalone oral quotas."""

import hashlib
import hmac
import json
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
import stripe
from sqlalchemy import select

from app.core.config import settings
from app.core.exceptions import AppException
from app.integrations.payments.base import (
    CheckoutSessionParams,
    CheckoutSessionResult,
    SubscriptionResult,
)
from app.integrations.payments.stripe_adapter import StripePaymentProvider
from app.modules.billing.enums import BillingInterval, OrderStatus, ProductType, SubscriptionStatus
from app.modules.billing.learning_access import ORAL_PRACTICE, LearningAccess, utc
from app.modules.billing.learning_catalog import URGENCY_PACK_SKU
from app.modules.billing.models import (
    Order,
    PaymentWebhookEvent,
    Product,
    ProductEntitlement,
    ProductPrice,
    Subscription,
)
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
    monkeypatch.setattr(settings, "STRIPE_LEARNING_PRICE_IDS", {})
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", "offline-stub")


@pytest.mark.asyncio
@pytest.mark.parametrize("provider_status", ["open", "expired"])
async def test_subscription_checkout_resumes_or_replaces_unpaid_session(
    client, db_session, test_student, monkeypatch, provider_status
):
    configure_rollout(monkeypatch)
    monkeypatch.setattr(settings, "PAYMENT_PROVIDER", "stripe")
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_checkout_retry_unit")
    adapter = StripePaymentProvider("sk_test_checkout_retry_unit", "whsec_checkout_retry_unit")
    original = CheckoutSessionResult(
        "cs_original", "https://checkout.stripe.com/original", "stripe", "open", 1900, "eur"
    )
    replacement = replace(
        original,
        session_id="cs_replacement",
        checkout_url="https://checkout.stripe.com/replacement",
    )
    create = AsyncMock(side_effect=[original, replacement])
    retrieve = AsyncMock(return_value=original)
    expire = AsyncMock(return_value="expired")
    monkeypatch.setattr(adapter, "create_checkout_session", create)
    monkeypatch.setattr(adapter, "retrieve_checkout_session", retrieve)
    monkeypatch.setattr(adapter, "expire_checkout_session", expire)
    monkeypatch.setattr("app.modules.billing.service.get_payment_provider", lambda: adapter)
    initial_price = await create_plan(db_session)
    new_price = await create_plan(db_session, "tef-intensif", "Intensif")
    headers = auth(test_student)
    path = "/api/v1/billing/checkout"

    first = await client.post(path, headers=headers, json={"price_id": str(initial_price.id)})
    assert first.status_code == 201, first.text
    resumed = await client.post(path, headers=headers, json={"price_id": str(initial_price.id)})
    assert resumed.status_code == 201, resumed.text
    assert resumed.json() == first.json()
    create.assert_awaited_once()
    expire.assert_not_awaited()

    retrieve.return_value = replace(original, status=provider_status)
    switched = await client.post(path, headers=headers, json={"price_id": str(new_price.id)})
    assert switched.status_code == 201, switched.text
    assert switched.json()["session_id"] == replacement.session_id
    assert create.await_args.args[0].price_id == new_price.id
    assert create.await_count == 2
    if provider_status == "open":
        expire.assert_awaited_once_with(original.session_id)
    else:
        expire.assert_not_awaited()
    statuses = dict(
        (await db_session.execute(select(Order.provider_order_reference, Order.status))).all()
    )
    assert statuses == {
        original.session_id: OrderStatus.CANCELLED,
        replacement.session_id: OrderStatus.PENDING,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("provider_status", ["complete", "open"])
async def test_subscription_checkout_does_not_replace_session_that_completed(
    client, db_session, test_student, monkeypatch, provider_status
):
    configure_rollout(monkeypatch)
    monkeypatch.setattr(settings, "PAYMENT_PROVIDER", "stripe")
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_checkout_unit")
    adapter = StripePaymentProvider("sk_test_checkout_unit", "whsec_checkout_unit")
    original = CheckoutSessionResult(
        "cs_original", "https://checkout.stripe.com/original", "stripe", "open", 1900, "eur"
    )
    create = AsyncMock(return_value=original)
    expire = AsyncMock(return_value="complete")
    monkeypatch.setattr(adapter, "create_checkout_session", create)
    monkeypatch.setattr(
        adapter,
        "retrieve_checkout_session",
        AsyncMock(return_value=replace(original, status=provider_status)),
    )
    monkeypatch.setattr(adapter, "expire_checkout_session", expire)
    monkeypatch.setattr("app.modules.billing.service.get_payment_provider", lambda: adapter)
    initial_price = await create_plan(db_session)
    new_price = await create_plan(db_session, "tef-intensif", "Intensif")
    headers = auth(test_student)
    path = "/api/v1/billing/checkout"

    first = await client.post(path, headers=headers, json={"price_id": str(initial_price.id)})
    assert first.status_code == 201, first.text
    blocked = await client.post(path, headers=headers, json={"price_id": str(new_price.id)})
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["error"]["code"] == "CHECKOUT_AWAITING_CONFIRMATION"
    create.assert_awaited_once()
    if provider_status == "open":
        expire.assert_awaited_once_with(original.session_id)
    else:
        expire.assert_not_awaited()
    assert (await db_session.scalars(select(Order.status))).all() == [OrderStatus.PENDING]


@pytest.mark.asyncio
async def test_urgency_pack_checkout_and_usage_lifecycle(
    client, db_session, test_student, monkeypatch
):
    configure_rollout(monkeypatch)
    monkeypatch.setattr(settings, "PAYMENT_PROVIDER", "stripe")
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", "sk_test_pack_unit")
    monkeypatch.setattr(
        settings, "STRIPE_LEARNING_PRICE_IDS", {URGENCY_PACK_SKU: "price_pack_unit"}
    )
    secret = "whsec_pack_unit"
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", secret)
    adapter = StripePaymentProvider("sk_test_pack_unit", secret)
    hosted = CheckoutSessionResult(
        session_id="cs_pack_unit",
        checkout_url="https://checkout.stripe.com/unit",
        provider="stripe",
        status="open",
        amount_total=1200,
        currency="eur",
    )
    create_session = AsyncMock(return_value=hosted)
    monkeypatch.setattr(adapter, "create_checkout_session", create_session)
    monkeypatch.setattr("app.modules.billing.service.get_payment_provider", lambda: adapter)
    pack = Product(sku=URGENCY_PACK_SKU, name="Pack Urgence IA", product_type=ProductType.ONE_TIME)
    db_session.add(pack)
    await db_session.flush()
    price = ProductPrice(
        product_id=pack.id,
        currency="EUR",
        amount_cents=1200,
        billing_interval=BillingInterval.ONE_TIME,
    )
    db_session.add(price)
    plan_price = await create_plan(db_session)
    headers = auth(test_student)
    path = "/api/v1/billing/urgency-pack"
    checkout_endpoint = "/api/v1/billing/checkout"
    payload = {"price_id": str(price.id)}
    free = await client.get(path, headers=headers)
    assert free.status_code == 200 and not free.json()["available_for_purchase"]
    blocked = await client.post(checkout_endpoint, headers=headers, json=payload)
    assert blocked.status_code == 409
    create_session.assert_not_awaited()

    now = datetime.now(UTC)
    subscription = Subscription(
        user_id=test_student.id,
        price_id=plan_price.id,
        product_id=plan_price.product_id,
        provider="stripe",
        provider_subscription_id="sub_pack_test",
        status=SubscriptionStatus.ACTIVE,
        current_period_start=now - timedelta(days=1),
        current_period_end=now + timedelta(days=29),
    )
    db_session.add(subscription)
    await db_session.commit()
    assert (await client.get(path, headers=headers)).json()["available_for_purchase"]
    assert (
        await client.post(
            checkout_endpoint, headers=headers, json={**payload, "coupon_code": "PROMO"}
        )
    ).status_code == 422
    response = await client.post(checkout_endpoint, headers=headers, json=payload)
    assert response.status_code == 201, response.text
    params = create_session.await_args.args[0]
    assert params.mode == "payment" and params.amount_cents == 1200 and params.fixed_currency
    assert params.provider_price_id == "price_pack_unit"

    async def send(event_id, status, amount=1200):
        timestamp = int(datetime.now(UTC).timestamp())
        raw = json.dumps(
            {
                "object": "event",
                "created": timestamp,
                "id": event_id,
                "type": "checkout.session.async_payment_succeeded"
                if status == "paid"
                else "checkout.session.completed",
                "data": {
                    "object": {
                        "id": hosted.session_id,
                        "payment_status": status,
                        "amount_total": amount,
                        "currency": "eur",
                        "metadata": {"order_id": response.json()["order_id"]},
                    }
                },
            }
        ).encode()
        signature = hmac.new(
            secret.encode(), f"{timestamp}.".encode() + raw, hashlib.sha256
        ).hexdigest()
        return await BillingService.process_webhook(
            db_session, "stripe", raw, f"t={timestamp},v1={signature}"
        )

    async def overview():
        result = await client.get(path, headers=headers)
        assert result.status_code == 200, result.text
        return result.json()

    await send("evt_pack_unpaid", "unpaid")
    await send("evt_pack_wrong_amount", "paid", 11)
    assert (await overview())["oral_seconds_remaining"] == 0
    await send("evt_pack_paid", "paid")
    assert (await send("evt_pack_paid", "paid"))["status"] == "duplicate_ignored"
    await send("evt_pack_another_event", "paid")
    balance = await overview()
    assert (
        balance["oral_seconds_remaining"] == 2700 and balance["writing_corrections_remaining"] == 10
    )
    assert (await client.get("/api/v1/billing/credits", headers=headers)).json()["balance"] == 0
    assert subscription.status == SubscriptionStatus.ACTIVE and utc(
        subscription.current_period_end
    ) == now + timedelta(days=29)

    for ref, seconds in (("oral-plan-first", 1500), ("oral-plan-second", 270), ("oral-mixed", 120)):
        assert (
            await LearningAccess.reserve_oral_connection(
                db_session, test_student, uuid.uuid4(), ref, seconds
            )
            == seconds
        )
        if ref == "oral-mixed":
            with pytest.raises(AppException) as denied:
                await LearningAccess.reserve_oral_connection(
                    db_session, test_student, uuid.uuid4(), "parallel", 10
                )
            assert denied.value.code == "ORAL_ALREADY_ACTIVE"
        await LearningAccess.settle_oral_connection(
            db_session, test_student.id, ref, 70 if ref == "oral-mixed" else seconds
        )
    assert (await overview())["oral_seconds_remaining"] == 2660
    assert (await LearningAccess.decision(db_session, test_student, ORAL_PRACTICE))[
        "remaining"
    ] == 0

    for index in range(5):
        await LearningAccess.consume(db_session, test_student, "ai_writing", f"writing-{index}")
    await LearningAccess.consume(
        db_session, test_student, "ai_writing", "pack-writing", reserve=True
    )
    await db_session.commit()
    assert (await overview())["writing_corrections_remaining"] == 9
    await LearningAccess.release(db_session, test_student.id, "ai_writing", "pack-writing")
    await db_session.commit()
    assert (await overview())["writing_corrections_remaining"] == 10
    await LearningAccess.consume(db_session, test_student, "ai_writing", "pack-writing")
    await db_session.commit()
    assert (await overview())["writing_corrections_remaining"] == 9

    subscription.status = SubscriptionStatus.CANCELLED
    await db_session.commit()
    paused = await overview()
    assert not paused["subscription_active"] and paused["oral_seconds_remaining"] == 2660
    assert (await LearningAccess.decision(db_session, test_student, ORAL_PRACTICE))[
        "pack_remaining"
    ] == 0
    db_session.add(
        Subscription(
            user_id=test_student.id,
            price_id=plan_price.id,
            product_id=plan_price.product_id,
            provider="stripe",
            provider_subscription_id="sub_pack_resumed",
            status=SubscriptionStatus.ACTIVE,
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
        )
    )
    await db_session.commit()
    assert (await LearningAccess.decision(db_session, test_student, ORAL_PRACTICE))[
        "pack_remaining"
    ] == 2660
    order = await db_session.get(Order, uuid.UUID(response.json()["order_id"]))
    order.status = OrderStatus.REFUNDED
    await db_session.commit()
    assert (await overview())["oral_seconds_remaining"] == 0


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
    decimal_amount = "1900.123456789012"
    invoice = {
        "id": "in_unit",
        "object": "invoice",
        "parent": {"subscription_details": {"subscription": "sub_unit"}},
        "lines": {
            "object": "list",
            "data": [
                {
                    "id": "il_unit",
                    "object": "line_item",
                    "pricing": {"unit_amount_decimal": decimal_amount},
                }
            ],
        },
    }
    assert (await send("invoice.paid", invoice, "evt_renewal"))["status"] == "processed"
    assert (await send("invoice.paid", invoice, "evt_renewal"))["status"] == "duplicate_ignored"
    receipt = await db_session.scalar(
        select(PaymentWebhookEvent).where(PaymentWebhookEvent.provider_event_id == "evt_renewal")
    )
    assert receipt is not None
    price = receipt.raw_payload["data"]["object"]["lines"]["data"][0]["pricing"]
    assert price["unit_amount_decimal"] == decimal_amount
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


@pytest.mark.asyncio
async def test_stripe_adapter_normalizes_sdk_metadata(monkeypatch):
    adapter = StripePaymentProvider("sk_test_unit", "whsec_unit")
    session = stripe.checkout.Session.construct_from(
        {
            "id": "cs_test_sdk",
            "url": "https://checkout.stripe.com/unit",
            "status": "open",
            "currency": "eur",
            "amount_total": 1900,
            "payment_intent": None,
            "subscription": None,
            "customer": None,
            "metadata": {"price_id": "catalog-price"},
        },
        None,
    )
    monkeypatch.setattr(
        adapter.client.v1.checkout.sessions, "create_async", AsyncMock(return_value=session)
    )
    monkeypatch.setattr(
        adapter.client.v1.checkout.sessions, "retrieve_async", AsyncMock(return_value=session)
    )

    created = await adapter.create_checkout_session(
        CheckoutSessionParams(
            user_id=uuid.uuid4(),
            user_email="fixture@example.com",
            product_id=uuid.uuid4(),
            price_id=uuid.uuid4(),
            product_name="Essentiel",
            amount_cents=1900,
            currency="EUR",
            mode="subscription",
            success_url="https://example.com/checkout",
            cancel_url="https://example.com/pricing",
            client_reference_id="sdk-test",
        )
    )
    assert created.metadata == {"price_id": "catalog-price"}
    assert (await adapter.retrieve_checkout_session(session.id)).metadata == created.metadata

    subscription = stripe.Subscription.construct_from(
        {
            "id": "sub_test_sdk",
            "customer": "cus_test_sdk",
            "status": "active",
            "items": {
                "data": [{"current_period_start": 1764547200, "current_period_end": 1767225600}]
            },
            "metadata": {"plan": "essentiel"},
        },
        None,
    )
    assert adapter._format_subscription(subscription).metadata == {"plan": "essentiel"}


@pytest.mark.asyncio
async def test_stripe_adapter_checks_session_after_expiry_race(monkeypatch):
    adapter = StripePaymentProvider("sk_test_checkout_unit", "whsec_checkout_unit")
    stripe_session = stripe.checkout.Session.construct_from(
        {"id": "cs_original", "status": "expired"}, None
    )
    expire = AsyncMock(return_value=stripe_session)
    retrieve = AsyncMock(
        return_value=CheckoutSessionResult("cs_original", "", "stripe", "complete", 1900, "eur")
    )
    monkeypatch.setattr(adapter.client.v1.checkout.sessions, "expire_async", expire)
    monkeypatch.setattr(adapter, "retrieve_checkout_session", retrieve)

    assert await adapter.expire_checkout_session("cs_original") == "expired"
    retrieve.assert_not_awaited()

    expire.side_effect = stripe.InvalidRequestError("Session already closed", None)
    assert await adapter.expire_checkout_session("cs_original") == "complete"
    retrieve.assert_awaited_once_with("cs_original")
