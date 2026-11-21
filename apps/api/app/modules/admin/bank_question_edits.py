"""Maintain stable option identities and the imported choice answer contract during edits."""

import copy
import uuid

from app.core.exceptions import AppException
from app.modules.assessments.models import QuestionOption


def update_options(question, inputs):
    existing = {o.id: o for o in question.options}
    ids = [o.id for o in inputs if o.id]
    if len(ids) != len(set(ids)) or any(identity not in existing for identity in ids):
        raise AppException(
            "Option IDs must belong to this question and be unique", "INVALID_OPTION_ID", 422
        )
    options = []
    for position, data in enumerate(inputs):
        option = existing.get(data.id) if data.id else None
        if option is None:
            option = QuestionOption(id=uuid.uuid4(), question_id=question.id)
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
    question.options = options
    portable = (question.scoring_payload or {}).get("portable_bank_v2")
    if not portable or question.response_type not in {"single_choice", "multiple_choice"}:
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
        # Preserve rich blocks when their visible option text was not changed.
        from app.modules.admin.bank_import_mapping import public_text

        if not source.get("blocks") or (
            source.get("blocks") and public_text(source["blocks"]) != option.content
        ):
            source["blocks"] = [
                {
                    "type": "paragraph",
                    "block_id": "OPTION:" + option.id.hex,
                    "audience": "CANDIDATE",
                    "runs": [{"type": "text", "text": option.content}],
                }
            ]
        canonical.append(source)
    key = (
        {"correct_option_ids": [mapping[str(o.id)] for o in options if o.is_correct]}
        if any(o.is_correct for o in options)
        else None
    )
    portable.update(option_ids=mapping, answer_key=key)
    question.scoring_payload = {**(question.scoring_payload or {}), "portable_bank_v2": portable}
    if question.bank_payload:
        question.bank_payload = {
            **copy.deepcopy(question.bank_payload),
            "options": canonical,
            "answer_key": key,
        }
