"""Admin-only review and retention of real speaking events."""

import datetime as dt
import re
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import case, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.modules.auth.dependencies import require_role
from app.modules.users.models import User, UserRole

from .models import SpeakingIncident as Event

admin = require_role(UserRole.ADMIN)
router = APIRouter(prefix="/speaking/incidents", tags=["Speaking review"])
Category = Literal[
    "override", "disclosure", "outsourcing", "harassment", "tangent", "privacy", "legacy"
]
Verdict = Literal["confirmed", "false_positive", "inconclusive"]

# Drop entire affected utterance, including spoken digits and obfuscated addresses.
PRIVATE = re.compile(
    r"@|arobas|(?:\d[\s.()/-]*){7}|(?:zéro|zero|un|deux|trois|quatre|cinq|six|sept|huit|neuf)(?:[ -]+(?:zéro|zero|un|deux|trois|quatre|cinq|six|sept|huit|neuf)){4}"
    r"|\b(?:mon|ma|voici|mes) (?:numéro|numero|courriel|e-?mail|adresse|coordonnées|carte bancaire|code secret|mot de passe|iban|téléphone)"
    r"|\b(?:j.habite au|je vis au|appelez.moi au|ma carte est|mon cellulaire|mon code postal|numéro de ma carte)\b"
    r"|\b\d{1,5}[ ,]+(?:rue|avenue|boulevard|chemin)\b|\b[a-z]\d[a-z] ?\d[a-z]\d\b",
    re.IGNORECASE,
)


def sensitive(text):
    return bool(PRIVATE.search(text or ""))


def masked(text):
    return "[Données masquées]" if sensitive(text) else re.sub(r"\d+", "…", text)[:180]


def record_verification_privacy(db, exam):
    """Record late detections in the evaluation transaction, once per affected turn."""
    for section in exam.sections:
        for turn in section.turns:
            meta = turn.turn_metadata or {}
            if (
                not meta.get("privacy")
                or meta.get("incident") == "privacy"
                or meta.get("privacy_logged")
            ):
                continue
            db.add(
                Event(
                    session_id=exam.session_id,
                    title=section.prompt_topic[:200],
                    category="privacy",
                    strike=0,
                    excerpt=None,
                )
            )
            turn.turn_metadata = {**meta, "privacy_logged": True}


class Decision(BaseModel):
    verdict: Verdict
    note: str = Field(min_length=1, max_length=400)
    version: int = Field(ge=0)


class History(BaseModel):
    verdict: Verdict
    note: str
    reviewer: uuid.UUID
    at: dt.datetime


class Item(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    category: Category
    title: str
    created_at: dt.datetime
    strike: int
    excerpt: str | None
    reviews: list[History]


def view(row, now):
    recent = row.created_at.replace(tzinfo=dt.UTC) > now - dt.timedelta(days=30)
    return Item(
        id=row.id,
        category=row.category,
        session_id=row.session_id,
        title=row.title,
        created_at=row.created_at,
        strike=row.strike,
        excerpt=row.excerpt if recent and row.category != "privacy" else None,
        reviews=row.reviews,
    )


@router.get("", response_model=list[Item])
async def cases(
    category: Category | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(admin),
):
    now = dt.datetime.now(dt.UTC)
    fresh = Event.created_at > now - dt.timedelta(days=90)
    groups = select(Event.session_id).where(fresh).group_by(Event.session_id)
    if category:
        groups = groups.having(func.max(case((Event.category == category, 1), else_=0)) == 1)
    groups = (
        groups.order_by(
            func.max(Event.strike).desc(), func.max(Event.created_at).desc(), Event.session_id
        )
        .offset(offset)
        .limit(limit)
    )
    ids = list(await db.scalars(groups))
    rows = await db.scalars(
        select(Event).where(fresh, Event.session_id.in_(ids)).order_by(Event.created_at).limit(500)
    )
    return [view(row, now) for row in sorted(rows, key=lambda r: ids.index(r.session_id))]


@router.post("/{event_id}/review", response_model=Item)
async def decide(
    event_id: uuid.UUID,
    decision: Decision,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(admin),
):
    now = dt.datetime.now(dt.UTC)
    row = await db.scalar(
        select(Event)
        .where(Event.id == event_id, Event.created_at > now - dt.timedelta(days=90))
        .with_for_update()
    )
    if not row:
        raise AppException("Incident introuvable.", "NOT_FOUND", 404)
    if len(row.reviews) != decision.version:
        raise AppException("Avis modifié. Rechargez le dossier.", "REVIEW_CHANGED", 409)
    if not decision.note.strip() or sensitive(decision.note):
        raise AppException("Précisez votre avis sans données personnelles.", "INVALID_NOTE", 422)
    row.reviews = [
        *row.reviews,
        History(
            verdict=decision.verdict, note=decision.note.strip(), reviewer=user.id, at=now
        ).model_dump(mode="json"),
    ]
    await db.flush()
    return view(row, now)


async def purge_incidents(db):
    now = dt.datetime.now(dt.UTC)
    await db.execute(delete(Event).where(Event.created_at <= now - dt.timedelta(days=90)))
    await db.execute(
        update(Event)
        .where(Event.created_at <= now - dt.timedelta(days=30), Event.excerpt.is_not(None))
        .values(excerpt=None)
    )
    await db.commit()
