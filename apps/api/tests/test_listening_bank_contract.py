"""Audio-only stimuli must not require a candidate-visible written transcript."""

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from app.modules.admin.bank_contract.validator import ROOT


def stimulus_validator():
    schema = json.loads((ROOT / "bank.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator({"$ref": "#/$defs/stimulus", "$defs": schema["$defs"]})


def stimulus():
    fixture = Path(__file__).parent / "fixtures/portable_bank_v21.json"
    return json.loads(fixture.read_text(encoding="utf-8"))["stimuli"][0]


def test_audio_accepts_null_written_presentation():
    value = stimulus()
    value.update(content_type="AUDIO", student_presentation=None)
    assert not list(stimulus_validator().iter_errors(value))


@pytest.mark.parametrize("content_type", ["DOCUMENT", "TEXT", "IMAGE", "GRAPH", "MIXED"])
def test_non_audio_still_requires_written_presentation(content_type):
    value = stimulus()
    value.update(content_type=content_type, student_presentation=None)
    assert list(stimulus_validator().iter_errors(value))


def test_audio_does_not_accept_malformed_written_presentation():
    value = stimulus()
    value.update(content_type="AUDIO", student_presentation={"markdown": "Incomplete"})
    assert list(stimulus_validator().iter_errors(value))


def test_audio_still_requires_explicit_presentation_field():
    value = stimulus()
    value["content_type"] = "AUDIO"
    del value["student_presentation"]
    assert list(stimulus_validator().iter_errors(value))
