"""Explicit portable-to-runtime projections; canonical authoring records remain private."""

import copy
import uuid
from typing import Any

from app.modules.admin.bank_contract.validator import block_text, key
from app.modules.admin.bank_package import MODULES, PreparedBank, digest
from app.modules.assessments.enums import QuestionType


def public_text(blocks: list[dict[str, Any]]) -> str:
    texts = []
    for block in blocks:
        if block["audience"] != "CANDIDATE":
            continue
        if block["type"] == "image":
            texts.append(block.get("caption") or "[Image]")
        elif block["type"] == "audio":
            texts.append("[Audio]")
        else:
            texts.append(block_text(block))
    return "\n\n".join(text for text in texts if text)


def canonical_envelope(prepared: PreparedBank, record: dict) -> dict:
    return {
        "schema_version": prepared.bank["schema_version"],
        "catalog_version": prepared.bank["catalog_version"],
        "record": copy.deepcopy(record),
    }


def stimulus_fields(prepared: PreparedBank, record: dict) -> dict:
    return {
        "external_id": record["id"],
        "source_revision": record["revision"],
        "title": record["editorial_title"] or record["id"],
        "modality": prepared.stimulus_modalities[key(record)],
        "content_type": record["content_type"],
        "content_blocks": copy.deepcopy(record["blocks"]),
        "content_text": public_text(record["blocks"]),
        "text_format": "plain_text",
        "student_presentation": copy.deepcopy(record.get("student_presentation")),
        "source_metadata": {
            k: copy.deepcopy(record[k]) for k in ("review", "source_metadata", "content_subtype")
        },
        "provenance_payload": copy.deepcopy(record["provenance"]),
    }


def primary_stimulus(prepared: PreparedBank, question: dict) -> tuple[str, int] | None:
    groups = [
        g
        for g in prepared.bank["question_groups"]
        if any(key(r) == key(question) for r in g["questions"])
    ]
    if question["targets"]:
        return key(question["targets"][0]["stimulus"])
    ordered = [key(s["stimulus"]) for s in groups[0]["stimuli"]] if groups else []
    shared = set(ordered)
    for group in groups[1:]:
        shared &= {key(s["stimulus"]) for s in group["stimuli"]}
    return next((s for s in ordered if s in shared), None)


def question_fields(record: dict, question_id: uuid.UUID) -> tuple[dict, list[dict]]:
    response = record["response_type"].lower()
    qtype = {
        "single_choice": QuestionType.SINGLE_CHOICE,
        "multiple_choice": QuestionType.MULTIPLE_CHOICE,
    }.get(response, QuestionType.TEXT_INPUT)
    options = []
    option_ids = {}
    correct = (record["answer_key"] or {}).get("correct_option_ids", [])
    feedback = {f["option_id"]: f for f in record["feedback"]["option_feedback"]}
    for index, option in enumerate(record["options"]):
        option_id = uuid.uuid5(question_id, option["option_id"])
        option_ids[str(option_id)] = option["option_id"]
        details = feedback.get(option["option_id"], {})
        content = public_text(option["blocks"])
        if record["format_code"] == "CO_AUDIO_IMAGE_MC4" and content == "[Image]":
            content = f"Image {option['source_label'] or chr(65 + index)}"
        options.append(
            {
                "id": option_id,
                "question_id": question_id,
                "content": content or option["source_label"] or option["option_id"],
                "order_index": index,
                "is_correct": option["option_id"] in correct,
                "explanation": details.get("explanation"),
            }
        )
    level = record["metadata"]["level"]["normalized_value"]
    fields = {
        "external_id": record["id"],
        "source_revision": record["revision"],
        "bank_payload": copy.deepcopy(record),
        "prompt": public_text(record["prompt"]),
        "instructions": record["instruction"],
        "question_type": qtype,
        "response_type": response,
        "status": "draft",
        "is_live_delivered": False,
        "points": 1,
        "penalty_points": 0,
        "level": level or "",
        "target_cefr": level,
        "difficulty": record["metadata"]["difficulty"] or 3,
        "explanation": record["feedback"]["explanation"],
        "scoring_payload": {
            "portable_bank_v2": {
                "response_type": record["response_type"],
                "response_config": copy.deepcopy(record["response_config"]),
                "answer_key": copy.deepcopy(record["answer_key"]),
                "evaluation": copy.deepcopy(record["evaluation"]),
                "option_ids": option_ids,
            }
        },
    }
    return fields, options


def snapshot_hash(snapshot: dict) -> str:
    data = {
        k: v
        for k, v in snapshot.items()
        if k not in {"snapshot_timestamp", "changelog", "stimulus", "tef_section"}
    }
    data["stimulus_id"] = (snapshot.get("stimulus") or {}).get("id")
    return digest(data)


def group_fields(prepared: PreparedBank, record: dict) -> dict:
    return {
        "title": record["id"],
        "external_id": record["id"],
        "source_revision": record["revision"],
        "instruction": record["instruction"],
        "modality": MODULES[record["classification"]["module_code"]],
        "assembly_policy": record["assembly_policy"],
        "classification": copy.deepcopy(record["classification"]),
        "presentation": copy.deepcopy(record["presentation"]),
        "source_metadata": {
            k: copy.deepcopy(record[k])
            for k in ("source_metadata", "review", "provenance", "mode", "profile_code")
        },
    }
