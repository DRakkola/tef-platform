"""USD accounting by UTC usage day, independent of credit purchases and sandbox turnover."""

import calendar
import datetime as dt
import statistics
from collections import defaultdict
from decimal import Decimal
from math import ceil

from sqlalchemy import func, select

from app.modules.billing.enums import SubscriptionStatus, WebhookEventStatus
from app.modules.billing.learning_access_models import LearningUsage
from app.modules.billing.learning_catalog import LEARNING_PLAN_SKUS
from app.modules.billing.models import Order, PaymentWebhookEvent, Product, Subscription
from app.modules.costs.models import Entry
from app.modules.costs.models import ProviderAttempt as A
from app.modules.costs.models import Receipt as R
from app.modules.users.models import User, UserRole


def window(start, end):
    return (
        dt.datetime.combine(start, dt.time.min, dt.UTC),
        dt.datetime.combine(end + dt.timedelta(days=1), dt.time.min, dt.UTC),
    )


def recurring_days(entry, start, end):
    if entry.kind != "monthly":
        return int(start <= entry.day <= end)
    cursor = max(entry.day, start).replace(day=1)
    stop = min(entry.through or end, end)
    count = 0
    while cursor <= stop:
        last = calendar.monthrange(cursor.year, cursor.month)[1]
        day = cursor.replace(day=min(entry.day.day, last))
        count += int(start <= day <= stop)
        cursor += dt.timedelta(days=last)
    return count


async def balance(db, end):
    """Prepaid estimate since the first recorded opening credit, in UTC."""
    opening = await db.scalar(
        select(func.min(Entry.day)).where(Entry.kind == "topup", Entry.day <= end)
    )
    if opening is None:
        return None
    funds = Decimal(0)
    bills = {}
    for day, kind, source, amount, rate in await db.execute(
        select(Entry.day, Entry.kind, Entry.source, Entry.amount, Entry.rate).where(
            Entry.day.between(opening, end), Entry.kind.in_(["topup", "google"])
        )
    ):
        if kind == "topup":
            funds += amount * rate
        elif source == "bigquery" or day not in bills:
            bills[day] = amount * rate
    lo, hi = window(opening, end)
    calc = (
        select(func.sum(R.usd))
        .join(A, A.id == R.attempt_id)
        .where(A.performed_at >= lo, A.performed_at < hi)
    )
    if bills:
        calc = calc.where(func.date(A.performed_at).not_in(list(bills)))
    return float(funds - sum(bills.values()) - (await db.scalar(calc) or Decimal(0)))


async def totals(db, start, end):
    lo, hi = window(start, end)
    rows = (
        await db.execute(
            select(A.category, func.count(), func.sum(R.usd), func.count(R.usd))
            .outerjoin(R, A.id == R.attempt_id)
            .where(A.performed_at >= lo, A.performed_at < hi)
            .group_by(A.category)
        )
    ).all()
    costs = {k: amount or Decimal(0) for k, _, amount, _ in rows}
    calculated = sum(costs.values(), Decimal(0))
    missing = sum(n - priced for _, n, _, priced in rows)
    query = (
        select(Entry)
        .where(Entry.day <= end, (Entry.day >= start) | (Entry.kind.in_(["monthly", "fx"])))
        .order_by(Entry.day, Entry.created_at)
    )
    expenses = Decimal(0)
    recurring = Decimal(0)
    prepaid = Decimal(0)
    bills = {}
    rates = defaultdict(list)
    for item in await db.scalars(query):
        value = item.amount * item.rate
        if item.kind == "google":
            if item.day not in bills or item.source == "bigquery":
                bills[item.day] = value
        elif item.kind == "topup":
            prepaid += value
        elif item.kind == "fx":
            rates[item.currency].append((item.day, item.rate))
        else:
            cost = value * recurring_days(item, start, end)
            expenses += cost
            if item.kind == "monthly":
                recurring += cost
    billed = sum(bills.values(), Decimal(0))
    # Replace estimates only on dates covered by a whole-project statement.
    day = func.date(A.performed_at)
    matching = Decimal(0)
    if bills:
        for d, value in await db.execute(
            select(day, func.sum(R.usd))
            .join(A, A.id == R.attempt_id)
            .where(A.performed_at >= lo, A.performed_at < hi)
            .group_by(day)
        ):
            if dt.date.fromisoformat(str(d)) in bills:
                matching += value or 0
    revenue = defaultdict(Decimal)
    unknown = 0

    def sale(paid, currency, amount, env):
        nonlocal unknown
        currency = currency.upper()
        rate = (
            1
            if currency == "USD"
            else next((r for d, r in reversed(rates[currency]) if d <= paid.date()), None)
        )
        if rate and env in ("live", "sandbox", "mock"):
            revenue[env] += Decimal(amount) * rate / 100
        else:
            unknown += 1

    for paid, currency, amount, env in await db.execute(
        select(
            Order.paid_at,
            Order.currency,
            Order.total_cents - Order.refunded_amount_cents,
            Order.payment_environment,
        ).where(Order.paid_at >= lo, Order.paid_at < hi)
    ):
        sale(paid, currency, amount, env)
    # Initial subscription invoices are already represented by the checkout order.
    seen = set()
    for at, env, raw in await db.execute(
        select(
            PaymentWebhookEvent.received_at,
            PaymentWebhookEvent.payment_environment,
            PaymentWebhookEvent.raw_payload,
        ).where(
            PaymentWebhookEvent.received_at >= lo,
            PaymentWebhookEvent.received_at < hi,
            PaymentWebhookEvent.event_type == "invoice.paid",
            PaymentWebhookEvent.provider == "stripe",
            PaymentWebhookEvent.status == WebhookEventStatus.PROCESSED,
        )
    ):
        invoice = (raw.get("data") or {}).get("object") or {}
        if invoice.get("billing_reason") not in ("subscription_cycle", "subscription_update"):
            continue
        key = (env, invoice.get("id"))
        if key in seen or not key[1]:
            continue
        subscription = ((invoice.get("parent") or {}).get("subscription_details") or {}).get(
            "subscription"
        ) or invoice.get("subscription")
        if not subscription or not await db.scalar(
            select(Subscription.id).where(
                Subscription.provider_subscription_id == subscription,
                Subscription.payment_environment == env,
            )
        ):
            continue
        seen.add(key)
        sale(at, invoice.get("currency", ""), invoice.get("amount_paid", 0), env)
    spend = calculated - matching + billed
    return {
        "calculated": float(calculated),
        "direct": float(costs.get("student", 0)),
        "admin": float(costs.get("admin", 0)),
        "other": float(calculated - costs.get("student", 0) - costs.get("admin", 0)),
        "missing": missing,
        "attempts": sum(n for _, n, _, _ in rows),
        "billed": float(billed) if bills else None,
        "difference": float(billed - matching) if bills else None,
        "covered": len(bills),
        "days": (end - start).days + 1,
        "spend": float(spend),
        "expenses": float(expenses),
        "recurring": float(recurring),
        "prepaid": float(prepaid),
        "balance": await balance(db, end),
        "total": float(spend + expenses),
        "live": float(revenue["live"]),
        "simulated": float(revenue["sandbox"] + revenue["mock"]),
        "unknown": unknown,
    }


async def economics(db, start, end):
    lo, hi = window(start, end)
    now = min(dt.datetime.now(dt.UTC), hi - dt.timedelta(microseconds=1))
    members = dict(
        (
            await db.execute(
                select(Subscription.user_id, Product.sku)
                .join(Product, Product.id == Subscription.product_id)
                .where(
                    Subscription.status == SubscriptionStatus.ACTIVE,
                    Subscription.current_period_start <= now,
                    Subscription.current_period_end > now,
                    Product.sku.in_(LEARNING_PLAN_SKUS),
                )
            )
        ).all()
    )
    people = defaultdict(dict)
    for uid in await db.scalars(
        select(User.id).where(User.role == UserRole.STUDENT, User.created_at < hi)
    ):
        people[members.get(uid, "free")][uid] = 0.0
    usage = defaultdict(lambda: defaultdict(float))
    units = defaultdict(lambda: defaultdict(float))
    activity = defaultdict(set)
    unknown = defaultdict(int)
    for sku, uid, feature, cost, missing in await db.execute(
        select(A.plan, A.actor_id, A.feature, func.sum(R.usd), func.count() - func.count(R.usd))
        .outerjoin(R, A.id == R.attempt_id)
        .where(A.performed_at >= lo, A.performed_at < hi, A.category == "student")
        .group_by(A.plan, A.actor_id, A.feature)
    ):
        people[sku][uid] = people[sku].get(uid, 0) + float(cost or 0)
        activity[sku].add(uid)
        unknown[sku] += missing
        usage[sku]["writing" if feature == "writing" else "oral"] += float(cost or 0)
    subscriptions = {
        sid.hex: sku
        for sid, sku in await db.execute(
            select(Subscription.id, Product.sku)
            .join(Product, Subscription.product_id == Product.id)
            .where(Subscription.created_at < hi, Product.sku.in_(LEARNING_PLAN_SKUS))
        )
    }
    for uid, feature, period, n in await db.execute(
        select(
            LearningUsage.user_id,
            LearningUsage.feature,
            LearningUsage.period,
            func.sum(LearningUsage.units),
        )
        .where(
            LearningUsage.feature.in_(["ai_writing", "ai_oral_practice"]),
            LearningUsage.status == "consumed",
            LearningUsage.created_at >= lo,
            LearningUsage.created_at < hi,
        )
        .group_by(LearningUsage.user_id, LearningUsage.feature, LearningUsage.period)
    ):
        sku = (
            subscriptions.get(period.split(":")[1], "unknown")
            if period.startswith("s:")
            else "free"
        )
        units[sku]["writing" if feature == "ai_writing" else "oral"] += (
            n if feature == "ai_writing" else n / 60
        )
    result = []
    for sku in ("free", *LEARNING_PLAN_SKUS):
        values = sorted(people[sku].values())
        n = len(values)
        active = len(activity[sku])
        result.append(
            {
                "plan": sku,
                "count": n,
                "active": active,
                "missing": unknown[sku],
                "total": sum(values),
                "mean": statistics.mean(values) if n else None,
                "median": statistics.median(values) if n else None,
                "p90": values[ceil(0.9 * n) - 1] if n else None,
                "active_mean": sum(values) / active if active else None,
                "minutes": units[sku]["oral"],
                "corrections": units[sku]["writing"],
                "per_minute": usage[sku]["oral"] / units[sku]["oral"]
                if units[sku]["oral"]
                else None,
                "per_writing": usage[sku]["writing"] / units[sku]["writing"]
                if units[sku]["writing"]
                else None,
            }
        )
    return result
