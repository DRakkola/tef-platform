"""Authoritative billing service handling catalog, orders, checkout, webhooks, and subscriptions."""

import datetime
import hashlib
import uuid
from typing import Any
from urllib.parse import urlsplit

import structlog
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import AppException
from app.integrations.payments.base import CheckoutSessionParams, SubscriptionResult
from app.integrations.payments.factory import get_mock_payment_provider, get_payment_provider
from app.integrations.payments.stripe_adapter import StripePaymentProvider
from app.modules.billing.credits_service import CreditsService
from app.modules.billing.enums import (
    BillingInterval,
    CreditGrantType,
    LedgerEntryType,
    OrderStatus,
    PlanTier,
    ProductType,
    SubscriptionStatus,
    WebhookEventStatus,
)
from app.modules.billing.learning_catalog import (
    LEARNING_PLAN_SKUS,
    PREP_SKUS,
    RETIRED_PRODUCT_SKUS,
    URGENCY_PACK_CENTS,
    URGENCY_PACK_SKU,
    learning_ai_available,
    learning_stripe_price_id,
    stripe_available,
)
from app.modules.billing.learning_pack import pack_subscription_end
from app.modules.billing.models import (
    BillingLedgerEntry,
    BookingReservation,
    CreditGrant,
    Order,
    OrderItem,
    PaymentWebhookEvent,
    Product,
    ProductPrice,
    Subscription,
    UserEntitlementGrant,
)
from app.modules.billing.schemas import (
    CheckoutRequest,
    CheckoutResponse,
    CreditBalanceResponse,
    CreditGrantResponse,
    InvoiceResponse,
    OrderItemResponse,
    OrderResponse,
    ProductEntitlementResponse,
    ProductPriceResponse,
    ProductResponse,
    SubscriptionResponse,
)
from app.modules.billing.tax_service import TaxService
from app.modules.billing.teacher_billing import TeacherBillingService
from app.modules.notifications.schemas import NotificationType
from app.modules.notifications.service import NotificationService
from app.modules.users.models import User, UserRole

logger = structlog.get_logger("tef-api.billing")


class BillingService:
    """Core domain service for billing, catalog, checkout, and webhook ingestion."""

    # ----------------------------------------------------
    # CATALOG
    # ----------------------------------------------------

    @classmethod
    async def get_products(
        cls, db: AsyncSession, active_only: bool = True
    ) -> list[ProductResponse]:
        """Fetch platform products with attached prices and entitlements."""
        stmt = (
            select(Product)
            .options(
                selectinload(Product.prices),
                selectinload(Product.entitlements),
            )
            .order_by(Product.created_at.asc())
        )
        if active_only:
            stmt = stmt.where(Product.is_active.is_(True), Product.sku.not_in(RETIRED_PRODUCT_SKUS))

        products = list((await db.execute(stmt)).scalars().all())
        responses: list[ProductResponse] = []
        for p in products:
            prices = [
                ProductPriceResponse.model_validate(pr)
                for pr in p.prices
                if (not active_only or pr.is_active)
            ]
            entitlements = [
                ProductEntitlementResponse.model_validate(ent) for ent in p.entitlements
            ]
            responses.append(
                ProductResponse(
                    id=p.id,
                    sku=p.sku,
                    name=p.name,
                    description=p.description,
                    product_type=p.product_type,
                    is_active=p.is_active,
                    metadata_=p.metadata_ or {},
                    prices=prices,
                    entitlements=entitlements,
                )
            )
        return responses

    @classmethod
    async def get_product(cls, db: AsyncSession, product_id: uuid.UUID) -> ProductResponse:
        """Fetch a specific product by ID."""
        stmt = (
            select(Product)
            .where(Product.id == product_id)
            .options(
                selectinload(Product.prices),
                selectinload(Product.entitlements),
            )
        )
        p = (await db.execute(stmt)).scalar_one_or_none()
        if not p or p.sku in RETIRED_PRODUCT_SKUS:
            raise AppException(
                message="Produit introuvable",
                code="PRODUCT_NOT_FOUND",
                status_code=404,
            )
        return ProductResponse(
            id=p.id,
            sku=p.sku,
            name=p.name,
            description=p.description,
            product_type=p.product_type,
            is_active=p.is_active,
            metadata_=p.metadata_ or {},
            prices=[ProductPriceResponse.model_validate(pr) for pr in p.prices],
            entitlements=[ProductEntitlementResponse.model_validate(ent) for ent in p.entitlements],
        )

    # ----------------------------------------------------
    # CHECKOUT
    # ----------------------------------------------------

    @classmethod
    async def create_checkout_session(
        cls,
        db: AsyncSession,
        user: User,
        payload: CheckoutRequest,
        base_url: str = "http://localhost:5173",
    ) -> CheckoutResponse:
        """Create order and launch hosted payment checkout session with price integrity."""
        from app.modules.costs.policy import enforce, payment_mode

        await enforce(db, "checkout")
        environment = await payment_mode(db)
        # 1. Resolve Price and Product server-side (Never trust client prices)
        price_stmt = (
            select(ProductPrice)
            .where(ProductPrice.id == payload.price_id, ProductPrice.is_active == True)
            .options(selectinload(ProductPrice.product))
        )
        price = (await db.execute(price_stmt)).scalar_one_or_none()
        if (
            not price
            or not price.product
            or not price.product.is_active
            or price.product.sku in RETIRED_PRODUCT_SKUS
        ):
            raise AppException(
                message="Tarif introuvable ou inactif",
                code="PRICE_NOT_FOUND",
                status_code=404,
            )

        product = price.product

        is_learning_plan = product.sku in LEARNING_PLAN_SKUS
        if (
            environment in ("sandbox", "live")
            and product.product_type == ProductType.SUBSCRIPTION
            and not is_learning_plan
        ):
            raise AppException("Cette formule n’est plus disponible.", "PLAN_RETIRED", 409)
        is_urgency_pack = product.sku == URGENCY_PACK_SKU
        stripe_price_id = (
            learning_stripe_price_id(product.sku, price.provider_price_id)
            if is_learning_plan or is_urgency_pack
            else None
        )
        if (
            is_urgency_pack
            or product.sku.lower() in PREP_SKUS
            or (product.metadata_ or {}).get("learning_package")
        ) and not (settings.LEARNING_PAID_PACKAGES_ENABLED and learning_ai_available()):
            raise AppException(
                "Cette offre sera disponible lorsque ses fonctionnalités seront activées.",
                "LEARNING_PACKAGE_UNAVAILABLE",
                409,
            )
        if is_learning_plan or is_urgency_pack:
            if (
                price.currency.upper() != "EUR"
                or not stripe_available()
                or (is_learning_plan and not stripe_price_id)
                or (
                    is_urgency_pack
                    and (
                        price.amount_cents != URGENCY_PACK_CENTS
                        or price.billing_interval != BillingInterval.ONE_TIME
                        or product.product_type != ProductType.ONE_TIME
                    )
                )
            ):
                raise AppException(
                    "Ce tarif ne peut pas être encaissé.", "PAYMENT_UNAVAILABLE", 503
                )
            if payload.coupon_code:
                raise AppException(
                    "Cette offre est proposée à prix fixe.", "COUPON_UNAVAILABLE", 422
                )
            for url in (payload.success_url, payload.cancel_url):
                if url:
                    parsed = urlsplit(url)
                    origin = f"{parsed.scheme}://{parsed.netloc}"
                    dev_loopback = (
                        settings.ENVIRONMENT == "development"
                        and parsed.scheme in ("http", "https")
                        and parsed.hostname in ("localhost", "127.0.0.1", "::1")
                        and parsed.username is None
                        and parsed.password is None
                    )
                    if (
                        not dev_loopback
                        and origin != base_url
                        and origin not in settings.CORS_ORIGINS
                        and origin not in settings.CHECKOUT_ALLOWED_ORIGINS
                    ):
                        raise AppException(
                            "URL de retour invalide.", "INVALID_CHECKOUT_RETURN", 422
                        )
            await db.scalar(select(User.id).where(User.id == user.id).with_for_update())
        if is_urgency_pack and (
            user.role != UserRole.STUDENT or not await pack_subscription_end(db, user.id)
        ):
            raise AppException(
                "Un abonnement Essentiel, Intensif ou VIP Examen actif est requis.",
                "URGENCY_PACK_SUBSCRIPTION_REQUIRED",
                409,
            )
        if is_learning_plan:
            active_subscription = await db.scalar(
                select(Subscription.id)
                .join(Product)
                .where(
                    Subscription.user_id == user.id,
                    Product.sku.not_in(("tef-free", "free", "starter")),
                    Subscription.status.in_(
                        (
                            SubscriptionStatus.ACTIVE,
                            SubscriptionStatus.TRIALING,
                            SubscriptionStatus.PAST_DUE,
                            SubscriptionStatus.INCOMPLETE,
                            SubscriptionStatus.PAUSED,
                        )
                    ),
                )
                .limit(1)
            )
            if active_subscription:
                raise AppException(
                    "Gérez votre abonnement actuel avant de choisir une autre formule.",
                    "ACTIVE_SUBSCRIPTION_EXISTS",
                    409,
                )
        if is_learning_plan or is_urgency_pack:
            checkout_skus = LEARNING_PLAN_SKUS if is_learning_plan else (URGENCY_PACK_SKU,)
            pending_checkout = (
                await db.execute(
                    select(Order, OrderItem.price_id)
                    .join(OrderItem)
                    .join(Product)
                    .where(
                        Order.user_id == user.id,
                        Order.provider == "stripe",
                        Order.payment_environment == environment,
                        Order.status == OrderStatus.PENDING,
                        Product.sku.in_(checkout_skus),
                        Order.provider_order_reference.is_not(None),
                        Order.created_at
                        > datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=1),
                    )
                    .order_by(Order.created_at.desc(), Order.id.desc())
                    .limit(1)
                )
            ).first()
            pending, pending_price_id = pending_checkout if pending_checkout else (None, None)
            if pending is not None and (reference := pending.provider_order_reference):
                provider = get_payment_provider()
                existing = await provider.retrieve_checkout_session(reference)
                existing_status = existing.status
                if (
                    existing_status == "open"
                    and pending_price_id == price.id
                    and pending.total_cents == existing.amount_total == price.amount_cents
                    and pending.currency.upper()
                    == existing.currency.upper()
                    == price.currency.upper()
                    and existing.checkout_url
                ):
                    return CheckoutResponse(
                        session_id=existing.session_id,
                        checkout_url=existing.checkout_url,
                        order_id=pending.id,
                        order_number=pending.order_number,
                        amount_total=pending.total_cents,
                        currency=pending.currency,
                        provider=pending.provider,
                        status=pending.status.value,
                    )
                if existing_status == "open" and is_learning_plan:
                    existing_status = await provider.expire_checkout_session(reference)
                if existing_status == "complete":
                    raise AppException(
                        "Un paiement a déjà été transmis. Consultez votre facturation pour suivre sa confirmation.",
                        "CHECKOUT_AWAITING_CONFIRMATION",
                        409,
                    )
                if existing_status != "expired":
                    raise AppException(
                        "Impossible de confirmer la fermeture du paiement précédent. Réessayez dans un instant.",
                        "CHECKOUT_ALREADY_PENDING",
                        409,
                    )
                pending.status = OrderStatus.CANCELLED
        subtotal_cents = price.amount_cents

        # 2. Server-side discount calculation if coupon provided
        discount_cents = 0
        if payload.coupon_code:
            # Simple coupon lookup
            from app.modules.billing.models import Coupon

            coupon_stmt = select(Coupon).where(
                Coupon.code == payload.coupon_code.strip().upper(),
                Coupon.is_active == True,
            )
            coupon = (await db.execute(coupon_stmt)).scalar_one_or_none()
            if coupon:
                if coupon.discount_type == "percentage":
                    discount_cents = (subtotal_cents * coupon.discount_value) // 100
                elif coupon.discount_type == "fixed_amount":
                    discount_cents = min(subtotal_cents, coupon.discount_value)
                coupon.times_redeemed += 1

        discounted_subtotal = max(0, subtotal_cents - discount_cents)

        # 3. Calculate tax
        tax_res = TaxService.calculate_tax(discounted_subtotal)
        total_cents = tax_res.total_cents
        if (is_learning_plan or is_urgency_pack) and total_cents != price.amount_cents:
            raise AppException(
                "Le tarif Stripe doit correspondre au total.", "PAYMENT_UNAVAILABLE", 503
            )

        # 4. Generate unique order number
        today_str = datetime.datetime.now(datetime.UTC).strftime("%Y%m%d")
        order_number = f"TEF-ORD-{today_str}-{uuid.uuid4().hex[:8].upper()}"

        order = Order(
            payment_environment=environment,
            order_number=order_number,
            user_id=user.id,
            status=OrderStatus.PENDING,
            currency=price.currency,
            subtotal_cents=discounted_subtotal,
            tax_cents=tax_res.tax_cents,
            total_cents=total_cents,
            provider="stripe",
            metadata_={
                **payload.metadata,
                "reservation_id": str(payload.reservation_id) if payload.reservation_id else None,
                "coupon_code": payload.coupon_code,
            },
        )
        db.add(order)
        await db.flush()

        order_item = OrderItem(
            order_id=order.id,
            product_id=product.id,
            price_id=price.id,
            quantity=1,
            unit_price_cents=subtotal_cents,
            total_price_cents=discounted_subtotal,
            metadata_={"sku": product.sku},
        )
        db.add(order_item)
        await db.flush()

        # 5. Call Payment Provider
        mode = "subscription" if product.product_type == ProductType.SUBSCRIPTION else "payment"
        success_url = (
            payload.success_url
            or f"{base_url}/checkout?session_id={{CHECKOUT_SESSION_ID}}&status=success"
        )
        cancel_url = payload.cancel_url or f"{base_url}/checkout?status=cancelled"

        provider = get_payment_provider()
        session_params = CheckoutSessionParams(
            user_id=user.id,
            user_email=user.email,
            product_id=product.id,
            price_id=price.id,
            product_name=product.name,
            amount_cents=total_cents,
            currency=price.currency,
            mode=mode,
            success_url=success_url,
            cancel_url=cancel_url,
            client_reference_id=order_number,
            billing_interval="year" if price.billing_interval.value == "annual" else "month",
            provider_price_id=stripe_price_id,
            fixed_currency=is_urgency_pack,
            metadata={
                "order_id": str(order.id),
                "order_number": order_number,
                "user_id": str(user.id),
                "reservation_id": str(payload.reservation_id) if payload.reservation_id else "",
            },
        )
        session_res = await provider.create_checkout_session(session_params)

        order.provider = session_res.provider
        order.provider_order_reference = session_res.session_id

        # If booking reservation attached, record session
        if payload.reservation_id:
            res_stmt = select(BookingReservation).where(
                BookingReservation.id == payload.reservation_id
            )
            reservation = (await db.execute(res_stmt)).scalar_one_or_none()
            if reservation:
                reservation.checkout_session_id = session_res.session_id

        await db.flush()

        return CheckoutResponse(
            session_id=session_res.session_id,
            checkout_url=session_res.checkout_url,
            order_id=order.id,
            order_number=order.order_number,
            amount_total=total_cents,
            currency=price.currency,
            provider=session_res.provider,
            status=order.status.value,
        )

    # ----------------------------------------------------
    # WEBHOOK INGESTION & IDEMPOTENT PROCESSING
    # ----------------------------------------------------

    @classmethod
    async def process_webhook(
        cls,
        db: AsyncSession,
        provider_name: str,
        raw_body: bytes,
        signature_header: str,
    ) -> dict[str, Any]:
        """Ingest, verify, and idempotently process provider webhooks."""
        provider = get_payment_provider()
        event_payload = provider.verify_webhook(raw_body, signature_header)
        if event_payload.provider != provider_name:
            raise AppException("Prestataire de paiement invalide.", "INVALID_PAYMENT_PROVIDER", 400)
        is_stripe = event_payload.provider == "stripe"
        from app.modules.costs.policy import payment_mode

        environment = await payment_mode(db) if is_stripe else "mock"
        if is_stripe and event_payload.raw_payload.get("livemode", False) is not (
            environment == "live"
        ):
            raise AppException("Environnement de paiement invalide.", "PAYMENT_MODE_MISMATCH", 400)

        # 1. Idempotency Check via unique provider_event_id
        payload_hash = hashlib.sha256(raw_body).hexdigest()
        existing_event_stmt = select(PaymentWebhookEvent).where(
            PaymentWebhookEvent.provider == provider_name,
            PaymentWebhookEvent.provider_event_id == event_payload.event_id,
        )
        existing_event = (await db.execute(existing_event_stmt)).scalar_one_or_none()
        if existing_event:
            logger.info("duplicate_webhook_ignored", event_id=event_payload.event_id)
            return {"status": "duplicate_ignored", "event_id": event_payload.event_id}

        # 2. Persist event receipt
        webhook_record = PaymentWebhookEvent(
            payment_environment=environment,
            provider=provider_name,
            provider_event_id=event_payload.event_id,
            event_type=event_payload.event_type,
            received_at=datetime.datetime.now(datetime.UTC),
            status=WebhookEventStatus.PROCESSING,
            payload_hash=payload_hash,
            raw_payload=event_payload.raw_payload,
        )
        try:
            async with db.begin_nested():
                db.add(webhook_record)
                await db.flush()
        except IntegrityError:
            return {"status": "duplicate_ignored", "event_id": event_payload.event_id}

        # 3. Process according to event type
        now_utc = datetime.datetime.now(datetime.UTC)
        try:
            if event_payload.event_type in (
                "checkout.session.completed",
                "checkout.session.async_payment_succeeded",
                "payment_intent.succeeded",
            ):
                session_obj = event_payload.data
                session_id = session_obj.get("id")
                metadata = session_obj.get("metadata", {})
                order_id_str = metadata.get("order_id")

                order_stmt = (
                    select(Order)
                    .options(
                        selectinload(Order.items)
                        .selectinload(OrderItem.product)
                        .selectinload(Product.entitlements),
                        selectinload(Order.items).selectinload(OrderItem.price),
                    )
                    .with_for_update()
                )

                if order_id_str:
                    order_stmt = order_stmt.where(Order.id == uuid.UUID(order_id_str))
                elif session_id:
                    order_stmt = order_stmt.where(Order.provider_order_reference == session_id)
                else:
                    order_stmt = order_stmt.where(Order.id == None)

                order = (await db.execute(order_stmt)).scalar_one_or_none()
                if is_stripe and order:
                    checkout_paid = (
                        order.payment_environment in (environment, "unknown")
                        and order.provider == provider_name
                        and session_id == order.provider_order_reference
                        and session_obj.get("payment_status") in ("paid", "no_payment_required")
                        and session_obj.get("amount_total") == order.total_cents
                        and str(session_obj.get("currency", "")).upper() == order.currency.upper()
                    )
                    if not checkout_paid:
                        order = None

                if order and order.status == OrderStatus.PENDING:
                    order.payment_environment = environment
                    order.status = OrderStatus.PAID
                    order.paid_at = now_utc

                    # Record payment in ledger
                    db.add(
                        BillingLedgerEntry(
                            payment_environment=environment,
                            user_id=order.user_id,
                            entry_type=LedgerEntryType.PAYMENT,
                            amount_cents=order.total_cents,
                            currency=order.currency,
                            reference_type="order",
                            reference_id=str(order.id),
                            provider=provider_name,
                            provider_reference=session_id,
                            description=f"Paiement commande {order.order_number}",
                        )
                    )

                    # Grant products/entitlements
                    for item in order.items:
                        prod = item.product
                        if not prod:
                            continue

                        if prod.product_type == ProductType.SUBSCRIPTION:
                            stripe_sub_id = session_obj.get("subscription")
                            if is_stripe:
                                if not stripe_sub_id:
                                    raise AppException(
                                        "Abonnement Stripe introuvable.",
                                        "PAYMENT_PROVIDER_ERROR",
                                        502,
                                    )
                                remote = await provider.get_subscription(stripe_sub_id)
                                sub = Subscription(
                                    user_id=order.user_id,
                                    product_id=prod.id,
                                    price_id=item.price_id,
                                    provider=provider_name,
                                    provider_subscription_id=stripe_sub_id,
                                )
                                cls.sync_subscription(sub, remote)
                                sub_period_end = sub.current_period_end
                            else:
                                sub_period_end = now_utc + datetime.timedelta(
                                    days=365
                                    if item.price.billing_interval.value == "annual"
                                    else 30
                                )
                                sub = Subscription(
                                    user_id=order.user_id,
                                    product_id=prod.id,
                                    price_id=item.price_id,
                                    provider=provider_name,
                                    provider_subscription_id=stripe_sub_id
                                    or f"sub_{uuid.uuid4().hex[:12]}",
                                    provider_customer_id=session_obj.get("customer"),
                                    status=SubscriptionStatus.ACTIVE,
                                    current_period_start=now_utc,
                                    current_period_end=sub_period_end,
                                )
                            sub.payment_environment = environment
                            db.add(sub)

                            try:
                                await NotificationService.create_notification(
                                    db=db,
                                    user_id=order.user_id,
                                    title="Abonnement activé",
                                    message=f"Votre abonnement {prod.name} est désormais actif jusqu'au {sub_period_end.strftime('%d/%m/%Y')}.",
                                    notification_type=NotificationType.SUBSCRIPTION_ACTIVATED
                                    if hasattr(NotificationType, "SUBSCRIPTION_ACTIVATED")
                                    else NotificationType.SYSTEM_ANNOUNCEMENT,
                                    data={"product_sku": prod.sku},
                                )
                            except Exception as notify_err:  # noqa: BLE001
                                logger.warning(
                                    "subscription_notification_failed", error=str(notify_err)
                                )

                        elif prod.product_type == ProductType.CREDIT_PACK:
                            # Find credits count
                            credits_count = 0
                            for ent in prod.entitlements:
                                if ent.feature_key == "credits":
                                    credits_count = ent.limit_units
                                    break
                            if credits_count == 0:
                                credits_count = prod.metadata_.get("credits", 10)

                            await CreditsService.grant_credits(
                                db=db,
                                user_id=order.user_id,
                                amount=credits_count,
                                grant_type=CreditGrantType.PURCHASE,
                                order_id=order.id,
                                reason=f"Achat pack {prod.name}",
                            )

                        elif prod.product_type == ProductType.TEACHER_LESSON:
                            # Confirm temporary held booking reservation
                            res_id_str = metadata.get("reservation_id")
                            if res_id_str:
                                await TeacherBillingService.confirm_paid_reservation(
                                    db=db,
                                    reservation_id=uuid.UUID(res_id_str),
                                    order=order,
                                )

                        elif prod.product_type == ProductType.WRITING_CORRECTION:
                            # Grant human writing entitlement
                            grant = UserEntitlementGrant(
                                user_id=order.user_id,
                                feature_key="human_writing_correction",
                                source="one_time_purchase",
                                reason=f"Achat {prod.name}",
                            )
                            db.add(grant)

                    # Send payment succeeded notification
                    try:
                        await NotificationService.create_notification(
                            db=db,
                            user_id=order.user_id,
                            title="Paiement confirmé",
                            message=f"Votre paiement de {order.total_cents / 100:.2f} {order.currency} pour la commande {order.order_number} a été validé avec succès.",
                            notification_type=NotificationType.PAYMENT_SUCCEEDED
                            if hasattr(NotificationType, "PAYMENT_SUCCEEDED")
                            else NotificationType.SYSTEM_ANNOUNCEMENT,
                            data={
                                "order_number": order.order_number,
                                "total_cents": order.total_cents,
                            },
                        )
                    except Exception as notify_err:  # noqa: BLE001
                        logger.warning("payment_notification_failed", error=str(notify_err))

            elif is_stripe and event_payload.event_type in (
                "checkout.session.async_payment_failed",
                "checkout.session.expired",
            ):
                session_id = event_payload.data.get("id")
                if session_id:
                    pending_order = await db.scalar(
                        select(Order)
                        .where(
                            Order.provider == "stripe",
                            Order.provider_order_reference == session_id,
                            Order.status == OrderStatus.PENDING,
                        )
                        .with_for_update()
                    )
                    if pending_order:
                        pending_order.status = (
                            OrderStatus.FAILED
                            if event_payload.event_type == "checkout.session.async_payment_failed"
                            else OrderStatus.CANCELLED
                        )
            elif event_payload.event_type in (
                "customer.subscription.deleted",
                "customer.subscription.updated",
                "invoice.paid",
                "invoice.payment_failed",
            ):
                data = event_payload.data
                if event_payload.event_type.startswith("invoice."):
                    details = (data.get("parent") or {}).get("subscription_details") or {}
                    prov_sub_id = details.get("subscription") or data.get("subscription")
                else:
                    prov_sub_id = data.get("id")
                if prov_sub_id:
                    remote_subscription: Subscription | None = await db.scalar(
                        select(Subscription)
                        .where(
                            Subscription.provider_subscription_id == prov_sub_id,
                            Subscription.provider == provider_name,
                        )
                        .with_for_update()
                    )
                    if (
                        remote_subscription
                        and is_stripe
                        and remote_subscription.payment_environment not in ("unknown", environment)
                    ):
                        raise AppException("Abonnement incompatible.", "PAYMENT_MODE_MISMATCH", 409)
                    if remote_subscription and is_stripe:
                        remote_subscription.payment_environment = environment
                        cls.sync_subscription(
                            remote_subscription, await provider.get_subscription(prov_sub_id)
                        )
                    elif (
                        remote_subscription
                        and event_payload.event_type == "customer.subscription.deleted"
                    ):
                        remote_subscription.status = SubscriptionStatus.CANCELLED
                        remote_subscription.cancelled_at = now_utc
                    elif (
                        remote_subscription
                        and event_payload.event_type == "customer.subscription.updated"
                    ):
                        remote_subscription.cancel_at_period_end = bool(
                            data.get("cancel_at_period_end")
                        )

            webhook_record.status = WebhookEventStatus.PROCESSED
            webhook_record.processed_at = now_utc

        except Exception:
            await db.rollback()
            raise

        await db.commit()
        return {"status": "processed", "event_id": event_payload.event_id}

    @staticmethod
    def sync_subscription(sub: Subscription, remote: SubscriptionResult) -> None:
        status = {"canceled": "cancelled", "unpaid": "past_due", "incomplete_expired": "expired"}
        sub.status = SubscriptionStatus(status.get(remote.status, remote.status))
        sub.current_period_start = remote.current_period_start
        sub.current_period_end = remote.current_period_end
        sub.provider_customer_id = remote.provider_customer_id
        sub.cancel_at_period_end = remote.cancel_at_period_end
        sub.cancelled_at = remote.cancelled_at

    # ----------------------------------------------------
    # SUBSCRIPTIONS (Backward-compatible)
    # ----------------------------------------------------

    @classmethod
    async def _current_subscription(
        cls, db: AsyncSession, user_id: uuid.UUID
    ) -> Subscription | None:
        stmt = (
            select(Subscription)
            .where(
                Subscription.user_id == user_id,
                Subscription.status.in_(
                    [
                        SubscriptionStatus.ACTIVE,
                        SubscriptionStatus.TRIALING,
                        SubscriptionStatus.PAST_DUE,
                        SubscriptionStatus.PAUSED,
                        SubscriptionStatus.INCOMPLETE,
                    ]
                ),
            )
            .order_by(Subscription.current_period_end.desc())
            .options(selectinload(Subscription.product))
        )
        return await db.scalar(stmt.limit(1))

    @classmethod
    async def create_payment_method_session(
        cls, db: AsyncSession, user_id: uuid.UUID, origin: str | None
    ) -> str:
        cors_origins = settings.CORS_ORIGINS
        allowed_origins = [
            *([cors_origins] if isinstance(cors_origins, str) else cors_origins),
            *settings.CHECKOUT_ALLOWED_ORIGINS,
        ]
        if (
            not origin
            or origin not in allowed_origins
            or not origin.startswith(("https://", "http://"))
        ):
            raise AppException("Origine de retour invalide.", "INVALID_PORTAL_ORIGIN", 422)

        sub = await cls._current_subscription(db, user_id)
        if not sub or sub.provider != "stripe" or not sub.provider_customer_id:
            raise AppException(
                "Aucun moyen de paiement récurrent à gérer.",
                "PAYMENT_METHOD_UNAVAILABLE",
                409,
            )
        provider = get_payment_provider()
        if not isinstance(provider, StripePaymentProvider):
            raise AppException("Portail Stripe indisponible.", "PAYMENT_UNAVAILABLE", 503)
        return await provider.create_payment_method_session(
            sub.provider_customer_id, f"{origin}/billing?section=payments"
        )

    @classmethod
    async def get_user_subscription(
        cls, db: AsyncSession, user_id: uuid.UUID
    ) -> SubscriptionResponse:
        """Fetch active user subscription or fallback to default Free tier."""
        sub = await cls._current_subscription(db, user_id)
        if sub:
            plan_tier = PlanTier.PRO_MONTHLY
            if sub.product and "annual" in sub.product.sku:
                plan_tier = PlanTier.PRO_ANNUAL
            return SubscriptionResponse(
                id=sub.id,
                user_id=sub.user_id,
                plan_tier=plan_tier,
                status=sub.status,
                current_period_start=sub.current_period_start,
                current_period_end=sub.current_period_end,
                cancel_at_period_end=sub.cancel_at_period_end,
                product_id=sub.product_id,
                price_id=sub.price_id,
                provider=sub.provider,
                provider_subscription_id=sub.provider_subscription_id,
                cancelled_at=sub.cancelled_at,
                product_name=sub.product.name if sub.product else "Abonnement Prep Your TEF",
                product_sku=sub.product.sku if sub.product else None,
                price=ProductPriceResponse.model_validate(sub.price) if sub.price else None,
                payment_method_management_available=bool(
                    sub.provider == "stripe" and sub.provider_customer_id and stripe_available()
                ),
            )

        # Default fallback: Free tier
        now_utc = datetime.datetime.now(datetime.UTC)
        return SubscriptionResponse(
            id=uuid.uuid5(uuid.NAMESPACE_DNS, f"sub-free-{user_id}"),
            user_id=user_id,
            plan_tier=PlanTier.FREE,
            status=SubscriptionStatus.ACTIVE,
            current_period_start=now_utc - datetime.timedelta(days=15),
            current_period_end=now_utc + datetime.timedelta(days=15),
            cancel_at_period_end=False,
            product_name="TEF Découverte (Gratuit)",
        )

    @classmethod
    async def cancel_subscription(
        cls, db: AsyncSession, user_id: uuid.UUID, at_period_end: bool = True
    ) -> SubscriptionResponse:
        """Cancel subscription with period-end access preservation."""
        stmt = (
            select(Subscription)
            .where(
                Subscription.user_id == user_id,
                Subscription.status == SubscriptionStatus.ACTIVE,
            )
            .options(selectinload(Subscription.product))
        )
        sub = (await db.execute(stmt)).scalar_one_or_none()
        if not sub:
            raise AppException(
                message="Aucun abonnement actif à annuler.",
                code="NO_ACTIVE_SUBSCRIPTION",
                status_code=404,
            )

        provider = get_mock_payment_provider() if sub.provider == "mock" else get_payment_provider()
        await provider.cancel_subscription(
            sub.provider_subscription_id, at_period_end=at_period_end
        )

        sub.cancel_at_period_end = at_period_end
        if not at_period_end:
            sub.status = SubscriptionStatus.CANCELLED
            sub.cancelled_at = datetime.datetime.now(datetime.UTC)

        await db.commit()
        await db.refresh(sub)
        return await cls.get_user_subscription(db, user_id)

    @classmethod
    async def resume_subscription(
        cls, db: AsyncSession, user_id: uuid.UUID
    ) -> SubscriptionResponse:
        """Resume a subscription that was scheduled for period-end cancellation."""
        stmt = (
            select(Subscription)
            .where(
                Subscription.user_id == user_id,
                Subscription.status == SubscriptionStatus.ACTIVE,
                Subscription.cancel_at_period_end == True,
            )
            .options(selectinload(Subscription.product))
        )
        sub = (await db.execute(stmt)).scalar_one_or_none()
        if not sub:
            raise AppException(
                message="Aucun abonnement en attente d'annulation trouvé.",
                code="NO_CANCELLED_SUBSCRIPTION",
                status_code=404,
            )

        provider = get_mock_payment_provider() if sub.provider == "mock" else get_payment_provider()
        await provider.resume_subscription(sub.provider_subscription_id)

        sub.cancel_at_period_end = False
        await db.commit()
        await db.refresh(sub)
        return await cls.get_user_subscription(db, user_id)

    # ----------------------------------------------------
    # CREDITS & INVOICES (Backward-compatible)
    # ----------------------------------------------------

    @classmethod
    async def get_credit_balance(
        cls, db: AsyncSession, user_id: uuid.UUID
    ) -> CreditBalanceResponse:
        """Retrieve student credit balance and active grants."""
        now_utc = datetime.datetime.now(datetime.UTC)

        grants_stmt = (
            select(CreditGrant, CreditsService.referral_reward())
            .where(
                CreditGrant.user_id == user_id,
                CreditGrant.remaining_credits > 0,
                (CreditGrant.expires_at.is_(None) | (CreditGrant.expires_at > now_utc)),
            )
            .order_by(CreditGrant.expires_at.asc().nulls_last(), CreditGrant.id)
        )
        rows = (await db.execute(grants_stmt)).all()

        def eligible_balance(feature: str) -> int:
            return sum(
                grant.remaining_credits
                for grant, _ in rows
                if grant.allowed_features is None or feature in grant.allowed_features
            )

        return CreditBalanceResponse(
            user_id=user_id,
            balance=sum(grant.remaining_credits for grant, _ in rows),
            speaking_credits=eligible_balance("ai_speaking"),
            writing_credits=eligible_balance("ai_writing"),
            tutoring_hours=eligible_balance("teacher_lesson") / 10.0,
            active_grants=[
                CreditGrantResponse.model_validate(grant).model_copy(
                    update={"is_referral": is_referral}
                )
                for grant, is_referral in rows
            ],
        )

    @classmethod
    async def get_invoices(cls, db: AsyncSession, user_id: uuid.UUID) -> list[InvoiceResponse]:
        """Fetch past invoices derived from paid user orders."""
        stmt = (
            select(Order)
            .where(Order.user_id == user_id, Order.status == OrderStatus.PAID)
            .order_by(Order.paid_at.desc().nulls_last())
        )
        orders = list((await db.execute(stmt)).scalars().all())

        return [
            InvoiceResponse(
                id=o.order_number,
                amount_cents=o.total_cents,
                currency=o.currency.lower(),
                status="paid",
                created_at=o.paid_at or o.created_at,
                pdf_url=None,
            )
            for o in orders
        ]

    @classmethod
    async def get_orders(cls, db: AsyncSession, user_id: uuid.UUID) -> list[OrderResponse]:
        """Fetch all user orders with item details."""
        stmt = (
            select(Order)
            .where(Order.user_id == user_id)
            .order_by(Order.created_at.desc())
            .options(
                selectinload(Order.items).selectinload(OrderItem.product),
            )
        )
        orders = list((await db.execute(stmt)).scalars().all())
        responses: list[OrderResponse] = []
        for o in orders:
            items = [
                OrderItemResponse(
                    id=item.id,
                    product_id=item.product_id,
                    price_id=item.price_id,
                    quantity=item.quantity,
                    unit_price_cents=item.unit_price_cents,
                    total_price_cents=item.total_price_cents,
                    product_name=item.product.name if item.product else None,
                )
                for item in o.items
            ]
            responses.append(
                OrderResponse(
                    id=o.id,
                    order_number=o.order_number,
                    user_id=o.user_id,
                    status=o.status,
                    currency=o.currency,
                    subtotal_cents=o.subtotal_cents,
                    tax_cents=o.tax_cents,
                    total_cents=o.total_cents,
                    refunded_amount_cents=o.refunded_amount_cents,
                    provider=o.provider,
                    provider_order_reference=o.provider_order_reference,
                    paid_at=o.paid_at,
                    refunded_at=o.refunded_at,
                    created_at=o.created_at,
                    items=items,
                )
            )
        return responses
