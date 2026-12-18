"""Administrative operations. Public clients only receive the current stage and payment mode."""

import datetime as dt
import uuid
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import AppException
from app.modules.admin.models import AuditEvent
from app.modules.auth.dependencies import require_role, verify_csrf_if_cookie
from app.modules.billing.enums import SubscriptionStatus
from app.modules.billing.learning_access import LearningAccess
from app.modules.billing.learning_catalog import LEARNING_PLAN_SKUS
from app.modules.billing.models import Product, Subscription
from app.modules.costs.models import Control, Entry
from app.modules.costs.models import ProviderAttempt as A
from app.modules.costs.models import Receipt as R
from app.modules.costs.policy import release, stripe_environment
from app.modules.costs.reports import economics, totals, window
from app.modules.users.models import User, UserRole

DB = Annotated[AsyncSession, Depends(get_db)]
Admin = Annotated[User, Depends(require_role(UserRole.ADMIN))]
Page = Annotated[int, Query(ge=1, le=1000000)]
write = [Depends(verify_csrf_if_cookie)]
router = APIRouter(
    prefix="/admin/operations",
    tags=["Operations"],
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)
public = APIRouter()
Stage = Literal["closed_alpha", "invited_beta", "paid_launch"]
Feature = Literal["ai", "generation", "ai_writing", "ai_speaking", "checkout"]


class PublicState(BaseModel):
    stage: Stage
    live: bool


@public.get("/system/release")
async def public_state(db: DB) -> PublicState:
    return PublicState.model_validate(await release(db))


class Change(PublicState):
    target: float | None = Field(None, gt=0, le=1000000)
    paused: list[Feature] = Field(max_length=5)
    revision: int = Field(ge=0)


class State(Change):
    started: str
    targets: dict[str, float | None]
    students: int
    subscriptions: int
    stripe: str
    alerts: list[str]
    synced: str | None
    sync_error: bool


@router.get("/release")
async def state(db: DB) -> State:
    s = await release(db)
    sync = await db.get(Control, "billing_sync")
    warnings = await db.get(Control, "alerts")
    return State(
        **{**s, "revision": s.get("revision", 0)},
        target=s["targets"][s["stage"]],
        students=await db.scalar(
            select(func.count(User.id)).where(
                User.role == UserRole.STUDENT, User.is_active.is_(True)
            )
        )
        or 0,
        subscriptions=await db.scalar(
            select(func.count(func.distinct(Subscription.user_id)))
            .join(Product, Product.id == Subscription.product_id)
            .where(
                Product.sku.in_(LEARNING_PLAN_SKUS),
                Subscription.current_period_start <= dt.datetime.now(dt.UTC),
                Subscription.status == SubscriptionStatus.ACTIVE,
                Subscription.current_period_end > dt.datetime.now(dt.UTC),
            )
        )
        or 0,
        stripe=stripe_environment(),
        alerts=warnings.value["items"] if warnings else [],
        synced=sync.value.get("last") if sync else None,
        sync_error=bool(sync and sync.value.get("error")),
    )


def audit(db, admin, kind, payload, entity=None):
    db.add(
        AuditEvent(
            actor_user_id=admin.id,
            action="update",
            entity_type=kind,
            entity_id=entity,
            payload=payload,
        )
    )


@router.put("/release", dependencies=write)
async def configure(change: Change, db: DB, admin: Admin) -> State:
    row = await db.get(Control, "release", with_for_update=True)
    old = row.value if row else await release(db)
    stages = ["closed_alpha", "invited_beta", "paid_launch"]
    if change.revision != old.get("revision", 0) or stages.index(change.stage) - stages.index(
        old["stage"]
    ) not in (0, 1):
        raise AppException("Actualisez la phase avant de continuer.", "STAGE_CONFLICT", 409)
    if (
        (old["live"] and not change.live)
        or (change.live and change.stage == "closed_alpha")
        or (change.stage == "paid_launch" and not change.live)
    ):
        raise AppException("Phase et mode de paiement incompatibles.", "INVALID_PHASE", 409)
    if change.live and not old["live"]:
        if not (
            settings.BILLING_PRODUCTION_ENABLED
            and settings.PAYMENT_PROVIDER == "stripe"
            and stripe_environment() == "live"
            and settings.STRIPE_WEBHOOK_SECRET
            and all(settings.STRIPE_LEARNING_PRICE_IDS.get(sku) for sku in LEARNING_PLAN_SKUS)
        ):
            raise AppException(
                "Vérifiez la configuration Stripe réelle et les trois tarifs.",
                "LIVE_NOT_READY",
                409,
            )
        active = Subscription.status.in_(
            [
                SubscriptionStatus.ACTIVE,
                SubscriptionStatus.TRIALING,
                SubscriptionStatus.PAST_DUE,
                SubscriptionStatus.PAUSED,
                SubscriptionStatus.INCOMPLETE,
            ]
        )
        if await db.scalar(
            select(Subscription.id)
            .where(active, Subscription.payment_environment == "unknown")
            .limit(1)
        ):
            raise AppException(
                "Vérifiez les anciens abonnements sans environnement.", "UNKNOWN_SUBSCRIPTIONS", 409
            )
        await db.execute(
            update(Subscription)
            .where(active, Subscription.payment_environment.in_(["sandbox", "mock"]))
            .values(status=SubscriptionStatus.EXPIRED)
        )
    targets = {**old["targets"], change.stage: change.target}
    new = {
        **old,
        "targets": targets,
        "stage": change.stage,
        "live": change.live,
        "paused": change.paused,
        "revision": change.revision + 1,
    }
    await db.merge(Control(key="release", value=new))
    audit(db, admin, "release", {"before": old, "after": new})
    await db.flush()
    return await state(db)


class Period(BaseModel):
    start: dt.date
    end: dt.date

    @model_validator(mode="after")
    def valid(self):
        if not 0 <= (self.end - self.start).days <= 365 or self.end.year > 2100:
            raise ValueError("Sélectionnez une période de 1 à 366 jours.")
        return self


Dates = Annotated[Period, Query()]


class Summary(BaseModel):
    totals: dict[str, float | None]
    plans: list[dict[str, str | float | None]]


@router.get("/summary")
async def summary(db: DB, period: Dates) -> Summary:
    return Summary(
        totals=await totals(db, period.start, period.end),
        plans=await economics(db, period.start, period.end),
    )


class DailyUsage(BaseModel):
    attempts: int = 0
    student: Decimal = Decimal(0)
    admin: Decimal = Decimal(0)
    other: Decimal = Decimal(0)
    incomplete: int = 0


class UsageTrend(BaseModel):
    daily: dict[dt.date, DailyUsage]
    previous: DailyUsage


@router.get("/trend")
async def trend(db: DB, period: Dates) -> UsageTrend:
    """Bounded dashboard series and the preceding equal-length period, without request details."""
    start, end = window(period.start, period.end)
    earliest = dt.datetime.min.replace(tzinfo=dt.UTC)
    previous = start - min(end - start, start - earliest)
    day = func.date(A.performed_at)
    rows = await db.execute(
        select(day, A.category, func.count(), func.sum(R.usd), func.count(R.usd))
        .outerjoin(R, A.id == R.attempt_id)
        .where(A.performed_at >= previous, A.performed_at < end)
        .group_by(day, A.category)
    )
    result = UsageTrend(daily={}, previous=DailyUsage())
    for stamp, category, count, cost, priced in rows:
        date = dt.date.fromisoformat(str(stamp))
        bucket = (
            result.previous if date < period.start else result.daily.setdefault(date, DailyUsage())
        )
        bucket.attempts += count
        bucket.incomplete += count - priced
        if category == "student":
            bucket.student += cost or Decimal(0)
        elif category == "admin":
            bucket.admin += cost or Decimal(0)
        else:
            bucket.other += cost or Decimal(0)
    return result


class Filters(Period):
    page: int = Field(1, ge=1, le=1000000)
    actor: uuid.UUID | None = None
    plan: str | None = Field(None, max_length=64)
    feature: str | None = Field(None, max_length=64)
    model: str | None = Field(None, max_length=128)
    environment: str | None = Field(None, max_length=16)
    category: str | None = Field(None, max_length=24)
    outcome: str | None = Field(None, max_length=24)
    operation: str | None = Field(None, max_length=120)


class Item(BaseModel):
    id: uuid.UUID
    performed_at: dt.datetime
    actor_id: uuid.UUID | None
    email: str | None
    feature: str
    category: str
    plan: str
    model: str
    operation: str
    environment: str
    stage: str
    tokens: dict[str, int] | None
    usd: Decimal | None
    latency_ms: int | None
    audio_seconds: float | None
    outcome: str | None


class Ledger(BaseModel):
    items: list[Item]
    total: int
    usd: Decimal
    incomplete: int
    trend: list[tuple[dt.date, Decimal]]


@router.get("/usage")
async def usage(db: DB, filters: Annotated[Filters, Query()]) -> Ledger:
    lo, hi = window(filters.start, filters.end)
    where = [A.performed_at >= lo, A.performed_at < hi]
    for field, value in filters.model_dump(
        exclude_none=True, exclude={"start", "end", "page"}
    ).items():
        if field == "outcome":
            where.append(R.usd.is_(None) if value == "incomplete" else R.outcome == value)
        else:
            column = A.actor_id if field == "actor" else getattr(A, field)
            where.append(
                column.ilike(f"%{value}%") if field in ("model", "feature") else column == value
            )

    def query(*cols):
        return select(*cols).select_from(A).outerjoin(R, A.id == R.attempt_id).where(*where)

    total, cost, known = (
        await db.execute(query(func.count(), func.sum(R.usd), func.count(R.usd)))
    ).one()
    day = func.date(A.performed_at)
    trend = await db.execute(
        query(day, func.coalesce(func.sum(R.usd), 0)).group_by(day).order_by(day)
    )
    rows = await db.execute(
        query(
            A.id,
            A.performed_at,
            A.actor_id,
            User.email,
            A.feature,
            A.category,
            A.plan,
            A.model,
            A.operation,
            A.environment,
            A.stage,
            R.tokens,
            R.usd,
            R.latency_ms,
            R.audio_seconds,
            R.outcome,
        )
        .outerjoin(User, A.actor_id == User.id)
        .order_by(A.performed_at.desc(), A.id)
        .offset((filters.page - 1) * 25)
        .limit(25)
    )
    return Ledger(
        items=[Item(**r) for r in rows.mappings()],
        total=total,
        usd=cost or Decimal(0),
        incomplete=total - known,
        trend=[tuple(r) for r in trend],
    )


class Student(BaseModel):
    id: uuid.UUID
    email: str
    active: bool
    paused: bool
    cohort: uuid.UUID | None
    invited: bool
    plan: str
    mode: str
    renews: dt.datetime | None
    usd: Decimal


class Directory(BaseModel):
    items: list[Student]
    total: int


@router.get("/students")
async def students(
    db: DB, page: Page = 1, q: Annotated[str, Query(max_length=120)] = ""
) -> Directory:
    stmt = select(User).where(User.role == UserRole.STUDENT, User.email.ilike(f"%{q}%"))
    result = []
    for u in await db.scalars(stmt.order_by(User.email).offset((page - 1) * 20).limit(20)):
        sub = await LearningAccess.membership(db, u.id)
        cost = await db.scalar(
            select(func.sum(R.usd)).join(A, A.id == R.attempt_id).where(A.actor_id == u.id)
        )
        result.append(
            Student(
                id=u.id,
                email=u.email,
                active=u.is_active,
                paused=bool(await db.get(Control, f"pause:{u.id}")),
                cohort=u.beta_cohort_id,
                invited=u.is_beta_user,
                plan=sub.product.sku if sub else "free",
                mode=sub.payment_environment if sub else "—",
                renews=sub.current_period_end if sub else None,
                usd=cost or Decimal(0),
            )
        )
    return Directory(
        items=result, total=await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    )


class StudentHistory(BaseModel):
    history: list[tuple[str, str, str, dt.datetime, dt.datetime]]
    balances: dict[str, dict[str, int | str | None]]


@router.get("/students/{uid}")
async def history(uid: uuid.UUID, db: DB, page: Page = 1) -> StudentHistory:
    user = await db.get(User, uid)
    if not user or user.role != UserRole.STUDENT:
        raise AppException("Élève introuvable.", "NOT_FOUND", 404)
    rows = await db.execute(
        select(
            Product.sku,
            Subscription.status,
            Subscription.payment_environment,
            Subscription.current_period_start,
            Subscription.current_period_end,
        )
        .join(Product, Subscription.product_id == Product.id)
        .where(Subscription.user_id == uid)
        .order_by(Subscription.current_period_start.desc())
        .offset((page - 1) * 20)
        .limit(20)
    )
    balances = {}
    for feature in ("ai_oral_practice", "ai_writing", "mock_tests", "exercises"):
        access = await LearningAccess.decision(db, user, feature)
        balances[feature] = {
            k: access[k]
            for k in ("remaining", "included_limit", "pack_remaining", "referral_remaining")
        }
        balances[feature]["reset_at"] = (
            access["reset_at"].isoformat() if access["reset_at"] else None
        )
    return StudentHistory(history=[tuple(r) for r in rows], balances=balances)


class AccessChange(BaseModel):
    action: Literal["suspend", "restore", "pause", "resume"]


@router.patch("/students/{uid}", dependencies=write)
async def access(uid: uuid.UUID, change: AccessChange, db: DB, admin: Admin) -> AccessChange:
    u = await db.get(User, uid, with_for_update=True)
    if not u or u.role != UserRole.STUDENT:
        raise AppException("Élève introuvable.", "NOT_FOUND", 404)
    if change.action in ("pause", "resume"):
        key = f"pause:{uid}"
        if change.action == "pause":
            await db.merge(Control(key=key, value={"paused": True}))
        elif flag := await db.get(Control, key):
            await db.delete(flag)
    else:
        u.is_active = change.action == "restore"
    audit(db, admin, "student_access", change.model_dump(), uid)
    return change


class Expense(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")
    kind: Literal["expense", "monthly", "google", "topup", "fx"]
    reference: str = Field(min_length=1, max_length=120, pattern=r"^[a-zA-Z0-9_.-]+$")
    label: str = Field(min_length=1, max_length=120)
    day: dt.date
    through: dt.date | None = None
    currency: str = Field(pattern="^[A-Z]{3}$")
    amount: Decimal = Field(gt=-(10**12), lt=10**12, decimal_places=9)
    rate: Decimal = Field(gt=0, lt=10000, decimal_places=9)

    @model_validator(mode="after")
    def valid(self):
        if (
            (self.amount < 0 and self.kind != "google")
            or self.currency == "USD"
            and self.rate != 1
            or (self.through and (self.kind != "monthly" or self.through < self.day))
        ):
            raise ValueError("Taux ou date de fin incorrect.")
        if self.day.year < 2000 or self.day.year > 2100:
            raise ValueError("Date hors limites.")
        return self


class Batch(BaseModel):
    items: list[Expense] = Field(min_length=1, max_length=500)


class Saved(BaseModel):
    count: int


@router.post("/entries", dependencies=write)
async def add_entries(batch: Batch, db: DB, admin: Admin) -> Saved:
    from sqlalchemy.exc import IntegrityError

    try:
        async with db.begin_nested():
            for item in batch.items:
                data = item.model_dump()
                if item.reference.startswith(("google.", "bq.")) and item.kind != "google":
                    raise AppException("Référence réservée.", "RESERVED_REFERENCE", 422)
                if item.kind == "google":
                    data["reference"] = f"google.{item.day}"
                db.add(Entry(**data))
            await db.flush()
    except IntegrityError as e:
        raise AppException("Référence ou relevé déjà enregistré.", "DUPLICATE_ENTRY", 409) from e
    audit(db, admin, "expense_import", {"references": [x.reference for x in batch.items]})
    return Saved(count=len(batch.items))


class Statement(BaseModel):
    items: list[Expense]
    total: int


@router.get("/entries")
async def entries(db: DB, page: Page = 1) -> Statement:
    rows = await db.scalars(
        select(Entry)
        .order_by(Entry.day.desc(), Entry.created_at.desc())
        .limit(25)
        .offset((page - 1) * 25)
    )
    return Statement(
        items=[Expense.model_validate(r) for r in rows],
        total=await db.scalar(select(func.count(Entry.id))) or 0,
    )
