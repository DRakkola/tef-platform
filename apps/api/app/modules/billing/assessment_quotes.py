"""Short-lived quote confirmations for the existing component allowance policy."""

import datetime as dt
import hashlib
import hmac
import json
import secrets
from typing import Any

from app.core.config import settings
from app.core.exceptions import AppException

TTL_SECONDS = 300
POLICY = "component-allowances-v1"


def confirmation_id(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def signature(user_id, quote, content, prefix):
    payload = json.dumps(
        [
            POLICY,
            settings.LEARNING_PAID_PACKAGES_ENABLED,
            settings.LEARNING_REFERRALS_ENABLED,
            str(user_id),
            prefix,
            quote,
            content,
        ],
        default=str,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hmac.new(settings.SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()[:40]


def bind_quote(user_id, quote: dict[str, Any], content, confirmation: str | None = None):
    """Keep the existing 64-hex wire format. Persist only the accepted token's digest."""
    now = int(dt.datetime.now(dt.UTC).timestamp())
    if not quote["allowed"]:
        if confirmation is not None:
            raise changed()
        return {"quote_key": None, "quote_expires_at": None}
    if confirmation is None:
        expiry = now + TTL_SECONDS
        if quote.get("deadline"):
            expiry = min(expiry, int(quote["deadline"].timestamp()))
        prefix = f"{expiry:08x}" + secrets.token_hex(8)
    else:
        prefix = confirmation[:24]
        try:
            expiry = int(prefix[:8], 16)
        except ValueError:
            raise changed() from None
    key = prefix + signature(user_id, quote, content, prefix)
    if confirmation is not None and (not hmac.compare_digest(key, confirmation) or expiry <= now):
        raise changed()
    return {"quote_key": key, "quote_expires_at": dt.datetime.fromtimestamp(expiry, dt.UTC)}


def changed():
    return AppException(
        "Devis expiré ou modifié. Vérifiez les conditions avant de démarrer.",
        "SIMULATION_QUOTE_CHANGED",
        409,
    )
