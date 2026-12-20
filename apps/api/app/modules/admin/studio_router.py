"""Admin-only audio studio."""

import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.storage import StorageService, get_storage
from app.modules.admin import studio_service as service
from app.modules.admin.listening_schemas import AudioJobResponse
from app.modules.admin.studio_schema import (
    ASSETS,
    BUILTINS,
    VOICES,
    Catalogue,
    Render,
    Revision,
    Save,
    StudioView,
    Voice,
)
from app.modules.auth.dependencies import require_role, verify_csrf_if_cookie
from app.modules.users.models import User, UserRole

admin = require_role(UserRole.ADMIN)
router = APIRouter(
    prefix="/admin/content/studio", tags=["Studio audio IA"], dependencies=[Depends(admin)]
)
write = [Depends(verify_csrf_if_cookie)]


@router.get("/voices", response_model=Catalogue)
async def catalogue(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    featured: bool = False,
    search: str = Query("", max_length=100),
    age: str = Query("", max_length=15),
    gender: str = Query("", max_length=10),
    pitch: str = Query("", max_length=20),
    accent: str = Query("", max_length=50),
) -> Catalogue:
    items = []
    for v in VOICES.values():
        if featured and not v["featured"]:
            continue
        if any(
            q and q != v[k] for q, k in [(gender, "gender"), (pitch, "pitch"), (accent, "accent")]
        ):
            continue
        if age and (
            not v["age"]
            or age != ("young" if v["age"] < 30 else "adult" if v["age"] < 55 else "senior")
        ):
            continue
        if search.casefold() not in f"{v['name']} {v['tone']} {v['accent']}".casefold():
            continue
        items.append(Voice(**v, sample=(ASSETS / (v["id"] + ".mp3")).is_file()))
    return Catalogue(items=items[(page - 1) * page_size : page * page_size], total=len(items))


@router.get("/samples/{name}")
async def sample(name: str) -> FileResponse:
    if name not in BUILTINS and name not in VOICES or not (ASSETS / (name + ".mp3")).is_file():
        raise AppException("Extrait indisponible.", "NO_SAMPLE", 404)
    return FileResponse(ASSETS / (name + ".mp3"), media_type="audio/mpeg")


@router.get("/{id}", response_model=StudioView)
async def get_studio(
    id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage),
):
    return await service.view(db, id, storage)


@router.put("/{id}", response_model=StudioView, dependencies=write)
async def save_studio(
    id: uuid.UUID,
    body: Save,
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage),
):
    return await service.save(db, id, body, storage)


@router.post("/{id}/jobs", response_model=AudioJobResponse, status_code=202, dependencies=write)
async def start(
    id: uuid.UUID, body: Render, db: AsyncSession = Depends(get_db), actor: User = Depends(admin)
):
    return AudioJobResponse.model_validate(await service.queue(db, id, body, actor.id))


@router.post("/{id}/approve", response_model=StudioView, dependencies=write)
async def approve(
    id: uuid.UUID,
    body: Revision,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(admin),
    storage: StorageService = Depends(get_storage),
):
    await service.approve(db, id, body, actor.id)
    return await service.view(db, id, storage)
