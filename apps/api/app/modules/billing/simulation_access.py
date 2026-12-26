"""Quotes and reservations for simulation components, using the existing ledger."""

import datetime as dt
import uuid

from sqlalchemy import select

from app.core.config import settings
from app.core.exceptions import AppException
from app.modules.billing.credits_service import CreditsService
from app.modules.billing.learning_access import LearningAccess, utc
from app.modules.billing.learning_access_models import LearningReferralRedemption
from app.modules.billing.learning_pack import pack_subscription_end
from app.modules.billing.models import CreditConsumption, CreditGrant
from app.modules.billing.referral_catalog import (
    FULL_MOCK,
    RATES,
    REFERRAL_REDEMPTION,
    redemption_available,
)
from app.modules.billing.referral_redemptions import redeem

COMPONENT_FEATURE = {
    "comprehension": "mock_tests",
    "writing_a": "ai_writing",
    "writing_b": "ai_writing",
    "speaking": "ai_speaking",
}
WRITING_SCOPE = {"writing_a": "section_a", "writing_b": "section_b"}


async def component_decision(db, user, component, *, mixed=True):
    feature = "ai_oral_practice" if component == "speaking" else COMPONENT_FEATURE[component]
    scope = WRITING_SCOPE.get(component)
    decision = await LearningAccess.decision(
        db, user, feature, allow_referral=mixed or feature != "mock_tests", referral_scope=scope
    )
    if (
        component == "speaking"
        and not decision["unlimited"]
        and decision["remaining"] + decision["pack_remaining"] < 900
    ):
        decision["allowed"] = False
    referral_only = bool(
        scope == "section_b" and decision["included_scope"] == "section_a" and decision["remaining"]
    )
    if referral_only:
        decision["remaining"] = 0
        decision["allowed"] = decision["enabled"] and decision["referral_remaining"] > 0
    if not mixed and feature == "mock_tests" and settings.LEARNING_PAID_PACKAGES_ENABLED:
        from app.modules.users.models import UserRole

        if user.role != UserRole.ADMIN and not await LearningAccess.membership(db, user.id):
            decision["allowed"] = False
    return decision, referral_only


def quote_line(component, decision):
    source = (
        "unlimited"
        if decision["unlimited"]
        else "included"
        if decision["remaining"]
        else "pack"
        if decision["pack_remaining"]
        else "referral_allowance"
        if decision["referral_remaining"]
        else "wallet"
    )
    return {
        "component": component,
        "reserved_units": (900 if component == "speaking" else 1) if decision["allowed"] else 0,
        "unit": "seconds" if component == "speaking" else "activity",
        "period_basis": decision.get("included_cycle"),
        "_terms": [decision.get("period"), decision.get("entitlement_version")],
        "source": source if decision["allowed"] else "unavailable",
        "wallet_cost": decision["credit_cost"],
        "wallet_balance": decision["credit_balance"],
        "included_remaining": decision["remaining"],
        "pack_remaining": decision["pack_remaining"],
        "referral_remaining": decision["referral_remaining"],
        "reset_at": decision["reset_at"],
    }


async def reserve_components(db, user, references, *, bundle=False):
    """Reserve sequentially in one transaction to account for shared balances."""
    now = dt.datetime.now(dt.UTC)
    deadline = now.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(days=7)
    lines = []
    allowed = True
    if bundle:
        redemption = await redeem(db, user.id, FULL_MOCK, uuid.uuid4())
        deadline = min(deadline, utc(redemption.expires_at))
    for component, reference in references.items():
        feature = COMPONENT_FEATURE[component]
        decision, referral_only = await component_decision(db, user, component)
        lines.append(quote_line(component, decision))
        if not decision["allowed"]:
            allowed = False
            continue
        if component == "speaking":
            # The actual hold needs the session created by start_full.
            if decision["reset_at"]:
                deadline = min(deadline, utc(decision["reset_at"]))
            if decision["unlimited_until"]:
                deadline = min(deadline, utc(decision["unlimited_until"]))
            continue
        usage = await LearningAccess.consume(
            db,
            user,
            feature,
            reference,
            confirmed=True,
            reserve=True,
            referral_only=referral_only,
            referral_scope=WRITING_SCOPE.get(component),
        )
        if usage.referral_redemption_id:
            grant = await db.get(LearningReferralRedemption, usage.referral_redemption_id)
            if grant:
                deadline = min(deadline, utc(grant.expires_at))
        elif usage.credits:
            expiry = await db.scalar(
                select(CreditGrant.expires_at)
                .join(CreditConsumption, CreditConsumption.grant_id == CreditGrant.id)
                .where(
                    CreditConsumption.user_id == user.id,
                    CreditConsumption.reference_type == "learning_usage",
                    CreditConsumption.reference_id == f"{reference}:{usage.generation}",
                    CreditGrant.expires_at.is_not(None),
                )
                .order_by(CreditGrant.expires_at)
                .limit(1)
            )
            if expiry:
                deadline = min(deadline, utc(expiry))
        elif lines[-1]["source"] == "pack":
            end = await pack_subscription_end(db, user.id)
            if end:
                deadline = min(deadline, end)
        elif decision["reset_at"] and lines[-1]["source"] == "included":
            deadline = min(deadline, utc(decision["reset_at"]))
        elif lines[-1]["source"] == "unlimited" and decision["unlimited_until"]:
            deadline = min(deadline, utc(decision["unlimited_until"]))
    return allowed, lines, deadline if allowed else None


async def full_quote(db, user):
    references = {component: str(uuid.uuid4()) for component in COMPONENT_FEATURE}
    balance = await CreditsService.get_balance(db, user.id, REFERRAL_REDEMPTION)
    eligible_bundle = (
        settings.LEARNING_REFERRALS_ENABLED
        and balance >= RATES[FULL_MOCK][0]
        and redemption_available(FULL_MOCK)
    )
    for bundle in [False, True] if eligible_bundle else [False]:
        transaction = await db.begin_nested()
        try:
            allowed, lines, deadline = await reserve_components(db, user, references, bundle=bundle)
        except AppException as exc:
            if exc.status_code not in (402, 409):
                raise
            allowed, lines, deadline = False, [], None
        finally:
            await transaction.rollback()
        if allowed:
            return {
                "allowed": True,
                "lines": lines,
                "deadline": deadline,
                "referral_cost": RATES[FULL_MOCK][0] if bundle else 0,
                "referral_balance": balance,
            }
    return {
        "allowed": False,
        "lines": lines,
        "deadline": None,
        "referral_cost": 0,
        "referral_balance": balance,
    }
