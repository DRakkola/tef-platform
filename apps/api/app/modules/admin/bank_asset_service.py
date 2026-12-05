"""Resolve declared candidate assets without exposing storage keys or private manifests."""

import asyncio
import uuid
from pathlib import PurePosixPath

from sqlalchemy import select, tuple_

from app.core.exceptions import AppException
from app.modules.admin.models import MediaAsset
from app.modules.assessments.bank_models import (
    QuestionBankAsset,
    QuestionBankRevision,
    StimulusVersion,
)
from app.modules.assessments.bank_schemas import (
    ResolvedBankAsset,
    ResolvedBankAssetList,
    StudentPresentation,
)
from app.modules.assessments.models import Stimulus


async def resolve_stimulus_assets(db, storage, stimulus_id: uuid.UUID, version, page, page_size):
    if version is None:
        stimulus = await db.get(Stimulus, stimulus_id)
        if not stimulus:
            raise AppException("Stimulus not found", "NOT_FOUND", 404)
        presentation = stimulus.student_presentation
        blocks = stimulus.content_blocks or []
    else:
        row = await db.scalar(
            select(StimulusVersion).where(
                StimulusVersion.stimulus_id == stimulus_id, StimulusVersion.version == version
            )
        )
        if not row:
            raise AppException("Stimulus revision not found", "NOT_FOUND", 404)
        presentation = row.snapshot_payload.get("student_presentation")
        blocks = row.snapshot_payload.get("content_blocks") or []
    references = StudentPresentation.model_validate(presentation).asset_refs if presentation else []
    from app.modules.assessments.bank_schemas import AssetReference

    audio = [
        AssetReference.model_validate(block["asset"])
        for block in blocks
        if block.get("type") == "audio" and block.get("audience") == "CANDIDATE"
    ]
    return await resolve_candidate_assets(
        db, storage, [*references, *audio], page, page_size, optional_references=audio
    )


async def resolve_candidate_assets(
    db, storage, references, page, page_size, *, allow_missing=False, optional_references=()
):
    references = list({(ref.id, ref.revision): ref for ref in references}.values())
    optional = {(ref.id, ref.revision) for ref in optional_references}
    selected = references[(page - 1) * page_size : page * page_size]
    result = []
    if selected:
        pairs = [(r.id, r.revision) for r in selected]
        rows = (
            await db.execute(
                select(QuestionBankAsset, MediaAsset, QuestionBankRevision)
                .join(MediaAsset, MediaAsset.id == QuestionBankAsset.media_asset_id)
                .join(
                    QuestionBankRevision,
                    (QuestionBankRevision.entity_kind == "assets")
                    & (QuestionBankRevision.external_id == QuestionBankAsset.external_id)
                    & (QuestionBankRevision.source_revision == QuestionBankAsset.source_revision),
                )
                .where(
                    tuple_(QuestionBankAsset.external_id, QuestionBankAsset.source_revision).in_(
                        pairs
                    )
                )
            )
        ).all()
        lookup = {
            (a.external_id, a.source_revision): (media, registry) for a, media, registry in rows
        }
        for ref in selected:
            entry = lookup.get((ref.id, ref.revision))
            if not entry or entry[0].is_public:
                if allow_missing or (not entry and (ref.id, ref.revision) in optional):
                    continue
                raise AppException(
                    "Declared private asset is unavailable", "ASSET_UNAVAILABLE", 409
                )
            media, registry = entry
            locator = registry.canonical_payload["record"].get("locator") or {}
            path = locator.get("path", "")
            if (
                locator.get("kind") != "PACKAGE"
                or not path.startswith("assets/")
                or ".." in PurePosixPath(path).parts
                or any(c in path for c in ("\\", "%", ":"))
            ):
                raise AppException("Invalid asset alias", "ASSET_UNAVAILABLE", 409)
            url = await asyncio.to_thread(
                storage.generate_presigned_url, media.storage_object_key, 300
            )
            result.append(
                ResolvedBankAsset(
                    asset=ref, path=path, url=url, media_type=media.content_type, expires_in=300
                )
            )
    return ResolvedBankAssetList(
        items=result, total=len(references), page=page, page_size=page_size
    )


async def resolve_document_assets(db, storage, question, page, page_size):
    from app.modules.assessments.schemas import QuestionStudentResponse

    public = QuestionStudentResponse.model_validate(question)
    documents = public.documents or ([public.stimulus] if public.stimulus else [])
    references = []
    for document in documents:
        if document.student_presentation:
            references.extend(document.student_presentation.asset_refs)
        references.extend(image.asset for image in document.images)
    references.extend(option.image.asset for option in public.options if option.image)
    audio = [asset for document in documents for asset in document.audio_assets]
    return await resolve_candidate_assets(
        db, storage, [*references, *audio], page, page_size, optional_references=audio
    )
