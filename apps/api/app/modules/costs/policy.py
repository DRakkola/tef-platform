import datetime as dt

from app.core.config import settings
from app.core.exceptions import AppException
from app.integrations.payments.factory import configured_stripe_key
from app.modules.costs.models import Control


def initial():
    return {
        "stage": "closed_alpha",
        "live": False,
        "started": dt.datetime.now(dt.UTC).isoformat(),
        "targets": {"closed_alpha": 25, "invited_beta": 60, "paid_launch": None},
        "paused": [],
    }


async def release(db):
    row = await db.get(Control, "release")
    return row.value if row else initial()


def stripe_environment():
    key = configured_stripe_key() or ""
    if key.startswith(("sk_live_", "rk_live_")):
        return "live"
    if key.startswith(("sk_test_", "rk_test_")):
        return "sandbox"
    return "unknown"


async def payment_mode(db):
    state = await release(db)
    expected = "live" if state["live"] else "sandbox"
    if (
        settings.PAYMENT_PROVIDER != "stripe"
        and not state["live"]
        and settings.ENVIRONMENT in ("development", "testing")
    ):
        return "mock"
    if (
        settings.PAYMENT_PROVIDER != "stripe"
        or stripe_environment() != expected
        or (expected == "live" and not settings.BILLING_PRODUCTION_ENABLED)
    ):
        raise AppException(
            "Configuration de paiement incompatible avec la phase active.",
            "PAYMENT_MODE_MISMATCH",
            503,
        )
    return expected


async def enforce(db, feature, actor=None):
    state = await release(db)
    if feature in state["paused"] or (
        feature != "checkout"
        and ("ai" in state["paused"] or (actor and await db.get(Control, f"pause:{actor}")))
    ):
        raise AppException(
            "Cette fonctionnalité est temporairement suspendue.", "OPERATION_PAUSED", 503
        )
    return state


async def check_admission(db, user):
    """Prevent direct provider signups bypassing invitation redemption."""
    if settings.ENVIRONMENT in ("testing", "development"):
        return
    if user and (user.role.value != "student" or user.is_beta_user):
        return
    if (await release(db))["stage"] != "paid_launch":
        raise AppException(
            "Une invitation est nécessaire pour accéder à cette phase.", "INVITATION_REQUIRED", 403
        )
