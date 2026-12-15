"""Student-owned, bounded views. Review completion is never evidence of mastery."""

import datetime as dt
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.database import get_db
from app.core.exceptions import AppException
from app.modules.auth.dependencies import require_role
from app.modules.billing.learning_access import utc
from app.modules.users.models import User, UserRole

from .profile_models import Difficulty, Drill, Observation, ProfileSnapshot
from .profile_schemas import Declared, DifficultyView, Evidence, Mode, Priority, Summary, present
from .unified import active, priorities, profile

router = APIRouter(prefix="/learning", tags=["Learning profile"])
student = require_role(UserRole.STUDENT)
Limit = Annotated[int, Query(ge=1, le=50)]
Offset = Annotated[int, Query(ge=0, le=1000000)]


def available():
    if not active():
        raise AppException("Profil indisponible.", "PROFILE_DISABLED", 404)


@router.get("/profile", response_model=Summary | None)
async def summary(user: User = Depends(student), db=Depends(get_db)):
    if not active():
        return None
    return {
        **await profile(db, user.id),
        "priorities": [present(d) for d in await priorities(db, user.id)],
    }


@router.get("/profile/history", response_model=list[Evidence])
async def history(
    modality: Mode | None = None,
    kind: Literal["band", "concept", "rating", "item", "official"] | None = None,
    code: Annotated[str | None, Query(max_length=120)] = None,
    limit: Limit = 20,
    offset: Offset = 0,
    user: User = Depends(student),
    db=Depends(get_db),
):
    available()
    q = select(Observation).where(Observation.user_id == user.id)
    if modality:
        q = q.where(Observation.modality == modality)
    if kind:
        q = q.where(Observation.kind == kind)
    if code:
        q = q.where(Observation.code == code)
    return list(
        await db.scalars(
            q.order_by(Observation.observed_at.desc(), Observation.id).offset(offset).limit(limit)
        )
    )


@router.get("/profile/difficulties", response_model=list[DifficultyView])
async def difficulties(
    retained: bool = False,
    modality: Mode | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
    user: User = Depends(student),
    db=Depends(get_db),
):
    available()
    q = select(Difficulty).where(
        Difficulty.user_id == user.id, (Difficulty.state == "retained") == retained
    )
    if modality:
        q = q.where(Difficulty.modality == modality)
    rows = await db.scalars(
        q.order_by(Difficulty.next_review_at, Difficulty.id).offset(offset).limit(limit)
    )
    return [
        DifficultyView(
            id=d.id,
            modality=d.modality,
            state=d.state,
            next_review_at=utc(d.next_review_at),
            **d.data,
        )
        for d in rows
    ]


@router.get("/profile/drills", response_model=list[Priority])
async def drills(
    limit: Limit = 20, offset: Offset = 0, user: User = Depends(student), db=Depends(get_db)
):
    available()
    q = (
        select(Drill)
        .where(Drill.user_id == user.id)
        .order_by(Drill.active.desc(), Drill.created_at.desc(), Drill.id)
    )
    return [present(d) for d in await db.scalars(q.offset(offset).limit(limit))]


@router.post("/profile/drills/{drill_id}/complete", response_model=Priority)
async def complete(drill_id: uuid.UUID, user: User = Depends(student), db=Depends(get_db)):
    available()
    await db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    d = await db.scalar(
        select(Drill).where(Drill.user_id == user.id, Drill.id == drill_id).with_for_update()
    )
    if not d:
        raise AppException("Exercice introuvable.", "NOT_FOUND", 404)
    if not d.completed_at:
        if not d.active:
            raise AppException("Priorité remplacée.", "STALE_DRILL", 409)
        d.completed_at = dt.datetime.now(dt.UTC)
        d.active = False
        snapshot = await db.get(ProfileSnapshot, user.id)
        if snapshot:
            snapshot.refresh_at = d.completed_at
        await db.flush()
    result = present(d)
    await db.commit()
    return result


@router.post("/profile/official", response_model=Evidence)
async def declare(body: Declared, user: User = Depends(student), db=Depends(get_db)):
    available()
    if body.date > dt.datetime.now(dt.UTC).date():
        raise AppException("Date future.", "INVALID_DATE", 422)
    from .profile_sources import event

    source = uuid.uuid5(user.id, body.date.isoformat())
    row = await db.merge(
        event(
            user.id,
            source,
            body.modality,
            "official",
            "nclc",
            "",
            dt.datetime.combine(body.date, dt.time(), dt.UTC),
            {},
            nclc=body.nclc,
            source="Attestation déclarée par l’élève",
        )
    )
    await db.flush()
    result = Evidence.model_validate(row, from_attributes=True)
    await db.commit()
    return result
