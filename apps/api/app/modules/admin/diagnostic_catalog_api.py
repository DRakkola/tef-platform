"""Bounded admin-only leaf selection for weighted question tagging."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.database import get_db
from app.core.exceptions import AppException
from app.modules.admin.diagnostic_review import ReviewProposal, review_proposal
from app.modules.admin.diagnostic_taxonomy import diagnostic_profile
from app.modules.admin.enums import SkillDimension, TaxonomyLifecycleStatus
from app.modules.admin.models import SkillModality, TaxonomyVersion
from app.modules.assessments.models import Skill
from app.modules.auth.dependencies import require_role
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/admin/taxonomy", tags=["Admin Diagnostic Taxonomy"])


class TaggingRelease(BaseModel):
    id: uuid.UUID
    version: str
    name: str
    status: str


class TaggingSkill(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    dimension: str
    taxonomy_version_id: uuid.UUID
    path: list[str]
    description: str | None
    practice_focus: str | None


class TaggingCatalog(BaseModel):
    items: list[TaggingSkill]
    releases: list[TaggingRelease]
    taxonomy_version_id: uuid.UUID | None
    total: int
    page: int
    page_size: int


@router.get("/tagging-catalog", response_model=TaggingCatalog)
async def tagging_catalog(
    version_id: uuid.UUID | None = None,
    search: Annotated[str, Query(max_length=100)] = "",
    modality: Annotated[str | None, Query(pattern="^(reading|listening|writing|speaking)$")] = None,
    dimension: SkillDimension | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_role(UserRole.ADMIN)),
) -> TaggingCatalog:
    releases = list(
        (
            await db.scalars(
                select(TaxonomyVersion)
                .where(
                    TaxonomyVersion.status.in_(
                        [TaxonomyLifecycleStatus.ACTIVE, TaxonomyLifecycleStatus.DRAFT]
                    )
                )
                .order_by(TaxonomyVersion.created_at.desc(), TaxonomyVersion.id)
                .limit(20)
            )
        ).all()
    )
    chosen = (
        await db.get(TaxonomyVersion, version_id)
        if version_id
        else await db.scalar(
            select(TaxonomyVersion)
            .where(TaxonomyVersion.status == TaxonomyLifecycleStatus.ACTIVE)
            .order_by(TaxonomyVersion.activated_at.desc(), TaxonomyVersion.id)
            .limit(1)
        )
    )
    if version_id and chosen is None:
        raise AppException("Taxonomy release not found", "NOT_FOUND", 404)
    if chosen and all(v.id != chosen.id for v in releases):
        releases.append(chosen)  # bounded to 20 selectable releases plus the referenced history
    versions = [
        TaggingRelease(
            id=v.id,
            version=v.version,
            name=v.name,
            status=getattr(v.status, "value", str(v.status)),
        )
        for v in releases
    ]
    if chosen is None or chosen.status == TaxonomyLifecycleStatus.ARCHIVED:
        return TaggingCatalog(
            items=[],
            releases=versions,
            taxonomy_version_id=chosen.id if chosen else None,
            total=0,
            page=page,
            page_size=page_size,
        )
    child = aliased(Skill)
    stmt = select(Skill).where(
        Skill.taxonomy_version_id == chosen.id,
        Skill.is_active.is_(True),
        Skill.is_assessable.is_(True),
        ~select(child.id).where(child.parent_id == Skill.id, child.is_active.is_(True)).exists(),
    )
    if search.strip():
        stmt = stmt.where(
            or_(
                Skill.name.ilike(f"%{search.strip()}%"),
                Skill.code.ilike(f"%{search.strip()}%"),
                Skill.description.ilike(f"%{search.strip()}%"),
            )
        )
    if modality:
        stmt = stmt.where(
            select(SkillModality.id)
            .where(SkillModality.skill_id == Skill.id, SkillModality.modality == modality)
            .exists()
        )
    if dimension:
        stmt = stmt.where(Skill.dimension == dimension)
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        (
            await db.scalars(
                stmt.order_by(Skill.code, Skill.id).offset((page - 1) * page_size).limit(page_size)
            )
        ).all()
    )
    ancestors = {s.id: s for s in rows}
    needed = {s.parent_id for s in rows if s.parent_id}
    for _depth in range(16):
        if not needed:
            break
        parents = (
            await db.scalars(
                select(Skill).where(Skill.id.in_(needed), Skill.taxonomy_version_id == chosen.id)
            )
        ).all()
        ancestors.update({s.id: s for s in parents})
        needed = {s.parent_id for s in parents if s.parent_id and s.parent_id not in ancestors}
    result = []
    for skill in rows:
        path: list[str] = []
        node: Skill | None = skill
        visited = set()
        while node and node.id not in visited:
            path.insert(0, node.name)
            visited.add(node.id)
            node = ancestors.get(node.parent_id) if node.parent_id else None
        profile = diagnostic_profile(skill.code) if chosen.version == "v2-diagnostic" else None
        result.append(
            TaggingSkill(
                id=skill.id,
                code=skill.code,
                name=skill.name,
                dimension=getattr(skill.dimension, "value", str(skill.dimension)),
                taxonomy_version_id=chosen.id,
                path=path,
                description=skill.description,
                practice_focus=(profile or {}).get("practice_focus"),
            )
        )
    return TaggingCatalog(
        items=result,
        releases=versions,
        taxonomy_version_id=chosen.id,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/questions/{question_id}/proposal", response_model=ReviewProposal)
async def get_question_diagnostic_proposal(
    question_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_role(UserRole.ADMIN)),
) -> ReviewProposal:
    return await review_proposal(db, question_id)
