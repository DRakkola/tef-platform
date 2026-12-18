import datetime as dt
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.modules.costs import meter
from app.modules.costs.models import ProviderAttempt, Receipt
from app.modules.costs.tasks import monitor

ROOT = "/api/v1/admin/operations"
TODAY = dt.datetime.now(dt.UTC).date().isoformat()
DATES = f"start={TODAY}&end={TODAY}"
pytestmark = pytest.mark.asyncio


async def test_release_guard(client, admin_auth_headers, student_auth_headers, test_student):
    assert (await client.get(ROOT + "/release", headers=student_auth_headers)).status_code == 403
    assert (await client.get("/api/v1/system/release")).json() == {
        "stage": "closed_alpha",
        "live": False,
    }

    async def change(stage, revision, live=False):
        return await client.put(
            ROOT + "/release",
            headers=admin_auth_headers,
            json={
                "stage": stage,
                "target": 60,
                "live": live,
                "paused": ["ai_writing"],
                "revision": revision,
            },
        )

    assert (await change("paid_launch", 0, True)).status_code == 409
    result = await change("invited_beta", 0)
    assert result.status_code == 200, result.text
    assert result.json()["revision"] == 1
    assert (await change("invited_beta", 0)).status_code == 409
    assert (await change("paid_launch", 1, True)).status_code == 409
    for action in ("pause", "resume", "suspend", "restore"):
        result = await client.patch(
            f"{ROOT}/students/{test_student.id}",
            headers=admin_auth_headers,
            json={"action": action},
        )
        assert result.status_code == 200, result.text
    for path in ["/students", f"/students/{test_student.id}", "/entries"]:
        result = await client.get(ROOT + path, headers=admin_auth_headers)
        assert result.status_code == 200, result.text


async def test_meter_and_reconcile(
    db_session, client, test_admin, test_student, admin_auth_headers
):
    factory = async_sessionmaker(db_session.bind, expire_on_commit=False)
    token = meter.sessions.set(factory)
    identity = meter.identify("student", test_student.id, uuid.uuid4())
    try:
        async with meter.measure("gemini-3.8-live", "oral_examiner") as data:
            data["usageMetadata"] = {
                "promptTokenCount": 1000,
                "promptTokensDetails": [{"modality": "TEXT", "tokenCount": 1000}],
                "responseTokenCount": 1000,
                "responseTokensDetails": [{"modality": "AUDIO", "tokenCount": 1000}],
                "thoughtsTokenCount": 50,
            }
        row = await db_session.scalar(select(ProviderAttempt))
        receipt = await db_session.get(Receipt, row.id)
        assert receipt.usd == Decimal("0.012975")
        await meter.finish(row, 0, {}, "failed")
        meter.identify("admin", test_admin.id)
        async with meter.measure("gemini-3.8-flash-tts", "listening") as data:
            data["usage"] = {"total_input_tokens": 1000, "total_output_tokens": 1000}
        with pytest.raises(TimeoutError):
            async with meter.measure("gemini-3.8-live", "oral_preview"):
                raise TimeoutError
        await monitor(factory)
    finally:
        meter.sessions.reset(token)
        meter.actor.reset(identity)
    result = await client.get(
        ROOT + "/usage?" + DATES + "&category=admin", headers=admin_auth_headers
    )
    assert result.status_code == 200, result.text
    assert result.json()["total"] == 2 and result.json()["incomplete"] == 1
    batch = {
        "items": [
            {
                "kind": kind,
                "day": TODAY,
                "label": "test",
                "reference": kind,
                "currency": "USD",
                "amount": n,
                "rate": 1,
            }
            for kind, n in [("topup", 5), ("monthly", 3), ("google", 1)]
        ]
    }
    for code in (200, 409):
        response = await client.post(ROOT + "/entries", headers=admin_auth_headers, json=batch)
        assert response.status_code == code, response.text
    result = await client.get(ROOT + "/summary?" + DATES, headers=admin_auth_headers)
    assert result.status_code == 200, result.text
    t = result.json()["totals"]
    assert t["total"] == 4 and t["prepaid"] == 5 and t["direct"] == 0.012975 and t["admin"] > 0
    trend = await client.get(ROOT + "/trend?" + DATES, headers=admin_auth_headers)
    assert trend.status_code == 200
    point = trend.json()["daily"][TODAY]
    assert point["attempts"] == 3 and point["incomplete"] == 1
    assert float(point["student"]) == t["direct"] and float(point["admin"]) == t["admin"]
    assert trend.json()["previous"]["attempts"] == 0
    assert t["balance"] == 4
    assert t["missing"] == 1 and t["attempts"] == 3


async def test_bigquery_refresh_is_idempotent(db_session, monkeypatch):
    from app.core.config import settings
    from app.modules.costs import tasks
    from app.modules.costs.models import Entry

    factory = async_sessionmaker(db_session.bind, expire_on_commit=False)
    monkeypatch.setattr(settings, "GOOGLE_BILLING_TABLE", "fixture.dataset.costs")

    async def fetch(today):
        return [(today.isoformat(), "0.099999991", "USD")]

    monkeypatch.setattr(tasks, "fetch_billing", fetch)
    await tasks.sync(factory)
    await tasks.sync(factory)
    row = (await db_session.scalars(select(Entry))).one()
    assert row.amount == Decimal("0.099999991")


async def test_subscription_pricing_and_partial_receipts():
    assert meter.price({}, meter.rates("unconfigured", dt.datetime.now(dt.UTC).date())) is None
    assert (
        meter.price({"input": 1}, meter.rates("unconfigured", dt.datetime.now(dt.UTC).date()))
        is None
    )
    for month, expected in [(dt.date(2026, 12, 1), "9"), (dt.date(2027, 1, 1), "18")]:
        assert meter.price(
            {"audio_out": 1000000}, meter.rates("gemini-3.8-flash-tts", month)
        ) == Decimal(expected)


async def test_month_end_expense():
    from app.modules.costs.models import Entry
    from app.modules.costs.reports import recurring_days

    row = Entry(kind="monthly", day=dt.date(2027, 1, 31), through=dt.date(2027, 3, 31))
    assert recurring_days(row, dt.date(2027, 2, 1), dt.date(2027, 5, 12)) == 2


async def test_pause_blocks_provider_before_request(db_session, test_student):
    from app.core.exceptions import AppException
    from app.modules.costs.models import Control

    db_session.add(Control(key=f"pause:{test_student.id}", value={"paused": True}))
    await db_session.commit()
    token = meter.sessions.set(async_sessionmaker(db_session.bind, expire_on_commit=False))
    identity = meter.identify("student", test_student.id)
    try:
        with pytest.raises(AppException, match="suspendue"):
            await meter.begin("gemini-3.8-live", "oral_examiner")
    finally:
        meter.sessions.reset(token)
        meter.actor.reset(identity)


async def test_sandbox_transition_keeps_charged_plan_and_retires_test_access(
    client, admin_auth_headers, test_student, db_session, monkeypatch
):
    from app.core.config import settings
    from app.core.exceptions import AppException
    from app.modules.billing.enums import SubscriptionStatus, WebhookEventStatus
    from app.modules.billing.learning_access import LearningAccess
    from app.modules.billing.learning_catalog import LEARNING_PLAN_SKUS
    from app.modules.billing.models import PaymentWebhookEvent, Subscription
    from app.modules.costs.policy import payment_mode
    from app.modules.costs.reports import totals
    from tests.test_pricing_v2 import configure_rollout, create_plan

    configure_rollout(monkeypatch)
    monkeypatch.setattr(settings, "PAYMENT_PROVIDER", "stripe")
    monkeypatch.setattr(settings, "BILLING_PRODUCTION_ENABLED", True)
    monkeypatch.setattr(
        settings, "STRIPE_LEARNING_PRICE_IDS", {sku: "price_fixture" for sku in LEARNING_PLAN_SKUS}
    )
    monkeypatch.setattr("app.modules.costs.policy.configured_stripe_key", lambda: "sk_test_fixture")
    assert await payment_mode(db_session) == "sandbox"
    price = await create_plan(db_session)
    now = dt.datetime.now(dt.UTC)
    sub = Subscription(
        user_id=test_student.id,
        product_id=price.product_id,
        price_id=price.id,
        provider_subscription_id="sub_fixture",
        payment_environment="sandbox",
        current_period_start=now - dt.timedelta(days=1),
        current_period_end=now + dt.timedelta(days=29),
    )
    db_session.add(sub)
    for i, reason in enumerate(("subscription_create", "subscription_cycle", "subscription_cycle")):
        db_session.add(
            PaymentWebhookEvent(
                provider_event_id=f"evt_{i}",
                event_type="invoice.paid",
                provider="stripe",
                payment_environment="sandbox",
                status=WebhookEventStatus.PROCESSED,
                received_at=now,
                payload_hash="fixture",
                raw_payload={
                    "data": {
                        "object": {
                            "id": "invoice_fixture",
                            "subscription": "sub_fixture",
                            "billing_reason": reason,
                            "currency": "usd",
                            "amount_paid": 1900,
                        }
                    }
                },
            )
        )
    await db_session.commit()
    report = await totals(db_session, now.date(), now.date())
    assert report["live"] == 0 and report["simulated"] == 19
    writing = await LearningAccess.decision(db_session, test_student, "ai_writing")
    assert writing["remaining"] == 5
    submission = uuid.uuid4()
    reservation = await LearningAccess.consume(
        db_session, test_student, "ai_writing", "fixture", reserve=True
    )
    reservation.target_id = submission
    await db_session.commit()
    monkeypatch.setattr("app.modules.costs.policy.configured_stripe_key", lambda: "sk_live_fixture")
    with pytest.raises(AppException, match="incompatible"):
        await payment_mode(db_session)
    response = await client.put(
        ROOT + "/release",
        headers=admin_auth_headers,
        json={"stage": "invited_beta", "revision": 0, "target": 60, "live": True, "paused": []},
    )
    assert response.status_code == 200, response.text
    await db_session.refresh(sub)
    assert sub.status == SubscriptionStatus.EXPIRED
    assert await LearningAccess.membership(db_session, test_student.id) is None
    assert await payment_mode(db_session) == "live"
    token = meter.sessions.set(async_sessionmaker(db_session.bind, expire_on_commit=False))
    identity = meter.identify("student", test_student.id, submission)
    try:
        call = await meter.begin("gemini-3.5-flash", "writing")
        assert (call.plan, call.environment) == ("tef-essentiel", "sandbox")
    finally:
        meter.actor.reset(identity)
        meter.sessions.reset(token)


async def test_admin_health_includes_queue_without_calling_providers(
    client, admin_auth_headers, monkeypatch
):
    from unittest.mock import AsyncMock

    from app.modules.analytics import health_service

    monkeypatch.setattr(health_service, "check_db_health", AsyncMock(return_value=True))
    monkeypatch.setattr(health_service, "check_redis_health", AsyncMock(return_value=True))
    monkeypatch.setattr(health_service, "check_storage_health", lambda: True)
    response = await client.get("/api/v1/admin/health", headers=admin_auth_headers)
    assert response.status_code == 200, response.text
    services = {row["name"]: row for row in response.json()["subsystems"]}
    assert services["ai_queue"]["status"] == "healthy"
    assert services["ai_provider"]["status"] == "unknown"


async def test_staff_exercising_student_workflows_and_incomplete_counts(db_session, test_admin):
    factory = async_sessionmaker(db_session.bind, expire_on_commit=False)
    token = meter.sessions.set(factory)
    identity = meter.identify("student", test_admin.id)
    try:
        async with meter.measure("gemini-3.5-flash", "writing") as event:
            event["usageMetadata"] = {
                "promptTokenCount": 120,
                "cachedContentTokenCount": 100,
                "candidatesTokenCount": 12,
            }
    finally:
        meter.sessions.reset(token)
        meter.actor.reset(identity)
    row = (await db_session.scalars(select(ProviderAttempt))).one()
    receipt = await db_session.get(Receipt, row.id)
    assert row.category == "admin" and row.plan == "internal"
    assert receipt.tokens["cached"] == 100 and receipt.usd is None
