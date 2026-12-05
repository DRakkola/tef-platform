"""Admin-only management of versioned stimuli and question groups."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import BaseModel, JsonValue
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.storage import StorageService, get_storage
from app.modules.admin.bank_asset_service import resolve_candidate_assets, resolve_stimulus_assets
from app.modules.admin.bank_service import BankContentService
from app.modules.admin.models import QuestionVersion
from app.modules.admin.schemas import AdminStimulusResponse
from app.modules.admin.service import AdminContentService
from app.modules.assessments.bank_models import QuestionGroupVersion, StimulusVersion
from app.modules.assessments.bank_schemas import (
    GroupListResponse,
    GroupVersionResponse,
    PublicGroupPreview,
    QuestionGroupUpdate,
    QuestionGroupWrite,
    ResolvedBankAssetList,
    StimulusPatch,
)
from app.modules.assessments.candidate_media import candidate_option_images
from app.modules.assessments.question_serializer import QuestionSerializer
from app.modules.auth.dependencies import require_role
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/admin/content", tags=["Question Bank"])
Page = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def group_response(row: QuestionGroupVersion) -> GroupVersionResponse:
    return GroupVersionResponse(
        id=row.id, group_id=row.group_id, version=row.version, snapshot=row.snapshot_payload
    )


class StimulusVersionResponse(BaseModel):
    id: uuid.UUID
    stimulus_id: uuid.UUID
    version: int
    snapshot: dict[str, JsonValue]


class StimulusVersionListResponse(BaseModel):
    items: list[StimulusVersionResponse]
    total: int
    page: int
    page_size: int


@router.patch("/stimuli/{stimulus_id}", response_model=AdminStimulusResponse)
async def revise_stimulus(
    stimulus_id: uuid.UUID,
    payload: StimulusPatch,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
) -> AdminStimulusResponse:
    row = await BankContentService.revise_stimulus(db, stimulus_id, payload, admin.id)
    return AdminStimulusResponse.model_validate(row)


@router.get("/stimuli/{stimulus_id}/versions", response_model=StimulusVersionListResponse)
async def list_stimulus_versions(
    stimulus_id: uuid.UUID,
    page: Page = 1,
    page_size: PageSize = 20,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_role(UserRole.ADMIN)),
) -> StimulusVersionListResponse:
    query = select(StimulusVersion).where(StimulusVersion.stimulus_id == stimulus_id)
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = (
        (
            await db.execute(
                query.order_by(StimulusVersion.version.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return StimulusVersionListResponse(
        items=[
            StimulusVersionResponse(
                id=r.id, stimulus_id=r.stimulus_id, version=r.version, snapshot=r.snapshot_payload
            )
            for r in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/question-groups", response_model=GroupListResponse)
async def list_question_groups(
    page: Page = 1,
    page_size: PageSize = 20,
    search: Annotated[str | None, Query(max_length=255)] = None,
    modality: Annotated[str | None, Query(pattern="^(reading|listening|writing|speaking)$")] = None,
    question_id: uuid.UUID | None = None,
    stimulus_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_role(UserRole.ADMIN)),
) -> GroupListResponse:
    rows, total = await BankContentService.list_groups(
        db,
        page,
        page_size,
        search=search,
        modality=modality,
        question_id=question_id,
        stimulus_id=stimulus_id,
    )
    return GroupListResponse(
        items=[group_response(row) for row in rows], total=total, page=page, page_size=page_size
    )


@router.get("/stimuli/{stimulus_id}/assets", response_model=ResolvedBankAssetList)
async def stimulus_assets(
    stimulus_id: uuid.UUID,
    version: Annotated[int | None, Query(ge=1)] = None,
    page: Page = 1,
    page_size: PageSize = 100,
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage),
    _: User = Depends(require_role(UserRole.ADMIN)),
) -> ResolvedBankAssetList:
    return await resolve_stimulus_assets(db, storage, stimulus_id, version, page, page_size)


@router.get("/questions/{question_id}/option-images", response_model=ResolvedBankAssetList)
async def question_option_images(
    question_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageService, Depends(get_storage)],
    _: Annotated[User, Depends(require_role(UserRole.ADMIN))],
    version: Annotated[int | None, Query(ge=1)] = None,
    page: Page = 1,
    page_size: PageSize = 20,
) -> ResolvedBankAssetList:
    if version is None:
        question = await AdminContentService.get_question(db, question_id)
        data = QuestionSerializer.to_frozen_snapshot(question)
    else:
        row = await db.scalar(
            select(QuestionVersion).where(
                QuestionVersion.question_id == question_id, QuestionVersion.version == version
            )
        )
        if not row or not row.snapshot_payload:
            raise AppException("Question revision not found", "NOT_FOUND", 404)
        data = row.snapshot_payload
    images = candidate_option_images(
        data.get("options", []), data.get("bank_payload") or {}, data.get("scoring_payload") or {}
    )
    refs = [image.asset for image in images.values()]
    return await resolve_candidate_assets(db, storage, refs, page, page_size, allow_missing=True)


@router.post(
    "/question-groups", response_model=GroupVersionResponse, status_code=status.HTTP_201_CREATED
)
async def create_question_group(
    payload: QuestionGroupWrite,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
) -> GroupVersionResponse:
    return group_response(await BankContentService.write_group(db, payload, admin.id))


@router.get("/question-groups/{group_id}", response_model=GroupVersionResponse)
async def get_question_group(
    group_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_role(UserRole.ADMIN)),
) -> GroupVersionResponse:
    return group_response(await BankContentService.get_group_version(db, group_id))


@router.put("/question-groups/{group_id}", response_model=GroupVersionResponse)
async def revise_question_group(
    group_id: uuid.UUID,
    payload: QuestionGroupUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(UserRole.ADMIN)),
) -> GroupVersionResponse:
    return group_response(await BankContentService.write_group(db, payload, admin.id, group_id))


@router.get("/question-groups/{group_id}/versions", response_model=GroupListResponse)
async def list_question_group_versions(
    group_id: uuid.UUID,
    page: Page = 1,
    page_size: PageSize = 20,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_role(UserRole.ADMIN)),
) -> GroupListResponse:
    query = select(QuestionGroupVersion).where(QuestionGroupVersion.group_id == group_id)
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = (
        (
            await db.execute(
                query.order_by(QuestionGroupVersion.version.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return GroupListResponse(
        items=[group_response(row) for row in rows], total=total, page=page, page_size=page_size
    )


@router.get("/question-groups/{group_id}/versions/{version}", response_model=GroupVersionResponse)
async def get_question_group_version(
    group_id: uuid.UUID,
    version: Annotated[int, Path(ge=1)],
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_role(UserRole.ADMIN)),
) -> GroupVersionResponse:
    return group_response(await BankContentService.get_group_version(db, group_id, version))


@router.get("/question-groups/{group_id}/preview", response_model=PublicGroupPreview)
async def preview_question_group(
    group_id: uuid.UUID,
    version: Annotated[int | None, Query(ge=1)] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_role(UserRole.ADMIN)),
) -> PublicGroupPreview:
    return BankContentService.preview(
        await BankContentService.get_group_version(db, group_id, version)
    )
