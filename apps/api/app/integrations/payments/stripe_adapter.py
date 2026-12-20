"""Stripe payment provider adapter using official Stripe SDK."""

import datetime
from typing import cast

import stripe
from stripe.params.checkout import SessionCreateParams

from app.core.exceptions import AppException
from app.integrations.payments.base import (
    CheckoutSessionParams,
    CheckoutSessionResult,
    PaymentProvider,
    PaymentResult,
    RefundResult,
    SubscriptionResult,
    WebhookEventPayload,
)


class StripePaymentProvider(PaymentProvider):
    """Production adapter for Stripe hosted checkout, webhooks, and subscription lifecycle."""

    def __init__(self, api_key: str, webhook_secret: str) -> None:
        self.webhook_secret = webhook_secret
        self.client = stripe.StripeClient(api_key)

    async def create_checkout_session(self, params: CheckoutSessionParams) -> CheckoutSessionResult:
        try:
            line_items = [
                {
                    "price_data": {
                        "currency": params.currency.lower(),
                        "product_data": {
                            "name": params.product_name,
                        },
                        "unit_amount": params.amount_cents,
                        **(
                            {"recurring": {"interval": params.billing_interval}}
                            if params.mode == "subscription"
                            else {}
                        ),
                    },
                    "quantity": 1,
                }
            ]

            if params.provider_price_id:
                price = await self.client.v1.prices.retrieve_async(params.provider_price_id)
                recurring = price.recurring
                matches_mode = (
                    recurring is not None
                    and recurring.interval == params.billing_interval
                    and recurring.interval_count == 1
                    if params.mode == "subscription"
                    else recurring is None
                )
                if (
                    not price.active
                    or price.unit_amount != params.amount_cents
                    or price.currency != params.currency.lower()
                    or not matches_mode
                ):
                    raise AppException(
                        "Le tarif Stripe ne correspond pas à la formule.",
                        "PAYMENT_UNAVAILABLE",
                        503,
                    )
                line_items = [{"price": params.provider_price_id, "quantity": 1}]

            checkout_params: dict[str, object] = {
                "line_items": line_items,
                "integration_identifier": "tef-checkout-qhjrmcva",
                **(
                    {
                        "managed_payments": {"enabled": False},
                        "adaptive_pricing": {"enabled": False},
                    }
                    if params.provider_price_id or params.fixed_currency
                    else {}
                ),
                "mode": params.mode,
                "success_url": params.success_url,
                "cancel_url": params.cancel_url,
                "client_reference_id": params.client_reference_id,
                "customer_email": params.user_email,
                "metadata": {
                    **params.metadata,
                    "user_id": str(params.user_id),
                    "product_id": str(params.product_id),
                    "price_id": str(params.price_id),
                },
            }
            session = await self.client.v1.checkout.sessions.create_async(
                cast(SessionCreateParams, checkout_params)
            )

            return CheckoutSessionResult(
                session_id=session.id,
                checkout_url=session.url or "",
                provider="stripe",
                status=session.status or "open",
                amount_total=session.amount_total or params.amount_cents,
                currency=session.currency or params.currency.lower(),
                payment_intent_id=session.payment_intent
                if isinstance(session.payment_intent, str)
                else None,
                subscription_id=session.subscription
                if isinstance(session.subscription, str)
                else None,
                customer_id=session.customer if isinstance(session.customer, str) else None,
                metadata=session.metadata.to_dict() if session.metadata else {},
            )
        except stripe.StripeError as err:
            raise AppException(
                message="Le paiement est temporairement indisponible.",
                code="PAYMENT_PROVIDER_ERROR",
                status_code=502,
            ) from err

    async def create_payment_method_session(self, customer_id: str, return_url: str) -> str:
        try:
            session = await self.client.v1.billing_portal.sessions.create_async(
                {
                    "customer": customer_id,
                    "return_url": return_url,
                    "locale": "fr",
                    "flow_data": {
                        "type": "payment_method_update",
                        "after_completion": {
                            "type": "redirect",
                            "redirect": {"return_url": return_url},
                        },
                    },
                }
            )
        except stripe.StripeError as err:
            raise AppException(
                "La gestion du moyen de paiement est temporairement indisponible.",
                "PAYMENT_PROVIDER_ERROR",
                502,
            ) from err
        return session.url

    async def retrieve_checkout_session(self, session_id: str) -> CheckoutSessionResult:
        try:
            session = await self.client.v1.checkout.sessions.retrieve_async(session_id)
            return CheckoutSessionResult(
                session_id=session.id,
                checkout_url=session.url or "",
                provider="stripe",
                status=session.status or "unknown",
                amount_total=session.amount_total or 0,
                currency=session.currency or "eur",
                payment_intent_id=session.payment_intent
                if isinstance(session.payment_intent, str)
                else None,
                subscription_id=session.subscription
                if isinstance(session.subscription, str)
                else None,
                customer_id=session.customer if isinstance(session.customer, str) else None,
                metadata=session.metadata.to_dict() if session.metadata else {},
            )
        except stripe.StripeError as err:
            raise AppException(
                message="Le paiement est temporairement indisponible.",
                code="PAYMENT_PROVIDER_ERROR",
                status_code=502,
            ) from err

    async def expire_checkout_session(self, session_id: str) -> str:
        try:
            session = await self.client.v1.checkout.sessions.expire_async(session_id)
        except stripe.InvalidRequestError:
            # Stripe rejects expiry if the session closed while the request was in flight.
            return (await self.retrieve_checkout_session(session_id)).status
        except stripe.StripeError as err:
            raise AppException(
                "L’ancien paiement n’a pas pu être fermé. Réessayez dans un instant.",
                "PAYMENT_PROVIDER_ERROR",
                502,
            ) from err
        return session.status or "unknown"

    async def cancel_subscription(
        self, provider_sub_id: str, at_period_end: bool = True
    ) -> SubscriptionResult:
        try:
            if at_period_end:
                sub = await self.client.v1.subscriptions.update_async(
                    provider_sub_id, {"cancel_at_period_end": True}
                )
            else:
                sub = await self.client.v1.subscriptions.cancel_async(provider_sub_id)

            return self._format_subscription(sub)
        except stripe.StripeError as err:
            raise AppException(
                message="Le paiement est temporairement indisponible.",
                code="PAYMENT_PROVIDER_ERROR",
                status_code=502,
            ) from err

    async def resume_subscription(self, provider_sub_id: str) -> SubscriptionResult:
        try:
            sub = await self.client.v1.subscriptions.update_async(
                provider_sub_id, {"cancel_at_period_end": False}
            )
            return self._format_subscription(sub)
        except stripe.StripeError as err:
            raise AppException(
                message="Le paiement est temporairement indisponible.",
                code="PAYMENT_PROVIDER_ERROR",
                status_code=502,
            ) from err

    async def get_subscription(self, provider_sub_id: str) -> SubscriptionResult:
        try:
            sub = await self.client.v1.subscriptions.retrieve_async(provider_sub_id)
            return self._format_subscription(sub)
        except stripe.StripeError as err:
            raise AppException(
                message="Le paiement est temporairement indisponible.",
                code="PAYMENT_PROVIDER_ERROR",
                status_code=502,
            ) from err

    async def create_refund(
        self, payment_ref: str, amount_cents: int, reason: str = "requested_by_customer"
    ) -> RefundResult:
        try:
            refund = await self.client.v1.refunds.create_async(
                {
                    "payment_intent": payment_ref,
                    "amount": amount_cents,
                    "reason": reason
                    if reason in ("duplicate", "fraudulent", "requested_by_customer")
                    else "requested_by_customer",
                }
            )
            return RefundResult(
                refund_id=refund.id,
                payment_reference=payment_ref,
                amount_cents=refund.amount or amount_cents,
                currency=refund.currency or "eur",
                status=refund.status or "succeeded",
                reason=refund.reason,
            )
        except stripe.StripeError as err:
            raise AppException(
                message="Le paiement est temporairement indisponible.",
                code="PAYMENT_PROVIDER_ERROR",
                status_code=502,
            ) from err

    def verify_webhook(self, raw_body: bytes, signature_header: str) -> WebhookEventPayload:
        try:
            event = stripe.Webhook.construct_event(
                payload=raw_body,
                sig_header=signature_header,
                secret=self.webhook_secret,
            )
            # Stripe decodes invoice price strings as Decimal. Keep them as strings in JSON.
            raw_payload = event.to_dict(for_json=True)

            created_ts = getattr(
                event, "created", int(datetime.datetime.now(datetime.UTC).timestamp())
            )
            created_at = datetime.datetime.fromtimestamp(created_ts, tz=datetime.UTC)

            return WebhookEventPayload(
                provider="stripe",
                event_id=event.id,
                event_type=event.type,
                created_at=created_at,
                data=raw_payload.get("data", {}).get("object", {}),
                raw_payload=raw_payload,
            )
        except (stripe.SignatureVerificationError, ValueError) as err:
            raise AppException(
                message=f"Invalid webhook signature: {err!s}",
                code="INVALID_WEBHOOK_SIGNATURE",
                status_code=400,
            ) from err

    async def retrieve_payment(self, payment_id: str) -> PaymentResult:
        try:
            pi = await self.client.v1.payment_intents.retrieve_async(payment_id)
            created_at = (
                datetime.datetime.fromtimestamp(pi.created, tz=datetime.UTC)
                if getattr(pi, "created", None)
                else None
            )
            return PaymentResult(
                payment_id=pi.id,
                amount_cents=pi.amount or 0,
                currency=pi.currency or "eur",
                status=pi.status or "unknown",
                paid_at=created_at,
            )
        except stripe.StripeError as err:
            raise AppException(
                message="Le paiement est temporairement indisponible.",
                code="PAYMENT_PROVIDER_ERROR",
                status_code=502,
            ) from err

    @staticmethod
    def _format_subscription(sub: stripe.Subscription) -> SubscriptionResult:
        data = sub.to_dict()
        items = data.get("items", {}).get("data", [])
        item = items[0] if items else {}
        period_start = item.get("current_period_start") or data.get("current_period_start")
        period_end = item.get("current_period_end") or data.get("current_period_end")
        if period_start is None or period_end is None:
            raise AppException("Période Stripe indisponible.", "PAYMENT_PROVIDER_ERROR", 502)
        cancelled_at = data.get("canceled_at")
        customer = data.get("customer")

        return SubscriptionResult(
            provider_subscription_id=data["id"],
            provider_customer_id=customer if isinstance(customer, str) else None,
            status=data.get("status") or "active",
            current_period_start=datetime.datetime.fromtimestamp(period_start, tz=datetime.UTC),
            current_period_end=datetime.datetime.fromtimestamp(period_end, tz=datetime.UTC),
            cancel_at_period_end=bool(data.get("cancel_at_period_end")),
            cancelled_at=datetime.datetime.fromtimestamp(cancelled_at, tz=datetime.UTC)
            if cancelled_at
            else None,
            metadata=data.get("metadata") or {},
        )
