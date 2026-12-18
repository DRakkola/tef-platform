"""Financial history is independent of entitlement consumption and user deletion."""

import datetime as dt
import uuid
from decimal import Decimal

from sqlalchemy import JSON, Date, DateTime, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimeStampedUUIDModel


class Control(Base):
    __tablename__ = "platform_controls"
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)


class ProviderAttempt(TimeStampedUUIDModel):
    __tablename__ = "provider_attempts"
    actor_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    category: Mapped[str] = mapped_column(String(24), index=True)
    operation: Mapped[str] = mapped_column(String(120), index=True)
    feature: Mapped[str] = mapped_column(String(64), index=True)
    model: Mapped[str] = mapped_column(String(128))
    plan: Mapped[str] = mapped_column(String(64), index=True)
    stage: Mapped[str] = mapped_column(String(32))
    environment: Mapped[str] = mapped_column(String(16))
    performed_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), index=True)


class Receipt(Base):
    __tablename__ = "provider_receipts"
    attempt_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    outcome: Mapped[str] = mapped_column(String(24))
    latency_ms: Mapped[int]
    tokens: Mapped[dict] = mapped_column(JSON)
    prices: Mapped[dict] = mapped_column(JSON)
    usd: Mapped[Decimal | None] = mapped_column(Numeric(24, 12))
    audio_seconds: Mapped[float | None]


class Entry(TimeStampedUUIDModel):
    __tablename__ = "operating_entries"
    reference: Mapped[str] = mapped_column(String(160), unique=True)
    kind: Mapped[str] = mapped_column(String(24), index=True)
    label: Mapped[str] = mapped_column(String(120))
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    through: Mapped[dt.date | None] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3))
    amount: Mapped[Decimal] = mapped_column(Numeric(24, 9))
    rate: Mapped[Decimal] = mapped_column(Numeric(20, 9))
    source: Mapped[str] = mapped_column(String(24), default="manual")
