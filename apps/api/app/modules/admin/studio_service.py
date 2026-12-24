"""Studio edits never mutate the question bank until explicit approval."""

import asyncio
import copy
import datetime as dt
import uuid

import httpx
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.storage import StorageService
from app.modules.admin import listening_provider as provider
from app.modules.admin import listening_service as listening
from app.modules.admin.enums import MediaType
from app.modules.admin.listening_models import ListeningAudioJob, ListeningStudio
from app.modules.admin.models import MediaAsset
from app.modules.admin.studio_engine import StudioRender, missing, object_keys
from app.modules.admin.studio_schema import (
    VOICES,
    CustomVoice,
    Line,
    Render,
    Revision,
    Save,
    Script,
    Speaker,
    StudioView,
)
from app.modules.assessments.models import Stimulus

logger = structlog.get_logger("tef.studio")


def conflict() -> AppException:
    return AppException(
        "Ce projet a changé. Rechargez le studio avant de poursuivre.", "STUDIO_STALE", 409
    )


async def project(
    db: AsyncSession, id: uuid.UUID, expected: Revision | None = None
) -> tuple[Stimulus, ListeningStudio]:
    row = await listening.get_listening_stimulus(db, id)
    state = await db.get(ListeningStudio, id, populate_existing=True)
    if state is None:
        text, turns = listening.require_transcript(row)
        if not text.strip():
            raise AppException("Ce support attend sa transcription.", "TRANSCRIPT_REQUIRED", 409)
        lines = [Line.model_validate(t.model_dump()) for t in turns] or [
            Line(turn_id="NARRATOR", speaker="Narrateur", text=text)
        ]
        cast = [
            Speaker(name=name, voice=key)
            for name, key in zip(dict.fromkeys(l.speaker for l in lines), VOICES)
        ]
        state = ListeningStudio(
            stimulus_id=id,
            version=row.version,
            revision=0,
            script=Script(lines=lines, cast=cast).model_dump(mode="json"),
            resources={},
        )
    if (
        state.version != row.version
        or expected
        and (expected.revision != state.revision or expected.version != row.version)
    ):
        raise conflict()
    return row, state


async def active_job(db: AsyncSession, id: uuid.UUID) -> ListeningAudioJob | None:
    job = await db.scalar(
        select(ListeningAudioJob)
        .where(
            ListeningAudioJob.stimulus_id == id, ListeningAudioJob.status.in_(["queued", "running"])
        )
        .order_by(ListeningAudioJob.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    if job:
        await listening.expire_stale_job(db, job)
        if job.status == "failed":
            return None
    return job


async def approved(db: AsyncSession, row: Stimulus) -> uuid.UUID | None:
    return (await listening.listening_list_details(db, [row]))[row.id][1]


async def view(db: AsyncSession, id: uuid.UUID, storage: StorageService) -> StudioView:
    row, state = await project(db, id)
    script = Script.model_validate(state.script)
    res = state.resources
    pending = missing(script, res, settings.GEMINI_TTS_MODEL)
    preview = res.get("preview")
    busy = await active_job(db, id)
    asset = await approved(db, row)

    limiter = asyncio.Semaphore(5)

    async def sign(key: str) -> tuple[str, str]:
        async with limiter:
            return key, await asyncio.to_thread(storage.generate_presigned_url, key, 900)

    signed = dict(await asyncio.gather(*(sign(k) for k in object_keys(res))))
    preview_job = None
    if preview and not pending and preview.get("job"):
        try:
            preview_job = await db.get(ListeningAudioJob, uuid.UUID(str(preview["job"])))
        except ValueError:
            preview_job = None

    def url(item: dict) -> str:
        return signed[item["key"]]

    approved_text, turns = listening.require_transcript(row) if asset else ("", [])
    approved_timings = (
        res.get("approved_timings", []) if str(asset) == res.get("timed_asset") else []
    )
    if approved_text and not approved_timings:
        approved_timings = [
            {"turn_id": t.turn_id, "text": t.text, "duration": 0} for t in turns
        ] or [{"turn_id": "NARRATOR", "text": approved_text, "duration": 0}]
    return StudioView(
        timings={
            k: v["timing"]
            for k, v in res.get("takes", {}).items()
            if k not in pending and "timing" in v
        },
        approved_timings=approved_timings,
        sample_timing=res.get("sample", {}).get("timing"),
        version=row.version,
        revision=state.revision,
        title=row.title,
        enabled=bool(settings.GEMINI_API_KEY),
        script=script,
        approved_id=asset,
        approved_text=approved_text,
        needs_conversion=bool(asset and not res.get("takes")),
        pending=pending,
        takes={key: url(take) for key, take in res.get("takes", {}).items() if key not in pending},
        preview=url(preview) if preview and not pending else None,
        preview_version=preview_job.stimulus_version if preview_job else None,
        preview_generated_at=preview_job.completed_at if preview_job else None,
        peaks=preview["peaks"] if preview else [],
        sample=url(res["sample"]) if "sample" in res else None,
        voices=[
            CustomVoice(id=k, design=v["design"], expires=v["expires"], sample=url(v))
            for k, v in sorted(res.get("voices", {}).items(), key=lambda pair: pair[1]["expires"])
        ],
        job_id=busy.id if busy else None,
    )


async def media_for(db: AsyncSession, script: Script) -> dict[str, str]:
    ids = {
        a.source
        for a in [script.ambience, *[p.ambience for p in script.cast]]
        if isinstance(a.source, uuid.UUID)
    }
    if not ids:
        return {}
    rows = await db.scalars(
        select(MediaAsset).where(
            MediaAsset.id.in_(ids),
            MediaAsset.media_type == MediaType.AUDIO,
            MediaAsset.is_public.is_(False),
            MediaAsset.content_type.in_(["audio/mpeg", "audio/wav", "audio/x-wav"]),
            MediaAsset.file_size <= provider.MAX_AUDIO_BYTES,
        )
    )
    result = {str(m.id): m.storage_object_key for m in rows}
    if len(result) != len(ids):
        raise AppException(
            "Choisissez un son privé MP3 ou WAV disponible.", "INVALID_BACKGROUND", 422
        )
    return result


async def cleanup(storage: StorageService, keys: set[str]) -> None:
    for key in keys:
        try:
            await asyncio.to_thread(storage.delete_file, key)
        except Exception:  # noqa: BLE001 - a storage cleanup failure cannot undo a committed draft
            logger.warning("studio_object_cleanup_failed")


async def save(db: AsyncSession, id: uuid.UUID, body: Save, storage: StorageService) -> StudioView:
    _, state = await project(db, id, body)
    res = copy.deepcopy(state.resources)
    if any(
        p.voice not in VOICES and p.voice not in res.get("voices", {}) for p in body.script.cast
    ):
        raise AppException("Voix inconnue pour ce transcript.", "UNKNOWN_VOICE", 422)
    await media_for(db, body.script)
    raw = body.script.model_dump(mode="json")
    if state.script != raw:
        res.pop("preview", None)
        res.pop("sample", None)
        valid = {l.turn_id for l in body.script.lines}
        res["takes"] = {k: v for k, v in res.get("takes", {}).items() if k in valid}
        stale = object_keys(state.resources) - object_keys(res)
        state.resources = res
        state.script = raw
        state.revision += 1
        db.add(state)
        await db.commit()
        await cleanup(storage, stale)
    return await view(db, id, storage)


async def queue(
    db: AsyncSession, id: uuid.UUID, action: Render, actor: uuid.UUID
) -> ListeningAudioJob:
    row, state = await project(db, id, action)
    if await active_job(db, id):
        raise AppException("Un traitement est déjà en cours.", "JOB_ACTIVE", 409)
    script = Script.model_validate(state.script)
    mode = action.mode
    voices = state.resources.get("voices", {})
    if (
        not set(action.turn_ids).issubset({l.turn_id for l in script.lines})
        or mode in {"line", "sample"}
        and len(action.turn_ids) != 1
        or mode == "sample"
        and action.voice not in VOICES
        and action.voice not in voices
        or mode == "design"
        and action.design is None
    ):
        raise AppException("Vérifiez les répliques et la voix.", "INVALID_STUDIO_REQUEST", 422)
    pending = missing(script, state.resources, settings.GEMINI_TTS_MODEL)
    if mode in {"line", "smart", "full"}:
        if (
            not state.resources.get("takes")
            and await approved(db, row)
            and mode != "line"
            and (not action.convert or mode != "full")
        ):
            raise AppException(
                "Confirmez la génération initiale du transcript entier.",
                "CONFIRM_CONVERSION",
                409,
            )
        for l in script.lines:
            if (
                mode == "line"
                and l.turn_id not in action.turn_ids
                or mode == "smart"
                and l.turn_id not in pending
            ):
                continue
            custom = voices.get(script.speaker(l).voice)
            if custom and dt.datetime.fromisoformat(custom["expires"]) <= dt.datetime.now(dt.UTC):
                raise AppException(
                    "Recréez la voix expirée et confirmez son aperçu.", "EXPIRED_VOICE", 409
                )
    if not settings.GEMINI_API_KEY and (mode != "smart" or pending):
        raise AppException("Gemini est indisponible.", "TTS_UNAVAILABLE", 503)
    db.add(state)
    job = ListeningAudioJob(
        stimulus_id=id,
        stimulus_version=row.version,
        status="queued",
        created_by_user_id=actor,
        request_payload={
            "studio": action.model_dump(mode="json"),
            "model": settings.GEMINI_TTS_MODEL,
        },
    )
    db.add(job)
    await db.flush()
    await listening.enqueue_audio_job(db, job)
    return job


def release(ids: list[str]) -> None:
    if not ids:
        return
    with httpx.Client(headers={"x-goog-api-key": settings.GEMINI_API_KEY or ""}) as client:
        for v in ids:
            provider.release_voice(client, v)


async def render_job(
    db: AsyncSession, job: ListeningAudioJob, storage: StorageService
) -> ListeningAudioJob:
    doc_id, job_id = job.stimulus_id, job.id
    action = Render.model_validate(job.request_payload["studio"])
    model = job.request_payload["model"]
    _, state = await project(db, doc_id, action)
    script = Script.model_validate(state.script)
    engine = StudioRender(
        storage, copy.deepcopy(state.resources), script, action, model, await media_for(db, script)
    )
    await db.commit()
    try:
        await asyncio.to_thread(engine.run)
        _, state = await project(db, doc_id, action)
        await db.refresh(job, with_for_update=True)
        if job.status != "running":
            raise conflict()
        res = engine.resources
        obsolete = []
        if engine.candidate:
            used = {p.voice for p in script.cast}
            for key, v in list(res["voices"].items()):
                if key not in used and v["provider"] != engine.candidate:
                    obsolete.append(v["provider"])
                    del res["voices"][key]
        if res.get("preview"):
            res["preview"].setdefault("job", str(job_id))
        stale = object_keys(state.resources) - object_keys(res)
        state.resources = res
        state.script = script.model_dump(mode="json")
        state.revision += 1
        job.status = "succeeded"
        job.completed_at = dt.datetime.now(dt.UTC)
        await db.commit()
    except Exception:
        await db.rollback()
        saved = await db.get(ListeningStudio, doc_id, populate_existing=True)
        keys = object_keys(saved.resources) if saved else set()
        await cleanup(storage, set(engine.uploaded) - keys)
        if engine.candidate and not keys.intersection(engine.uploaded):
            await asyncio.to_thread(release, [engine.candidate])
        raise
    await cleanup(storage, stale)
    await asyncio.to_thread(release, obsolete)
    return job


async def approve(db: AsyncSession, id: uuid.UUID, expected: Revision, actor: uuid.UUID) -> None:
    row, state = await project(db, id, expected)
    res = copy.deepcopy(state.resources)
    item = res.pop("preview", None)
    script = Script.model_validate(state.script)
    if not item or missing(script, res, settings.GEMINI_TTS_MODEL) or await active_job(db, id):
        raise conflict()
    job = await listening.get_audio_job(db, uuid.UUID(item["job"]))
    if job.stimulus_id != id or job.status != "succeeded" or job.media_asset_id:
        raise conflict()
    media = MediaAsset(
        title=row.title,
        filename=f"{job.id}" + (".wav" if item["mime"] == "audio/wav" else ".mp3"),
        content_type=item["mime"],
        file_size=item["size"],
        storage_object_key=item["key"],
        bucket="tef-private",
        checksum=item["sha"],
        duration_seconds=item["duration"],
        media_type=MediaType.AUDIO,
        is_public=False,
        uploaded_by_user_id=actor,
    )
    db.add(media)
    await db.flush()
    job.media_asset_id = media.id
    asset = f"GENERATED:AUDIO:{job.id}"
    await listening.register_listening_asset(
        db,
        media,
        asset,
        actor,
        job=job,
        generator={
            "provider": "Google",
            "model": job.request_payload["model"],
            "prompt_version": "studio-v1",
            "parameters": {"revision": state.revision, "lines": len(script.lines)},
        },
    )
    turns = [
        {
            "turn_id": l.turn_id,
            "speaker": l.speaker,
            "text": l.spoken(),
            "start_ms": None,
            "end_ms": None,
        }
        for l in script.lines
    ]
    updated = await listening.revise_audio_attachment(
        db,
        row,
        "\n".join(line.spoken() for line in script.lines),
        asset,
        actor,
        {"job_id": str(job.id), "media_asset_id": str(media.id), "review_status": "PENDING"},
        studio_turns=turns,
    )
    await listening.sync_draft_questions(db, updated, actor)
    res["timed_asset"] = str(media.id)
    res["approved_timings"] = [
        res["takes"][line.turn_id].get(
            "timing", {"turn_id": line.turn_id, "text": line.text, "duration": 0}
        )
        for line in script.lines
    ]
    state.version = updated.version
    state.revision += 1
    state.resources = res
    await db.flush()
