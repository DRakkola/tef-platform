"""Grade imported response contracts without discarding their exact policies."""

from typing import Any

from app.modules.admin.bank_contract.validator import normalize_answer
from app.modules.assessments.enums import ScoringStatus
from app.modules.assessments.models import AttemptAnswer
from app.modules.assessments.scoring_strategies import ItemScoreResult


def score_portable(data: dict[str, Any], answer: AttemptAnswer | None) -> ItemScoreResult:
    maximum = float(data.get("points", 1))

    def outcome(status, ratio=0.0):
        return ItemScoreResult(
            raw_score=round(maximum * ratio, 4),
            max_score=maximum,
            normalized_score=round(100 * ratio, 2),
            is_correct=None
            if status == ScoringStatus.PENDING_EVALUATION
            else status == ScoringStatus.CORRECT,
            scoring_status=status,
        )

    if answer is None:
        return outcome(ScoringStatus.MISSING)
    try:
        contract = data["scoring_payload"]["portable_bank_v2"]
        typ, config, key = (
            contract["response_type"],
            contract["response_config"],
            contract["answer_key"],
        )
    except KeyError, TypeError:
        return outcome(ScoringStatus.INVALID_RESPONSE)
    payload = answer.response_payload
    present = bool(
        answer.selected_option_id or answer.selected_option_ids or answer.text_response or payload
    )
    if not present:
        return outcome(ScoringStatus.MISSING)
    if key is None or typ in {"LONG_TEXT", "SPOKEN_RESPONSE", "INTERACTION"}:
        return outcome(ScoringStatus.PENDING_EVALUATION)
    try:
        ratio = _ratio(typ, config, key, contract["option_ids"], answer)
    except KeyError, ValueError, TypeError:
        return outcome(ScoringStatus.INVALID_RESPONSE)
    status = (
        ScoringStatus.CORRECT
        if ratio == 1
        else ScoringStatus.PARTIAL
        if ratio > 0
        else ScoringStatus.INCORRECT
    )
    return outcome(status, ratio)


def _ratio(typ, config, key, option_ids, answer):
    payload = answer.response_payload
    if typ in {"SINGLE_CHOICE", "MULTIPLE_CHOICE"}:
        selected = answer.selected_option_ids or (
            [answer.selected_option_id] if answer.selected_option_id else []
        )
        if not selected:
            if isinstance(payload, list):
                selected = payload
            elif isinstance(payload, dict):
                selected = payload.get("selected_option_ids") or (
                    [payload["selected_option_id"]] if payload.get("selected_option_id") else []
                )
        if not isinstance(selected, list):
            raise ValueError("Invalid selections")
        values = [option_ids.get(str(v), str(v)) for v in selected]
        if len(set(values)) != len(values) or not set(values) <= set(option_ids.values()):
            raise ValueError("Unknown or repeated choices")
        lower, upper = (
            (1, 1)
            if typ == "SINGLE_CHOICE"
            else (config["min_selections"], config["max_selections"])
        )
        if not lower <= len(values) <= upper:
            raise ValueError("Selection cardinality")
        correct = set(key["correct_option_ids"])
        if typ == "MULTIPLE_CHOICE" and config["scoring_policy"] == "PARTIAL_BY_CORRECT_UNIT":
            if not correct:
                raise ValueError("Empty answer key")
            return max(
                0.0, (len(set(values) & correct) - len(set(values) - correct)) / len(correct)
            )
        return float(set(values) == correct)
    if typ == "MATCHING":
        if not isinstance(payload, dict):
            raise TypeError("Expected pair mapping")
        expected = {p["left_id"]: p["right_id"] for p in key["pairs"]}
        if not set(payload) <= set(expected) or any(
            v not in {r["item_id"] for r in config["right_items"]} for v in payload.values()
        ):
            raise ValueError("Unknown matching item")
        if not config["allow_target_reuse"] and len(set(payload.values())) != len(payload):
            raise ValueError("Target reuse")
        matches = sum(payload.get(left) == right for left, right in expected.items())
        return _policy_ratio(matches, len(expected), config["scoring_policy"])
    if typ == "ORDERING":
        sequence = payload.get("sequence") if isinstance(payload, dict) else payload
        allowed = {item["item_id"] for item in config["items"]}
        if (
            not isinstance(sequence, list)
            or len(sequence) != len(allowed)
            or set(sequence) != allowed
        ):
            raise ValueError("Expected a permutation of all items")
        matches = max(
            sum(a == b for a, b in zip(sequence, expected, strict=True))
            for expected in key["accepted_sequences"]
        )
        return _policy_ratio(matches, len(allowed), config["scoring_policy"])
    if typ == "SHORT_TEXT":
        value = (
            answer.text_response
            if answer.text_response is not None
            else payload.get("text")
            if isinstance(payload, dict)
            else None
        )
        if not isinstance(value, str) or (
            config["max_characters"] is not None and len(value) > config["max_characters"]
        ):
            raise ValueError("Invalid text response")
        return float(_text_matches(value, key))
    if typ == "GAP_FILL":
        gap_values = payload.get("gaps", payload) if isinstance(payload, dict) else None
        gaps = {g["gap_id"]: g for g in config["gaps"]}
        if not isinstance(gap_values, dict) or not set(gap_values) <= set(gaps):
            raise ValueError("Invalid gap mapping")
        matches = 0
        for expected in key["gaps"]:
            value = gap_values.get(expected["gap_id"])
            if value is None:
                continue
            if not isinstance(value, str):
                raise TypeError("Gap values must be strings")
            if gaps[expected["gap_id"]]["input_type"] == "CHOICE":
                if value not in {o["option_id"] for o in gaps[expected["gap_id"]]["options"]}:
                    raise ValueError("Unknown gap choice")
                matches += value in expected["correct_option_ids"]
            else:
                matches += _text_matches(value, expected)
        return _policy_ratio(matches, len(gaps), config["scoring_policy"])
    raise ValueError("Unsupported portable response type")


def _policy_ratio(matches, total, policy):
    if not total:
        raise ValueError("Empty answer key")
    if policy not in {"EXACT", "PARTIAL_BY_CORRECT_UNIT"}:
        raise ValueError("Unknown scoring policy")
    return float(matches == total) if policy == "EXACT" else matches / total


def _text_matches(value, key):
    normalized = normalize_answer(value, key["normalization"])
    return any(
        normalized == normalize_answer(expected, key["normalization"])
        for expected in key["accepted_answers"]
    )
