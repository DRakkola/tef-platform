"""Maintain stable option identities and the imported choice answer contract during edits."""

import copy
import datetime
import uuid

from sqlalchemy import select

from app.core.exceptions import AppException
from app.modules.admin.bank_identity import digest
from app.modules.admin.enums import MediaType
from app.modules.admin.models import MediaAsset
from app.modules.assessments.bank_models import QuestionBankAsset, QuestionBankRevision
from app.modules.assessments.models import QuestionOption

IMAGE_EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


def option_image_blocks(question):
    scoring = question.scoring_payload or {}
    images = dict(scoring.get("option_image_blocks") or {})
    sources = {o["option_id"]: o for o in (question.bank_payload or {}).get("options", [])}
    for option_id, source_id in (
        (scoring.get("portable_bank_v2") or {}).get("option_ids", {}).items()
    ):
        block = next(
            (
                b
                for b in sources.get(source_id, {}).get("blocks", [])
                if b.get("type") == "image" and b.get("audience") == "CANDIDATE"
            ),
            None,
        )
        if block:
            images[option_id] = block
    return images


async def _register_image(db, media_id, actor_id):
    media = await db.get(MediaAsset, media_id, with_for_update=True)
    if (
        not media
        or media.is_public
        or media.media_type != MediaType.IMAGE
        or media.content_type not in IMAGE_EXTENSIONS
        or not media.checksum
    ):
        raise AppException("Use a private PNG, JPEG or WebP upload", "INVALID_OPTION_IMAGE", 422)
    asset_id = f"OPTION:IMAGE:{media.id.hex}"
    registered = await db.scalar(
        select(QuestionBankAsset).where(
            QuestionBankAsset.external_id == asset_id,
            QuestionBankAsset.source_revision == 1,
        )
    )
    if registered:
        if registered.media_asset_id != media.id:
            raise AppException("Image asset registration conflicts", "INVALID_OPTION_IMAGE", 409)
        return {"id": asset_id, "revision": 1}
    binding = QuestionBankAsset(external_id=asset_id, source_revision=1, media_asset_id=media.id)
    db.add(binding)
    await db.flush()
    record = {
        "id": asset_id,
        "revision": 1,
        "kind": "IMAGE",
        "media_type": media.content_type,
        "locator": {
            "kind": "PACKAGE",
            "path": f"assets/{media.id.hex}.{IMAGE_EXTENSIONS[media.content_type]}",
        },
        "sha256": media.checksum,
        "byte_size": media.file_size,
        "duration_ms": None,
        "width_px": None,
        "height_px": None,
        "source_metadata": {},
        "provenance": {
            "origin": "UNKNOWN",
            "source_refs": [],
            "derived_from": [],
            "generator": None,
            "changes": [],
            "creator_ref": None,
            "created_at": datetime.datetime.now(datetime.UTC).isoformat(),
        },
        "review": {"status": "PENDING", "reviewer_ref": None, "reviewed_at": None, "notes": None},
    }
    payload = {
        "schema_version": "tef.bank.v2.1.0",
        "catalog_version": "tef.canada.catalog.v2.1.0",
        "record": record,
    }
    db.add(
        QuestionBankRevision(
            entity_kind="assets",
            external_id=asset_id,
            source_revision=1,
            content_hash=digest(payload),
            canonical_payload=payload,
            target_id=binding.id,
            created_by_user_id=actor_id,
        )
    )
    return {"id": asset_id, "revision": 1}


async def _edit_image(db, incoming, old, actor_id):
    if incoming is None:
        return None
    if not incoming.media_asset_id and not old:
        raise AppException("An image file is required", "INVALID_OPTION_IMAGE", 422)
    block = (
        copy.deepcopy(old)
        if old
        else {
            "block_id": "OPTION_IMAGE",
            "type": "image",
            "audience": "CANDIDATE",
            "caption": None,
            "alternative_text_policy": "ASSISTIVE_ONLY",
        }
    )
    if incoming.media_asset_id:
        block["asset"] = await _register_image(db, incoming.media_asset_id, actor_id)
    block["alternative_text"] = incoming.alternative_text
    return block


async def update_options(db, question, inputs, actor_id):
    existing = {o.id: o for o in question.options}
    ids = [o.id for o in inputs if o.id]
    if len(ids) != len(set(ids)) or any(identity not in existing for identity in ids):
        raise AppException(
            "Option IDs must belong to this question and be unique", "INVALID_OPTION_ID", 422
        )
    scoring = dict(question.scoring_payload or {})
    images = option_image_blocks(question)
    updated_images = {}
    portable = scoring.get("portable_bank_v2")
    strict_images = (question.bank_payload or {}).get("format_code") == "CO_AUDIO_IMAGE_MC4"
    choice_response = question.response_type in {"single_choice", "multiple_choice"}
    options = []
    changed_text = set()
    for position, data in enumerate(inputs):
        option = existing.get(data.id) if data.id else None
        if option is not None and option.content != data.content:
            changed_text.add(str(option.id))
        if option is None:
            option = QuestionOption(id=uuid.uuid4(), question_id=question.id)
        image = images.get(str(option.id))
        if "image" in data.model_fields_set:
            if not choice_response:
                raise AppException(
                    "Only choice questions support option images", "INVALID_OPTION_IMAGE", 422
                )
            image = await _edit_image(db, data.image, image, actor_id)
        if image and choice_response:
            updated_images[str(option.id)] = image
        for field in (
            "content",
            "is_correct",
            "explanation",
            "misconception_type",
            "distractor_rationale",
        ):
            setattr(option, field, getattr(data, field))
        option.order_index = position
        options.append(option)
    if strict_images and (len(options) != 4 or len(updated_images) != 4):
        raise AppException(
            "This format requires four illustrated choices", "INVALID_OPTION_IMAGE", 422
        )
    question.options = options
    if not portable or not choice_response:
        if updated_images:
            scoring["option_image_blocks"] = updated_images
        else:
            scoring.pop("option_image_blocks", None)
        if scoring != (question.scoring_payload or {}):
            question.scoring_payload = scoring
        return
    portable = copy.deepcopy(portable)
    source_options = {o["option_id"]: o for o in (question.bank_payload or {}).get("options", [])}
    old_ids = portable.get("option_ids", {})
    mapping, canonical = {}, []
    for option in options:
        source_id = old_ids.get(str(option.id), "OPT:" + option.id.hex)
        mapping[str(option.id)] = source_id
        source = copy.deepcopy(
            source_options.get(
                source_id, {"option_id": source_id, "source_label": None, "stimulus_target": None}
            )
        )
        blocks = source.get("blocks", [])
        previous_image = images.get(str(option.id))
        image = updated_images.get(str(option.id))
        if previous_image:
            blocks = [
                replacement
                for b in blocks
                if (replacement := image if b["block_id"] == previous_image["block_id"] else b)
                is not None
            ]
        elif image:
            blocks.append(image)
        if not blocks or (str(option.id) in changed_text and not strict_images):
            paragraph = {
                "type": "paragraph",
                "block_id": "OPTION:" + option.id.hex,
                "audience": "CANDIDATE",
                "runs": [{"type": "text", "text": option.content}],
            }
            if not blocks:
                blocks = [paragraph]
            else:
                blocks = [paragraph, *(b for b in blocks if b["type"] != "paragraph")]
        source["blocks"] = blocks
        canonical.append(source)
    key = (
        {"correct_option_ids": [mapping[str(o.id)] for o in options if o.is_correct]}
        if any(o.is_correct for o in options)
        else None
    )
    portable.update(option_ids=mapping, answer_key=key)
    scoring.pop("option_image_blocks", None)
    question.scoring_payload = {**scoring, "portable_bank_v2": portable}
    if question.bank_payload:
        question.bank_payload = {
            **copy.deepcopy(question.bank_payload),
            "options": canonical,
            "answer_key": key,
        }
