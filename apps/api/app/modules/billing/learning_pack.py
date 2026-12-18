"""Allocate one-time AI pack usage against confirmed purchases."""

import datetime as dt
import uuid

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.modules.billing.enums import BillingInterval, OrderStatus, ProductType, SubscriptionStatus
from app.modules.billing.learning_access_models import LearningPackAllocation, LearningUsage
from app.modules.billing.learning_catalog import (
    LEARNING_PLAN_SKUS,
    URGENCY_PACK_CENTS,
    URGENCY_PACK_ORAL_SECONDS,
    URGENCY_PACK_SKU,
    URGENCY_PACK_WRITING,
)
from app.modules.billing.models import Order, OrderItem, Product, ProductPrice, Subscription

PACK_LIMITS = {"ai_oral_practice": URGENCY_PACK_ORAL_SECONDS, "ai_writing": URGENCY_PACK_WRITING}


async def pack_subscription_end(db: AsyncSession, user_id: uuid.UUID) -> dt.datetime | None:
    now = dt.datetime.now(dt.UTC)
    end = await db.scalar(
        select(Subscription.current_period_end)
        .join(Product)
        .where(
            Subscription.user_id == user_id,
            Subscription.status == SubscriptionStatus.ACTIVE,
            Subscription.current_period_start <= now,
            Subscription.current_period_end > now,
            Product.sku.in_(LEARNING_PLAN_SKUS),
        )
        .order_by(Subscription.current_period_end.desc())
        .limit(1)
    )
    return end.replace(tzinfo=dt.UTC) if end and end.tzinfo is None else end


async def pack_price(db: AsyncSession) -> ProductPrice | None:
    return await db.scalar(
        select(ProductPrice)
        .join(Product)
        .where(
            Product.sku == URGENCY_PACK_SKU,
            Product.is_active.is_(True),
            Product.product_type == ProductType.ONE_TIME,
            ProductPrice.is_active.is_(True),
            ProductPrice.currency == "EUR",
            ProductPrice.amount_cents == URGENCY_PACK_CENTS,
            ProductPrice.billing_interval == BillingInterval.ONE_TIME,
        )
        .order_by(ProductPrice.id)
        .limit(1)
    )


async def pack_balances(
    db: AsyncSession, user_id: uuid.UUID, feature: str
) -> list[tuple[uuid.UUID, int]]:
    """Oldest paid packs spend first. Released generations do not reduce capacity."""
    from app.modules.costs.policy import release

    live = (await release(db))["live"]
    valid_usage = and_(
        LearningUsage.id == LearningPackAllocation.usage_id,
        LearningUsage.user_id == user_id,
        LearningUsage.feature == feature,
        LearningUsage.generation == LearningPackAllocation.generation,
        LearningUsage.status.in_(("reserved", "consumed")),
    )
    used = func.coalesce(
        func.sum(case((LearningUsage.id.is_not(None), LearningPackAllocation.units), else_=0)),
        0,
    )
    rows = await db.execute(
        select(OrderItem.id, OrderItem.quantity, used)
        .join(Order, Order.id == OrderItem.order_id)
        .join(Product, Product.id == OrderItem.product_id)
        .outerjoin(LearningPackAllocation, LearningPackAllocation.order_item_id == OrderItem.id)
        .outerjoin(LearningUsage, valid_usage)
        .where(
            Order.user_id == user_id,
            Order.payment_environment == "live" if live else Order.payment_environment != "live",
            Order.status.in_((OrderStatus.PAID, OrderStatus.PARTIALLY_REFUNDED)),
            Product.sku == URGENCY_PACK_SKU,
        )
        .group_by(OrderItem.id, OrderItem.quantity, Order.paid_at)
        .order_by(Order.paid_at, OrderItem.id)
    )
    return [
        (item_id, max(0, quantity * PACK_LIMITS[feature] - used))
        for item_id, quantity, used in rows
    ]


async def allocate_pack_units(db: AsyncSession, usage: LearningUsage, units: int) -> None:
    """Caller holds the user's learning lock until the reservation is written."""
    await db.execute(
        select(Order.id)
        .join(OrderItem)
        .join(Product)
        .where(
            Order.user_id == usage.user_id,
            Order.status.in_((OrderStatus.PAID, OrderStatus.PARTIALLY_REFUNDED)),
            Product.sku == URGENCY_PACK_SKU,
        )
        .order_by(Order.id)
        .with_for_update(of=Order)
    )
    for item_id, remaining in await pack_balances(db, usage.user_id, usage.feature):
        allocated = min(remaining, units)
        if allocated:
            db.add(
                LearningPackAllocation(
                    usage_id=usage.id,
                    order_item_id=item_id,
                    generation=usage.generation,
                    units=allocated,
                )
            )
            units -= allocated
        if units == 0:
            return
    raise AppException(
        "Le solde de votre Pack Urgence IA a changé. Réessayez.",
        "LEARNING_LIMIT_REACHED",
        402,
    )


async def pack_allocations(
    db: AsyncSession, usages: list[LearningUsage]
) -> dict[uuid.UUID, list[LearningPackAllocation]]:
    if not usages:
        return {}
    rows = await db.scalars(
        select(LearningPackAllocation)
        .join(LearningUsage, LearningUsage.id == LearningPackAllocation.usage_id)
        .join(OrderItem, OrderItem.id == LearningPackAllocation.order_item_id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(
            LearningPackAllocation.usage_id.in_([usage.id for usage in usages]),
            LearningPackAllocation.generation == LearningUsage.generation,
        )
        .order_by(Order.paid_at, OrderItem.id)
    )
    by_usage: dict[uuid.UUID, list[LearningPackAllocation]] = {}
    for allocation in rows:
        by_usage.setdefault(allocation.usage_id, []).append(allocation)
    return by_usage
