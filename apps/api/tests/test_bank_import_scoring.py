"""Imported contracts retain exact response policies in the reusable assessment engine."""

import copy
import importlib
import json
import uuid
from pathlib import Path

import pytest

from app.modules.admin.bank_import_mapping import question_fields
from app.modules.assessments.enums import ScoringStatus
from app.modules.assessments.models import AttemptAnswer
from app.modules.assessments.scoring_strategies import ScoringStrategyRegistry

CASES = json.loads(
    (Path(__file__).parent / "fixtures/portable_response_cases.json").read_text(encoding="utf-8")
)


def score(kind, *, selected=None, payload=None, text=None, configure=None):
    record = copy.deepcopy(CASES[kind])
    if configure:
        configure(record)
    fields, _options = question_fields(record, uuid.uuid4())
    if selected:
        mapping = fields["scoring_payload"]["portable_bank_v2"]["option_ids"]
        selected = [
            next((k for k, v in mapping.items() if v == value), value) for value in selected
        ]
    answer = AttemptAnswer(
        selected_option_ids=selected or [], response_payload=payload, text_response=text
    )
    return ScoringStrategyRegistry.get_strategy(fields["response_type"]).score(fields, answer)


def test_bank_scoring_module_imports_and_score_portable_handles_invalid_contract():
    """P0 regression: module must import and malformed contracts must fail closed."""
    module = importlib.import_module("app.modules.assessments.bank_scoring")
    score_portable = module.score_portable

    result = score_portable(
        {"points": 1, "scoring_payload": {}},
        AttemptAnswer(text_response="hello"),
    )

    assert result.scoring_status == ScoringStatus.INVALID_RESPONSE
    assert result.raw_score == 0
    assert result.max_score == 1.0
    assert result.is_correct is False


@pytest.mark.parametrize(
    "kind,kwargs",
    [
        ("SINGLE_CHOICE", {"selected": ["B"]}),
        ("MULTIPLE_CHOICE", {"selected": ["A", "C"]}),
        ("MATCHING", {"payload": {"L1": "R2", "L2": "R1"}}),
        ("ORDERING", {"payload": ["S1", "S2", "S3"]}),
        ("GAP_FILL", {"payload": {"G1": "A", "G2": "neuf"}}),
        ("SHORT_TEXT", {"text": "lundi"}),
    ],
)
def test_finite_contracts_score_correctly(kind, kwargs):
    result = score(kind, **kwargs)
    assert result.scoring_status == ScoringStatus.CORRECT
    assert result.raw_score == 1


@pytest.mark.parametrize("kind", ["LONG_TEXT", "SPOKEN_RESPONSE", "INTERACTION"])
def test_whole_production_tasks_remain_pending_evaluation(kind):
    result = score(kind, text="Une réponse du candidat.")
    assert result.scoring_status == ScoringStatus.PENDING_EVALUATION
    assert result.is_correct is None and result.raw_score == 0


def test_missing_source_key_is_never_guessed_or_graded_incorrect():
    result = score("SINGLE_CHOICE", selected=["A"], configure=lambda q: q.update(answer_key=None))
    assert result.scoring_status == ScoringStatus.PENDING_EVALUATION


def test_partial_credit_uses_declared_unit_policy():
    assert score("MATCHING", payload={"L1": "R2"}).raw_score == 0.5
    exact = score(
        "MATCHING",
        payload={"L1": "R2"},
        configure=lambda q: q["response_config"].update(scoring_policy="EXACT"),
    )
    assert exact.raw_score == 0
    partial = score(
        "MULTIPLE_CHOICE",
        selected=["A"],
        configure=lambda q: q["response_config"].update(scoring_policy="PARTIAL_BY_CORRECT_UNIT"),
    )
    assert partial.raw_score == 0.5
    assert score("ORDERING", payload=["S2", "S1", "S3"]).raw_score == 0


def test_multiple_accepted_orders_and_text_normalization_are_preserved():
    def variant(q):
        q["answer_key"]["accepted_sequences"].append(["S2", "S1", "S3"])

    assert score("ORDERING", payload=["S2", "S1", "S3"], configure=variant).raw_score == 1
    assert score("SHORT_TEXT", text="  LUNDI  ").raw_score == 1
    assert score("SHORT_TEXT", text="lundi!").raw_score == 0
    assert (
        score(
            "SHORT_TEXT",
            text="lundi!",
            configure=lambda q: q["answer_key"]["normalization"].update(
                punctuation_sensitive=False
            ),
        ).raw_score
        == 1
    )


@pytest.mark.parametrize(
    "kind,kwargs",
    [
        ("SINGLE_CHOICE", {"selected": ["unknown"]}),
        ("SINGLE_CHOICE", {"selected": ["A", "B"]}),
        ("MULTIPLE_CHOICE", {"selected": ["A", "A"]}),
        ("MATCHING", {"payload": {"L1": "R1", "L2": "R1"}}),
        ("MATCHING", {"payload": {"INVALID": "R1"}}),
        ("ORDERING", {"payload": ["S1", "S1", "S3"]}),
        ("GAP_FILL", {"payload": {"unknown": "A"}}),
        ("GAP_FILL", {"payload": {"G1": "unknown"}}),
    ],
)
def test_invalid_contract_submissions_cannot_earn_points(kind, kwargs):
    result = score(kind, **kwargs)
    assert result.scoring_status == ScoringStatus.INVALID_RESPONSE and result.raw_score == 0
