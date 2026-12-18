"""Record an attempt before network I/O and append the receipt independently of business rollbacks."""

import asyncio
import datetime as dt
import time
import uuid
from contextlib import asynccontextmanager
from contextvars import ContextVar
from decimal import Decimal

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.core.database import async_session_factory
from app.modules.costs.models import ProviderAttempt, Receipt
from app.modules.costs.policy import enforce
from app.modules.users.models import User

logger = structlog.get_logger(__name__)
actor = ContextVar("cost_actor", default=("system", None, None))
worker_loop: ContextVar[asyncio.AbstractEventLoop | None] = ContextVar("worker_loop", default=None)
sessions: ContextVar[async_sessionmaker[AsyncSession] | None] = ContextVar(
    "cost_sessions", default=None
)


def identify(category, user_id, operation=None):
    return actor.set((category, user_id, str(operation) if operation else None))


# Published standard USD / million tokens. Persist the entire resolved rate on each receipt.
# https://aistudio.google.com/docs/pricing
def rates(model, day):
    sale = day < dt.date(2027, 1, 1)
    flash = ("0.75", "0.75", "3.75", None) if sale else ("1.5", "1.5", "7.5", None)
    catalog = {
        "gemini-3.5-flash": flash,
        "gemini-3.6-flash": flash,
        "gemini-3.8-flash": flash,
        "gemini-3.8-live": ("0.75", "3", "4.5", "12"),
        "gemini-3.5-transcribe": (None, "2", "12", None),
        "gemini-3.5-transcribe-live": (None, "3.5", "21", None),
        "gemini-3.8-flash-lite-tts": ("0.5", None, None, "6") if sale else ("1", None, None, "12"),
        "gemini-3.8-flash-tts": ("0.5", None, None, "9") if sale else ("1", None, None, "18"),
    }
    return dict(
        zip(
            ("input", "audio_in", "output", "audio_out"),
            catalog.get(model, (None,) * 4),
            strict=True,
        )
    )


def counts(data, model):
    u = data.get("usageMetadata") or data.get("usage") or {}

    def parts(prefix, legacy):
        total = u.get(
            legacy + "TokenCount", u.get("total_" + prefix + "_tokens", u.get(prefix + "_tokens"))
        )
        details = u.get(legacy + "TokensDetails") or u.get(prefix + "_tokens_by_modality") or []
        audio = sum(
            int(p.get("tokenCount", p.get("tokens", 0)))
            for p in details
            if str(p.get("modality")).lower() == "audio"
        )
        if total is None:
            return None
        if not details:
            if ("transcribe" in model and prefix == "input") or (
                "tts" in model and prefix == "output"
            ):
                audio = total
            elif "live" in model and total and "transcribe" not in model:
                return None
        if audio > total or audio < 0:
            return None
        return int(total) - audio, int(audio)

    inp = parts("input", "prompt")
    out = parts("output", "response" if "responseTokenCount" in u else "candidates")
    if inp is None or out is None:
        # Retain reported totals even when a modality split is unavailable.
        return {
            label: int(u[key])
            for label, key in [
                ("unclassified_input", "promptTokenCount"),
                ("unclassified_output", "responseTokenCount"),
                ("unclassified_candidates", "candidatesTokenCount"),
                ("unclassified_thinking", "thoughtsTokenCount"),
            ]
            if u.get(key) is not None
        }
    cached = (
        u.get("cachedContentTokenCount") or u.get("total_cached_tokens") or u.get("cached_tokens")
    )
    return {
        **({"cached": int(cached)} if cached else {}),
        "input": inp[0],
        "audio_in": inp[1],
        "output": out[0],
        "audio_out": out[1],
        "thinking": int(u.get("thoughtsTokenCount", u.get("total_thought_tokens", 0))),
    }


def price(tokens, prices):
    if not tokens or not any(tokens.values()):
        return None
    total = Decimal(0)
    for key, value in tokens.items():
        unit = prices.get("output" if key == "thinking" else key)
        if value and (unit is None or value < 0):
            return None
        total += Decimal(unit or 0) * value
    return total / 1000000


def text_estimate(model: str, prompt: int, completion: int) -> float:
    """Legacy numeric display field only. Unknowns stay unpriced in the authoritative ledger."""
    prices = rates(model.removeprefix("models/"), dt.datetime.now(dt.UTC).date())
    return float(price({"input": prompt, "output": completion}, prices) or 0)


async def begin(model, feature):
    factory = sessions.get()
    if factory is None and settings.ENVIRONMENT == "testing":
        return None
    category, user, operation = actor.get()
    now = dt.datetime.now(dt.UTC)
    async with (factory or async_session_factory)() as db:
        group = (
            "ai_writing"
            if feature == "writing"
            else "ai_speaking"
            if feature.startswith("oral") and not feature.endswith("_test")
            else "generation"
        )
        state = await enforce(db, group, user)
        # An administrator can also exercise the student-facing workflows.
        if category == "student" and user:
            role = await db.scalar(select(User.role).where(User.id == user))
            if role:
                category = role.value
        plan = "free" if category == "student" else "internal"
        environment = "live" if state["live"] else "sandbox"
        if category == "student" and user:
            from app.modules.billing.learning_access import LearningAccess

            sub = await LearningAccess.membership(db, user)
            if sub:
                plan = sub.product.sku
                environment = sub.payment_environment
            if operation:
                previous = (
                    await db.execute(
                        select(ProviderAttempt.plan, ProviderAttempt.environment)
                        .where(
                            ProviderAttempt.actor_id == user, ProviderAttempt.operation == operation
                        )
                        .order_by(ProviderAttempt.performed_at)
                        .limit(1)
                    )
                ).first()
                if previous:
                    plan, environment = previous
                else:
                    from app.modules.billing.learning_access_models import LearningUsage
                    from app.modules.billing.models import Product, Subscription

                    try:
                        target = uuid.UUID(operation)
                    except ValueError:
                        target = None
                    if target:
                        period = await db.scalar(
                            select(LearningUsage.period)
                            .where(
                                LearningUsage.user_id == user,
                                LearningUsage.target_id == target,
                                LearningUsage.feature.in_(["ai_writing", "ai_oral_practice"]),
                                LearningUsage.status.in_(["reserved", "consumed"]),
                            )
                            .order_by(LearningUsage.created_at.desc())
                            .limit(1)
                        )
                        if period and period.startswith("s:"):
                            paid = (
                                await db.execute(
                                    select(Product.sku, Subscription.payment_environment)
                                    .join(Subscription, Subscription.product_id == Product.id)
                                    .where(
                                        Subscription.user_id == user,
                                        Subscription.id == uuid.UUID(period.split(":")[1]),
                                    )
                                )
                            ).first()
                            if paid:
                                plan, environment = paid
                        elif period:
                            plan = "free"
        row = ProviderAttempt(
            id=uuid.uuid4(),
            actor_id=user,
            category=category,
            operation=operation or uuid.uuid4().hex,
            feature=feature,
            model=model.removeprefix("models/"),
            plan=plan,
            environment=environment,
            stage=state["stage"],
            performed_at=now,
        )
        db.add(row)
        await db.commit()
        return row


async def finish(row, start, data, outcome="ok", seconds=None):
    if row is None:
        return
    try:
        prices = rates(row.model, row.performed_at.date())
        tokens = counts(data, row.model)
        async with (sessions.get() or async_session_factory)() as db:
            if not await db.get(Receipt, row.id):
                db.add(
                    Receipt(
                        attempt_id=row.id,
                        latency_ms=round((time.monotonic() - start) * 1000),
                        outcome=outcome,
                        tokens=tokens,
                        prices=prices,
                        usd=price(tokens, prices),
                        audio_seconds=seconds,
                    )
                )
                await db.commit()
    except Exception:  # noqa: BLE001 - preserve completed provider work on telemetry failures
        # Missing receipts stay visible. Never repeat a paid operation to repair telemetry.
        logger.error("provider_receipt_missing", attempt_id=str(row.id))


@asynccontextmanager
async def measure(model, feature):
    row = await begin(model, feature)
    start = time.monotonic()
    data = {}
    try:
        yield data
    except BaseException:
        await finish(row, start, data, "failed")
        raise
    else:
        await finish(row, start, data)


async def post(client, model, feature, *args, **kwargs):
    row = await begin(model, feature)
    start = time.monotonic()
    try:
        result = await client.post(*args, **kwargs)
        if isinstance(getattr(result, "status_code", None), int) and result.status_code >= 400:
            await finish(row, start, {}, "failed")
        else:
            await finish(row, start, result.json())
        return result
    except BaseException:
        await finish(row, start, {}, "failed")
        raise


class Stream:
    """Append final turn snapshots only. Disconnections remain visible as incomplete."""

    def __init__(self, model, feature):
        self.model, self.feature = model, feature
        self.pending = {}
        self.row = None
        self.started = time.monotonic()
        self.seconds = 0.0

    async def start(self):
        if self.row is not None:
            await self.end()
        self.row = await begin(self.model, self.feature)
        self.started = time.monotonic()

    async def event(self, event):
        if event.get("usageMetadata"):
            self.pending = {"usageMetadata": event["usageMetadata"]}
        c = event.get("serverContent") or {}
        if c.get("turnComplete") or (
            self.feature == "oral_stt" and self.pending and "inputTranscription" in c
        ):
            await self.end("ok")

    async def end(self, outcome="interrupted"):
        if self.row:
            await finish(self.row, self.started, self.pending, outcome, self.seconds or None)
        self.row = None
        self.pending = {}
        self.seconds = 0


def sync_bridge(loop, coro):
    # Listening synthesis runs in asyncio.to_thread, the DB belongs to the worker loop.
    return asyncio.run_coroutine_threadsafe(coro, loop).result()
