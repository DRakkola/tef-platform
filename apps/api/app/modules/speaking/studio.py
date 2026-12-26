"""Speaking authoring and immutable delivery snapshots. No private rules in the catalog."""

import asyncio
import datetime as dt
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, WebSocket
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.security import decode_access_token, is_token_revoked
from app.modules.admin.speaking_scenario_models import SpeakingScenario
from app.modules.auth.dependencies import get_current_user, require_role
from app.modules.users.models import User, UserRole

from .models import SpeakingExam, SpeakingRevision, SpeakingSection, SpeakingTurn

router = APIRouter(prefix="/speaking", tags=["Speaking studio"])
admin = require_role(UserRole.ADMIN)
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Kind = Literal["scenario", "persona", "pair", "rubric", "policy"]
Level = Annotated[int, Field(ge=0, le=5)]
POLICY_ID = uuid.UUID(int=1)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Persona(Strict):
    name: Line = "Camille"
    role: Line = "Responsable des inscriptions"
    address: Literal["vous", "tu"] = "vous"
    voice: Literal["Aoede", "Charon", "Kore", "Puck", "Fenrir", "Leda", "Orus", "Zephyr"] = "Aoede"
    accent: Line = "Français standard"
    pace: Line = "Naturel"
    temperament: Line = "Professionnel et attentif"
    warmth: Level = 3
    patience: Level = 3
    skepticism: Level = 2
    assertiveness: Level = 2
    emotion: Level = 1
    initiative: Level = 2
    length: Line = "Une ou deux phrases"
    vocabulary: Line = "Courant"
    interruption: Line = "Écouter puis répondre à la nouvelle question"
    silence: Line = "Relancer brièvement sans donner la réponse"
    examples: str = Field(default="", max_length=1800)


class Stage(Strict):
    condition: Line
    response: Line
    concession: str = Field("", max_length=500)


class Rule(Strict):
    condition: Line
    points: int = Field(ge=-20, le=20)
    limit: int = Field(1, ge=1, le=5)
    explanation: Line


class Asset(Strict):
    title: Line = Field(max_length=200)
    section: Literal["section_a", "section_b", "free"] = "free"
    level: Literal["A1", "A2", "B1", "B2", "C1", "C2"] = "B2"
    difficulty: Literal["standard", "challenging", "lenient"] = "standard"
    minutes: int = Field(15, ge=5, le=60)
    document: str = Field("", max_length=6000)
    image: str = Field("", max_length=500, pattern=r"^(https://[^\s]+)?$")
    objective: str = Field("", max_length=1000)
    persona: Persona = Field(default_factory=Persona)
    persona_id: uuid.UUID | None = None
    rubric_id: uuid.UUID | None = None
    stages: list[Stage] = Field(default_factory=list, max_length=15)
    facts: list[Stage] = Field(default_factory=list, max_length=30)
    rules: list[Rule] = Field(default_factory=list, max_length=25)
    section_a: uuid.UUID | None = None
    section_b: uuid.UUID | None = None
    scope: str = Field("", max_length=1500)
    forbidden: list[Line] = Field(default_factory=list, max_length=25)
    redirect: Line = "Revenons à notre échange, s’il vous plaît."
    silence_seconds: int = Field(8, ge=4, le=30)


class Preview(Asset):
    voice_preview: bool = False


class Edit(Strict):
    item_id: uuid.UUID | None = None
    version: int = Field(0, ge=0)
    kind: Literal["scenario", "persona", "pair", "rubric", "policy"]
    publish: bool = False
    data: Asset

    @model_validator(mode="after")
    def complete(self):
        if self.publish:
            if self.kind == "pair" and not (self.data.section_a and self.data.section_b):
                raise ValueError("Sélectionnez les deux sections.")
            if self.kind == "scenario" and not (self.data.document and self.data.objective):
                raise ValueError("Document et objectif requis.")
        return self


class Entry(BaseModel):
    audience: Literal["practice", "simulation", "archived"] | None = None
    model_config = ConfigDict(from_attributes=True)
    item_id: uuid.UUID
    kind: Kind
    version: int
    published: bool
    data: dict
    created_at: dt.datetime


class Topic(BaseModel):
    curated: bool = False
    id: uuid.UUID
    title: str
    section: str
    target_level: str
    minutes: int


def latest(kind=None, published=True):
    stmt = select(SpeakingRevision.item_id, func.max(SpeakingRevision.version).label("v"))
    if kind:
        stmt = stmt.where(SpeakingRevision.kind == kind)
    if published:
        stmt = stmt.where(SpeakingRevision.published.is_(True))
    sub = stmt.group_by(SpeakingRevision.item_id).subquery()
    return select(SpeakingRevision).join(
        sub, (sub.c.item_id == SpeakingRevision.item_id) & (sub.c.v == SpeakingRevision.version)
    )


async def published(db, item_id, kind):
    row = await db.scalar(latest(kind).where(SpeakingRevision.item_id == item_id))
    if not row:
        raise AppException("Publiez d’abord la ressource associée.", "NOT_PUBLISHED", 409)
    return row.data


@router.get("/studio", response_model=list[Entry])
async def library(
    kind: Kind,
    published_only: bool = False,
    item_id: uuid.UUID | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(admin),
):
    stmt = (
        latest(kind, published_only)
        if not item_id
        else select(SpeakingRevision).where(
            SpeakingRevision.item_id == item_id, SpeakingRevision.kind == kind
        )
    )
    rows = (
        await db.scalars(
            stmt.order_by(SpeakingRevision.created_at.desc()).offset(offset).limit(limit)
        )
    ).all()
    manifest = await active_catalog(db)
    result = []
    for row in rows:
        entry = Entry.model_validate(row)
        if manifest and kind in ("scenario", "pair"):
            ident = str(row.item_id)
            if ident in manifest.data["practice"]:
                entry.audience = "practice"
            elif ident in manifest.data["exam"] or ident in manifest.data["pairs"]:
                entry.audience = "simulation"
            else:
                entry.audience = "archived"
        result.append(entry)
    return result


async def project_scene(db, key, asset, author_id):
    scene = await db.get(SpeakingScenario, key)
    if scene and scene.section != asset.section:
        raise AppException("Dupliquez ce scénario pour changer sa section.", "SECTION_LOCKED", 409)
    if not scene:
        scene = SpeakingScenario(id=key, code="EO-" + key.hex, created_by_id=author_id)
        db.add(scene)
    scene.title = scene.document_title = asset.title
    scene.section = asset.section
    scene.target_level = asset.level
    scene.difficulty = asset.difficulty
    scene.document_content = asset.document
    scene.document_image_url = asset.image or None
    scene.role_title = asset.persona.role[:100]
    scene.persona_name = asset.persona.name[:100]
    scene.voice_persona = asset.persona.voice
    scene.register = "formal" if asset.persona.address == "vous" else "informal"
    scene.temperament = asset.persona.temperament
    scene.scepticism_level = asset.persona.skepticism / 5
    scene.is_active = True


@router.post("/studio", response_model=Entry)
async def save(edit: Edit, db: AsyncSession = Depends(get_db), user: User = Depends(admin)):
    key = POLICY_ID if edit.kind == "policy" else edit.item_id or uuid.uuid4()
    prev = await db.scalar(
        select(SpeakingRevision)
        .where(SpeakingRevision.item_id == key)
        .order_by(SpeakingRevision.version.desc())
        .limit(1)
        .with_for_update()
    )
    if (prev and (prev.kind != edit.kind or prev.version != edit.version)) or (
        not prev and (edit.version or (edit.item_id and key != POLICY_ID))
    ):
        raise AppException(
            "Version modifiée. Rechargez avant de continuer.", "VERSION_CONFLICT", 409
        )
    data = edit.data.model_dump(mode="json")
    if edit.publish and edit.kind == "pair":
        release = await active_catalog(db)
        if (
            release
            and edit.kind == "pair"
            and str(key) in release.data["pairs"]
            and any(
                str(v) not in release.data["exam"]
                for v in [edit.data.section_a, edit.data.section_b]
            )
        ):
            raise AppException("Sujet réservé aux simulations requis.", "PRIVATE_PAIR", 422)
    if edit.publish and edit.kind == "pair":
        for section in ("section_a", "section_b"):
            if (await published(db, getattr(edit.data, section), "scenario"))["section"] != section:
                raise AppException("Section incorrecte.", "SECTION_MISMATCH", 422)
    rubric_revision_id = None
    if edit.publish and edit.kind == "scenario":
        if edit.data.rubric_id:
            rubric = await db.scalar(
                latest("rubric").where(SpeakingRevision.item_id == edit.data.rubric_id)
            )
            if not rubric:
                raise AppException("Publiez d’abord la grille associée.", "NOT_PUBLISHED", 409)
            rubric_revision_id = rubric.id
        if edit.data.persona_id:
            await published(db, edit.data.persona_id, "persona")
        await project_scene(db, key, edit.data, user.id)
    row = SpeakingRevision(
        item_id=key,
        version=edit.version + 1,
        rubric_revision_id=rubric_revision_id,
        author_id=user.id,
        kind=edit.kind,
        published=edit.publish,
        data=data,
    )
    db.add(row)
    from sqlalchemy.exc import IntegrityError

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise AppException("Cette version existe déjà.", "VERSION_CONFLICT", 409) from exc
    return row


@router.get("/catalog", response_model=list[Topic])
async def catalog(
    section: Literal["free", "section_a", "section_b"] | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    manifest = await active_catalog(db)
    curated = bool(manifest and manifest.data["edition"] != "legacy")
    stmt = select(SpeakingScenario).where(await practice_filter(db))
    if section:
        stmt = stmt.where(SpeakingScenario.section == section)
    rows = (
        await db.scalars(
            stmt.order_by(SpeakingScenario.title, SpeakingScenario.id).offset(offset).limit(limit)
        )
    ).all()
    versions = {
        r.item_id: r.data
        for r in (
            await db.scalars(
                latest("scenario").where(SpeakingRevision.item_id.in_([s.id for s in rows]))
            )
        ).all()
    }
    return [
        Topic(
            curated=curated,
            id=s.id,
            title=s.title,
            section=s.section,
            target_level=s.target_level,
            minutes={"section_a": 5, "section_b": 10}.get(
                s.section, versions.get(s.id, {}).get("minutes", 15)
            ),
        )
        for s in rows
    ]


class ImportResult(BaseModel):
    count: int


@router.post("/studio/import", response_model=ImportResult)
async def import_existing(db: AsyncSession = Depends(get_db), user: User = Depends(admin)):
    """Convert legacy sandbox records without overwriting revisions or auto-approving exams."""
    scenes = (
        await db.scalars(
            select(SpeakingScenario)
            .where(
                SpeakingScenario.section.in_(("section_a", "section_b")),
                ~SpeakingScenario.id.in_(select(SpeakingRevision.item_id)),
            )
            .order_by(SpeakingScenario.id)
            .limit(50)
            .with_for_update(skip_locked=True)
        )
    ).all()
    for scene in scenes:
        is_b = scene.section == "section_b"
        profile = Persona(
            name=scene.persona_name,
            role=scene.role_title,
            address="tu" if scene.register == "informal" else "vous",
            skepticism=round(min(1, max(0, scene.scepticism_level)) * 5),
            temperament=(scene.temperament or "Attentif")[:500],
            examples=(scene.custom_instructions or "")[:1800],
        )
        if scene.voice_persona in (
            "Aoede",
            "Charon",
            "Kore",
            "Puck",
            "Fenrir",
            "Leda",
            "Orus",
            "Zephyr",
        ):
            profile = Persona.model_validate({**profile.model_dump(), "voice": scene.voice_persona})
        data = Asset.model_validate(
            {
                "title": scene.title[:200],
                "section": scene.section,
                "level": scene.target_level
                if scene.target_level in ("A1", "A2", "B1", "B2", "C1", "C2")
                else "B2",
                "difficulty": scene.difficulty
                if scene.difficulty in ("standard", "challenging", "lenient")
                else "standard",
                "objective": "Convainquez votre ami en répondant à ses objections."
                if is_b
                else "Demandez des renseignements sur cette annonce.",
                "document": scene.document_content[:6000],
                "persona": profile,
                "image": scene.document_image_url
                if (scene.document_image_url or "").startswith("https://")
                else "",
                "scope": (scene.scope_description or "")[:1500],
                "forbidden": [
                    str(f)[:500] for f in (scene.forbidden_topics or [])[:25] if str(f).strip()
                ],
                "facts": [
                    {
                        "condition": str(f["category"])[:500],
                        "response": (str(f["fact"]) + " " + str(f.get("detail", ""))).strip()[:500],
                    }
                    for f in (scene.known_facts or [])[:30]
                    if isinstance(f, dict) and f.get("category") and f.get("fact")
                ],
                "stages": [
                    {
                        "condition": str(f["trigger"])[:500],
                        "response": str(f["objection"])[:500],
                        "concession": str(f.get("concession") or "")[:500],
                    }
                    for f in (scene.objection_cards or [])[:15]
                    if isinstance(f, dict) and f.get("trigger") and f.get("objection")
                ],
            }
        )
        db.add(
            SpeakingRevision(
                item_id=scene.id,
                version=1,
                author_id=user.id,
                kind="scenario",
                published=False,
                data=data.model_dump(mode="json"),
            )
        )
    await db.commit()
    return ImportResult(count=len(scenes))


async def active_catalog(db):
    return await db.scalar(latest("catalog"))


async def practice_filter(db):
    manifest = await active_catalog(db)
    enabled = SpeakingScenario.is_active.is_(True)
    if manifest is None:
        return enabled
    return enabled & SpeakingScenario.id.in_([uuid.UUID(v) for v in manifest.data["practice"]])


async def pair_for(db, user_id):
    # Least recently attempted, deterministic across quote and reservation.
    pair_id = SpeakingExam.voice_plan["pair"].as_string()
    used = (
        select(
            pair_id.label("pair"),
            func.max(SpeakingExam.created_at).label("last_seen"),
        )
        .where(SpeakingExam.student_id == user_id)
        .group_by(pair_id)
        .subquery()
    )
    from sqlalchemy import String, cast

    # Stable hex representation works with both SQLite and PostgreSQL UUIDs.
    manifest = await active_catalog(db)
    pairs = latest("pair")
    order = SpeakingRevision.created_at
    if manifest:
        from sqlalchemy import case

        ranks = {uuid.UUID(k): i for i, k in enumerate(manifest.data["pairs"])}
        if not ranks:
            return None
        pairs = pairs.where(SpeakingRevision.item_id.in_(list(ranks)))
        order = case(ranks, value=SpeakingRevision.item_id)
    stmt = (
        pairs.outerjoin(
            used, used.c.pair == func.replace(cast(SpeakingRevision.item_id, String), "-", "")
        )
        .order_by(used.c.last_seen.asc().nulls_first(), order, SpeakingRevision.id)
        .limit(1)
    )
    row = await db.scalar(stmt)
    if not row:
        return None
    ids = {k: uuid.UUID(row.data[k]) for k in ("section_a", "section_b")}
    if manifest and any(str(v) not in manifest.data["exam"] for v in ids.values()):
        return None
    return row.item_id.hex, ids


async def snapshot(db, scene, mode, coach=False):
    row = (
        await db.scalar(latest("scenario").where(SpeakingRevision.item_id == scene.id))
        if scene
        else None
    )
    policy = await db.scalar(latest("policy"))
    data = Asset(
        title="Conversation libre",
        objective="Échangez sur votre quotidien.",
        document="Présentez une activité que vous aimez et expliquez pourquoi.",
    ).model_dump(mode="json")
    if row:
        data = {
            **row.data,
            "version": row.version,
            "id": str(scene.id),
            "scenario_revision_id": str(row.id),
        }
        if data["rubric_id"]:
            if row.rubric_revision_id:
                pinned = await db.get(SpeakingRevision, row.rubric_revision_id)
                if (
                    not pinned
                    or not pinned.published
                    or pinned.kind != "rubric"
                    or str(pinned.item_id) != data["rubric_id"]
                ):
                    raise AppException(
                        "Révision de grille indisponible.", "RUBRIC_REVISION_MISMATCH", 409
                    )
                rubric = pinned.data
                data["rubric_revision_id"] = str(pinned.id)
            else:
                # Legacy scenarios had only a logical rubric reference.
                rubric = await published(db, uuid.UUID(data["rubric_id"]), "rubric")
            data["rules"] = rubric["rules"] + data["rules"]
            data["rubric_scope"] = rubric["scope"]
            import hashlib
            import json

            data["rubric_version"] = hashlib.sha256(
                json.dumps(rubric, sort_keys=True).encode()
            ).hexdigest()[:16]
    elif scene:
        data.update(
            id=str(scene.id),
            title=scene.title,
            document=scene.document_content,
            image=scene.document_image_url,
            section=scene.section,
            level=scene.target_level,
            scope=scene.scope_description,
            forbidden=scene.forbidden_topics,
            legacy_facts=scene.known_facts,
            objections=scene.objection_cards,
            instructions=scene.custom_instructions,
        )
        data["persona"].update(
            name=scene.persona_name,
            role=scene.role_title,
            voice=scene.voice_persona,
            temperament=scene.temperament,
            address="tu" if scene.register == "informal" else "vous",
        )
    from app.modules.learning.concepts import VERSION

    data.update(
        profile_version=VERSION,
        contextual=True,
        mode=mode,
        coach=coach and mode == "free",
        policy=policy.data if policy else {},
    )
    return data


class Consent(Strict):
    processing: Literal[True]
    replay: bool = False


@router.post("/sessions/{session_id}/consent", response_model=Consent)
async def consent(
    session_id: uuid.UUID,
    body: Consent,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    exam = await db.scalar(
        select(SpeakingExam)
        .where(SpeakingExam.session_id == session_id, SpeakingExam.student_id == user.id)
        .with_for_update()
    )
    if not exam or exam.completed_at:
        raise AppException("Session indisponible.", "SESSION_CLOSED", 409)
    if not exam.consent_at:
        exam.consent_at = dt.datetime.now(dt.UTC)
    exam.replay_until = exam.consent_at + dt.timedelta(days=30) if body.replay else None
    await db.commit()
    return body


@router.delete("/sessions/{session_id}/recordings")
async def erase(
    session_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    exam = await db.scalar(
        select(SpeakingExam)
        .where(SpeakingExam.session_id == session_id, SpeakingExam.student_id == user.id)
        .with_for_update()
    )
    if not exam:
        raise AppException("Session indisponible.", "SESSION_CLOSED", 404)
    exam.replay_until = None
    await db.commit()
    return {"replay": False}


@router.get("/sessions/{session_id}/clips/{turn_id}")
async def clip(
    session_id: uuid.UUID,
    turn_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.core.storage import get_storage

    now = dt.datetime.now(dt.UTC)
    row = (
        await db.execute(
            select(SpeakingTurn.audio_storage_key, SpeakingExam.replay_until)
            .join(SpeakingSection, SpeakingSection.id == SpeakingTurn.section_id)
            .join(SpeakingExam, SpeakingExam.id == SpeakingSection.exam_id)
            .where(
                SpeakingExam.session_id == session_id,
                SpeakingExam.student_id == user.id,
                SpeakingExam.replay_until > now + dt.timedelta(seconds=1),
                SpeakingTurn.id == turn_id,
                SpeakingTurn.turn_metadata["privacy"].as_boolean().is_not(True),
            )
        )
    ).first()
    if not row or not row[0]:
        raise AppException("Extrait indisponible.", "NOT_FOUND", 404)
    # Storage enforces a 60-second minimum. Budget for signing after the query
    # and stop issuing links when they could outlive replay consent.
    remaining = row[1].replace(tzinfo=dt.UTC) - dt.datetime.now(dt.UTC)
    lifetime = min(120, int(remaining.total_seconds()) - 2)
    if lifetime < 60:
        raise AppException("Extrait indisponible.", "NOT_FOUND", 404)
    return {"url": get_storage().generate_presigned_url(row[0], expiration_seconds=lifetime)}


async def practice(db, session, payload):
    from .enums import ExamSectionType, SpeakingExamState, SpeakingSectionState
    from .models import SpeakingExam, SpeakingSection

    scene = await db.get(SpeakingScenario, payload.scenario_id) if payload.scenario_id else None
    mode = scene.section if scene else "free"
    config = await snapshot(db, scene, mode, payload.coach)
    from app.modules.learning.unified import active

    if mode == "free" and (payload.coach or active()):
        from .progress import coach_context

        config["priorities"] = await coach_context(db, session.created_by_user_id, payload.focus)
        if active():
            from app.modules.learning.unified import profile

            state = await profile(db, session.created_by_user_id)
            oral = next(m for m in state["modalities"] if m["modality"] == "speaking")
            config["objectif"] = state["target"]
            config["niveau_observé"] = (oral["current"] or {}).get("band")
            config["progrès"] = [
                s["label"]
                for s in oral["skills"]
                if s["previous"] is not None and s["current"] > s["previous"]
            ][:2]
            if not payload.coach:
                config["priorities"] = [
                    {"area": p["area"], "drill": p["drill"]} for p in config["priorities"]
                ]

    section = ExamSectionType.SECTION_B if mode == "section_b" else ExamSectionType.SECTION_A
    minutes = {"section_a": 5, "section_b": 10}.get(
        mode, config["minutes"] if scene else payload.duration_minutes
    )
    session.duration_minutes = minutes
    exam = SpeakingExam(
        student_id=session.created_by_user_id,
        session_id=session.id,
        status=SpeakingExamState.CREATED,
        current_section_type=section,
        topic=session.topic,
        target_level=session.level,
        total_duration_minutes=minutes,
        config_version="v2",
        voice_plan={"mode": mode, section.value: config},
    )
    db.add(exam)
    await db.flush()
    session.exam = exam
    db.add(
        SpeakingSection(
            exam_id=exam.id,
            section_type=section,
            sequence=1,
            title=session.topic,
            description=config["objective"],
            prompt_topic=session.topic,
            prompt_context=config["document"],
            examiner_persona=config["persona"]["voice"],
            system_prompt="",
            duration_seconds=minutes * 60,
            status=SpeakingSectionState.PENDING,
        )
    )


@router.websocket("/studio/live")
async def preview(ws: WebSocket, db: AsyncSession = Depends(get_db)):
    """Authenticated dry run. No student ledger, recordings or grading jobs."""
    import contextlib

    from .dialogue import Dialogue, examiner, recognition_stream, valid_origin

    if not valid_origin(ws):
        await ws.close(1008)
        return
    try:
        token = decode_access_token(ws.cookies.get("access_token", ""))
        if token.get("jti") and await is_token_revoked(token["jti"]):
            raise ValueError
        user = await db.get(User, uuid.UUID(token["sub"]))
        if not user or user.role != UserRole.ADMIN or not user.is_active:
            raise ValueError
    except Exception:  # noqa: BLE001 - fail closed on any token or revocation failure
        await ws.close(1008)
        return
    await ws.accept()
    d = None
    try:
        data = Preview.model_validate_json(await asyncio.wait_for(ws.receive_text(), 8)).model_dump(
            mode="json"
        )
        policy = await db.scalar(latest("policy"))
        data["policy"] = policy.data if policy else {}
        data["contextual"] = True
        await db.commit()
        from app.modules.costs import meter

        meter.identify("admin", user.id, uuid.uuid4())
        d = Dialogue(ws, data, [], preview=True)
        if data.pop("voice_preview"):
            async with asyncio.timeout(30):
                await d.voice_sample()
            return
        async with asyncio.timeout(180), recognition_stream() as stt:
            d.live = await examiner(data, [])

            async def discard():
                while True:
                    await d.records.get()

            drain = asyncio.create_task(discard())
            try:
                await d.run(stt)
            finally:
                drain.cancel()
    except Exception:  # noqa: BLE001 - private provider boundary
        with contextlib.suppress(RuntimeError):
            await ws.close(1011)
    finally:
        if d and d.live:
            await d.live.close()
        with contextlib.suppress(RuntimeError):
            await ws.close()
