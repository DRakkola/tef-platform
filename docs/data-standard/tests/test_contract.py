"""Meaningful conformance checks for portable bank data; no application or database."""

import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("tef_portable_contract", ROOT / "validate_bank.py")
contract = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = contract
SPEC.loader.exec_module(contract)


def reference(name="tef-canada-reference.bank.json"):
    return contract.load_json(ROOT / "examples" / name)


def codes(bank, ready=False, root=None):
    return {
        i.code
        for i in contract.validate_bank(bank, ready=ready, package_root=root or ROOT / "examples")
        if i.severity == "ERROR"
    }


def ref(identifier):
    return {"id": identifier, "revision": 1}


@pytest.fixture
def ready_bank():
    bank = reference()
    bank["export_purpose"] = "DATA"
    bank["sources"] = []
    bank["assets"] = []
    bank["rubrics"] = []
    bank["stimuli"] = bank["stimuli"][:1]
    bank["questions"] = bank["questions"][:1]
    bank["question_groups"] = bank["question_groups"][:1]
    for name in ("stimuli", "questions", "question_groups"):
        for entity in bank[name]:
            entity["provenance"]["generator"]["model"] = "unit-test-fixture"
            entity["review"] = {
                "status": "REVIEWED",
                "reviewer_ref": "unit-test-editor",
                "reviewed_at": "2026-11-16T00:00:00Z",
                "notes": None,
            }
    bank["questions"][0]["answer_review"] = copy.deepcopy(bank["questions"][0]["review"])
    bank["question_groups"][0]["classification"]["mapping_status"] = "REVIEWED"
    return bank


@pytest.mark.parametrize(
    "name", ["tef-canada-reference.bank.json", "practice-extensions.bank.json", "empty.bank.json"]
)
def test_bundled_examples_are_ingestible(name):
    assert codes(reference(name)) == set()


def test_reference_is_honest_about_missing_audio_and_review():
    errors = codes(reference(), ready=True)
    assert {
        "EXAMPLE_NOT_DELIVERABLE",
        "ASSET_INCOMPLETE",
        "AUDIO_DURATION_MISSING",
        "REVIEW_PENDING",
        "GENERATOR_INCOMPLETE",
        "EXAM_MAPPING_PENDING",
    } <= errors


def test_exam_examples_cover_all_required_arrangements():
    bank = reference()
    tasks = {g["classification"]["task_code"] for g in bank["question_groups"]}
    assert {
        "CE_DAILY_DOCUMENT",
        "CE_ADMIN_PRO",
        "CE_CLOZE_TEXT",
        "CE_MULTI_DOCUMENT",
        "CE_GRAPH",
        "CO_RADIO_INTERVIEW",
        "CO_CONVERSATION_IMAGE",
        "EE_A_CONTINUATION",
        "EE_B_OPINION",
        "EO_A_INFORMATION",
        "EO_B_PERSUASION",
    } <= tasks
    assert len(bank["questions"]) == 14
    assert len(bank["question_groups"]) == 11


def test_examples_cover_nine_response_types():
    types = {
        q["response_type"]
        for b in (reference(), reference("practice-extensions.bank.json"))
        for q in b["questions"]
    }
    assert types == {
        "SINGLE_CHOICE",
        "MULTIPLE_CHOICE",
        "MATCHING",
        "ORDERING",
        "GAP_FILL",
        "SHORT_TEXT",
        "LONG_TEXT",
        "SPOKEN_RESPONSE",
        "INTERACTION",
    }


def test_reviewed_dependency_closure_can_pass_readiness(ready_bank):
    assert codes(ready_bank, ready=True) == set()


def test_missing_key_stages_but_cannot_deliver(ready_bank):
    ready_bank["questions"][0]["answer_key"] = None
    assert codes(ready_bank) == set()
    assert "ANSWER_MISSING" in codes(ready_bank, ready=True)


@pytest.mark.parametrize(
    "mutation,expected",
    [
        (
            lambda b: b["questions"][0]["answer_key"].update(correct_option_ids=["Z"]),
            "ANSWER_OPTION",
        ),
        (
            lambda b: b["questions"][0]["answer_key"].update(correct_option_ids=["A", "B"]),
            "SINGLE_CHOICE_KEY",
        ),
        (lambda b: b["questions"][0]["options"][1].update(option_id="A"), "DUPLICATE_ID"),
        (lambda b: b["question_groups"][0]["questions"][0].update(revision=99), "BROKEN_REFERENCE"),
        (lambda b: b["questions"][0]["targets"][0].update(block_id="MISSING"), "TARGET_MISSING"),
        (
            lambda b: b["questions"][0]["feedback"]["evidence"][0].update(
                quote="invented quotation"
            ),
            "EVIDENCE_QUOTE",
        ),
        (
            lambda b: b["question_groups"][0]["classification"].update(module_code="CO"),
            "PROFILE_MODULE",
        ),
        (lambda b: b["questions"][0].update(format_code="UNKNOWN"), "FORMAT_UNKNOWN"),
        (
            lambda b: b["questions"][0]["metadata"]["skill_tags"][0].update(code="UNKNOWN"),
            "SKILL_UNKNOWN",
        ),
        (lambda b: b["questions"][0]["review"].update(reviewer_ref=None), "REVIEW_ATTRIBUTION"),
        (lambda b: b["questions"][0]["response_config"].update(unknown=True), "SCHEMA"),
    ],
)
def test_integrity_failures_cannot_be_staged(ready_bank, mutation, expected):
    mutation(ready_bank)
    assert expected in codes(ready_bank)


def test_three_choice_item_is_staging_only(ready_bank):
    ready_bank["questions"][0]["options"].pop()
    assert codes(ready_bank) == set()
    assert "EXAM_FOUR_OPTIONS" in codes(ready_bank, ready=True)


def test_evidence_cannot_escape_group(ready_bank):
    extra = copy.deepcopy(ready_bank["stimuli"][0])
    extra["id"] = "ST:UNRELATED"
    ready_bank["stimuli"].append(extra)
    ready_bank["questions"][0]["feedback"]["evidence"][0]["target"]["stimulus"] = ref(extra["id"])
    assert "CONTEXT_MISMATCH" in codes(ready_bank)


def test_gap_question_requires_explicit_gap_target():
    bank = reference()
    q = next(q for q in bank["questions"] if q["id"] == "Q:CLOZE:G1")
    q["targets"][0] = {"kind": "BLOCK", "stimulus": ref("ST:CLOZE"), "block_id": "P1"}
    assert "EXAM_GAP_TARGET" in codes(bank)


def test_missing_gap_id_is_detected():
    bank = reference()
    q = next(q for q in bank["questions"] if q["id"] == "Q:CLOZE:G1")
    q["targets"][0]["gap_id"] = "MISSING"
    assert "TARGET_INVALID" in codes(bank)


def test_field_quote_must_be_literal_value():
    bank = reference()
    q = next(q for q in bank["questions"] if q["id"] == "Q:BOOKING:PARTY")
    q["feedback"]["evidence"][0]["quote"] = "Nombre de personnes : 4"
    assert "EVIDENCE_QUOTE" in codes(bank)


def test_listening_is_one_event_for_two_questions():
    bank = reference()
    g = next(g for g in bank["question_groups"] if g["id"] == "GR:INTERVIEW")
    assert len(g["presentation"]["playback_events"]) == 1
    assert len(g["presentation"]["playback_events"][0]["question_refs"]) == 2
    g["presentation"]["playback_events"].append(
        copy.deepcopy(g["presentation"]["playback_events"][0])
    )
    g["presentation"]["playback_events"][1]["event_id"] = "PLAY2"
    assert "AUDIO_REPLAY" in codes(bank)


def test_exposed_listening_transcript_is_rejected():
    bank = reference()
    st = next(st for st in bank["stimuli"] if st["id"] == "ST:INTERVIEW")
    st["blocks"][1]["audience"] = "CANDIDATE"
    assert "TRANSCRIPT_EXPOSED" in codes(bank)


def test_audio_event_requires_question_dependency():
    bank = reference()
    q = next(q for q in bank["questions"] if q["id"] == "Q:INTERVIEW:START")
    q["targets"][0]["block_id"] = "TRANSCRIPT"
    assert "AUDIO_QUESTION_TARGET" in codes(bank)


def test_production_requirements_are_checked():
    bank = reference()
    q = next(q for q in bank["questions"] if q["id"] == "Q:EE:B")
    q["response_config"]["minimum_arguments"] = 2
    assert "WRITING_ARGUMENTS" in codes(bank)
    q["response_config"]["min_words"] = 80
    assert "WRITING_REQUIREMENTS" in codes(bank)


def test_roleplay_requires_whole_interaction_evaluation():
    bank = reference()
    q = next(q for q in bank["questions"] if q["id"] == "Q:EO:A")
    q["evaluation"]["assessment_unit"] = "WHOLE_TASK"
    assert "ASSESSMENT_UNIT" in codes(bank)


def test_practice_cannot_claim_exam_profile():
    bank = reference("practice-extensions.bank.json")
    bank["question_groups"][0]["profile_code"] = "CA_CE"
    assert "PRACTICE_PROFILE" in codes(bank)


@pytest.mark.parametrize(
    "path", ["../secret.mp3", "C:/secret.mp3", "/tmp/secret.mp3", "assets\\file.svg"]
)
def test_unsafe_asset_paths_are_rejected(path):
    bank = reference()
    bank["assets"][0]["locator"]["path"] = path
    assert "ASSET_PATH" in codes(bank)


def test_media_tampering_is_rejected():
    bank = reference()
    bank["assets"][0]["sha256"] = "0" * 64
    assert "ASSET_CHECKSUM" in codes(bank)


def test_external_signed_media_reference_is_not_canonical():
    bank = reference()
    bank["assets"][0]["locator"] = {
        "kind": "EXTERNAL_REFERENCE",
        "uri": "https://example.com/audio?token=private",
    }
    assert "ASSET_URI" in codes(bank)


def test_audio_interval_is_bounded_by_asset():
    bank = reference()
    asset = next(a for a in bank["assets"] if a["id"] == "AS:INTERVIEW")
    asset["duration_ms"] = 1000
    q = next(q for q in bank["questions"] if q["id"] == "Q:INTERVIEW:START")
    q["feedback"]["evidence"] = [
        {
            "target": {
                "kind": "AUDIO_INTERVAL",
                "stimulus": ref("ST:INTERVIEW"),
                "block_id": "AUDIO",
                "start_ms": 500,
                "end_ms": 1500,
            },
            "quote": None,
            "note": "Example",
        }
    ]
    assert "TARGET_INVALID" in codes(bank)


def test_derivation_cycles_are_rejected(ready_bank):
    ready_bank["questions"][0]["provenance"]["derived_from"] = [
        {"entity_type": "question", "ref": ref(ready_bank["questions"][0]["id"])}
    ]
    assert "DERIVATION_CYCLE" in codes(ready_bank)


def test_edit_requires_new_revision(ready_bank):
    changed = copy.deepcopy(ready_bank)
    changed["questions"][0]["prompt"][0]["runs"][0]["text"] += " Nouvelle formulation."
    assert contract.compare_revisions(changed, ready_bank)[0].code == "REVISION_REUSED"
    changed["questions"][0]["revision"] += 1
    assert contract.compare_revisions(changed, ready_bank) == []


@pytest.mark.parametrize("text", ['{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}'])
def test_non_json_or_duplicate_values_are_rejected(tmp_path, text):
    source = tmp_path / "invalid.json"
    source.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        contract.load_json(source)


def test_rejects_non_nfc_text(ready_bank):
    ready_bank["stimuli"][0]["editorial_title"] = "Cafe\u0301"
    assert "UNICODE_NFC" in codes(ready_bank)


def test_catalog_codes_are_unique_and_profiles_are_sourced():
    catalog = contract.load_json(ROOT / "catalog.json")
    for collection in ("tasks", "formats", "skills"):
        names = [x["code"] for x in catalog[collection]]
        assert len(names) == len(set(names))
    assert len(catalog["profiles"]) == 6
    assert set(catalog["sources"]) == {"format", "scoring", "CE", "CO", "EE", "EO"}


def test_schema_is_standalone_and_versioned():
    schema = json.loads((ROOT / "bank.schema.json").read_text(encoding="utf-8"))
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["additionalProperties"] is False
    assert schema["properties"]["schema_version"]["const"] == "tef.bank.v2.0.0"


def test_preserved_source_metadata_is_not_interpreted_as_contract_fields(ready_bank):
    ready_bank["questions"][0]["source_metadata"] = {
        "source_annotation": {
            "kind": "publisher-specific",
            "stimulus": "free text",
            "block_id": "old-label",
        }
    }
    assert codes(ready_bank, ready=True) == set()


@pytest.mark.parametrize(
    "identifier,mutation,expected",
    [
        (
            "Q:PR:MATCH",
            lambda q: q["answer_key"]["pairs"][0].update(right_id="MISSING"),
            "MATCHING_KEY",
        ),
        (
            "Q:PR:MATCH",
            lambda q: q["answer_key"]["pairs"][0].update(right_id="R1"),
            "MATCHING_REUSE",
        ),
        (
            "Q:PR:ORDER",
            lambda q: q["answer_key"].update(accepted_sequences=[["S1", "S2"]]),
            "ORDERING_KEY",
        ),
        (
            "Q:PR:GAP",
            lambda q: q["answer_key"]["gaps"][0].update(correct_option_ids=["MISSING"]),
            "GAP_CHOICE_KEY",
        ),
        ("Q:PR:GAP", lambda q: q["targets"].pop(), "GAP_TARGETS"),
        (
            "Q:PR:MULTI",
            lambda q: q["response_config"].update(max_selections=1),
            "UNANSWERABLE_CONFIG",
        ),
    ],
)
def test_practice_answer_invariants(identifier, mutation, expected):
    bank = reference("practice-extensions.bank.json")
    question = next(q for q in bank["questions"] if q["id"] == identifier)
    mutation(question)
    assert expected in codes(bank)


def test_duplicate_gap_options_rejected_even_without_an_answer_key():
    bank = reference("practice-extensions.bank.json")
    question = next(q for q in bank["questions"] if q["id"] == "Q:PR:GAP")
    question["answer_key"] = None
    question["response_config"]["gaps"][0]["options"][1]["option_id"] = "A"
    assert "DUPLICATE_ID" in codes(bank)


def test_normalization_preserves_accents_unless_explicitly_disabled():
    rules = reference("practice-extensions.bank.json")["questions"][-2]["answer_key"][
        "normalization"
    ]
    assert contract.normalize_answer("  ÉTÉ  ", rules) == "été"
    rules["accent_sensitive"] = False
    assert contract.normalize_answer("  ÉTÉ  ", rules) == "ete"
    rules["punctuation_sensitive"] = False
    assert contract.normalize_answer("Bonjour !", rules) == "bonjour"


def test_text_key_cannot_normalize_to_empty_answer():
    bank = reference("practice-extensions.bank.json")
    question = next(q for q in bank["questions"] if q["id"] == "Q:PR:SHORT")
    question["answer_key"]["accepted_answers"] = ["..."]
    question["answer_key"]["normalization"]["punctuation_sensitive"] = False
    assert "ANSWER_TEXT_EMPTY" in codes(bank)


def test_source_level_cannot_lose_its_original_label(ready_bank):
    level = ready_bank["questions"][0]["metadata"]["level"]
    level.update(normalized_value="A2", basis="SOURCE", status="REVIEWED", source_value=None)
    assert "LEVEL_SOURCE_MISSING" in codes(ready_bank, ready=True)


def test_inline_source_emphasis_is_supported(ready_bank):
    ready_bank["questions"][0]["prompt"][0]["runs"][0]["marks"] = ["EMPHASIS"]
    assert codes(ready_bank, ready=True) == set()


def test_partial_overlap_cannot_replay_a_recording():
    bank = reference()
    group = next(g for g in bank["question_groups"] if g["id"] == "GR:INTERVIEW")
    stimulus = next(s for s in bank["stimuli"] if s["id"] == "ST:INTERVIEW")
    duplicate = copy.deepcopy(stimulus["blocks"][0])
    duplicate["block_id"] = "AUDIO2"
    duplicate["segment"] = {"start_ms": 1000, "end_ms": 2000}
    stimulus["blocks"].append(duplicate)
    event = copy.deepcopy(group["presentation"]["playback_events"][0])
    event["event_id"] = "PLAY2"
    event["audio_target"]["block_id"] = "AUDIO2"
    group["presentation"]["playback_events"].append(event)
    assert "AUDIO_REPLAY" in codes(bank)


@pytest.mark.parametrize(
    "body",
    [
        "<script>alert(1)</script>",
        '<image href="https://example.com/remote.png"/>',
        '<rect onload="alert(1)"/>',
        "<foreignObject><p>HTML</p></foreignObject>",
        '<rect style="fill: url(https://example.com/remote)"/>',
    ],
)
def test_active_svg_is_rejected(tmp_path, body):
    bank = reference()
    content = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="240">{body}</svg>'.encode()
    )
    (tmp_path / "unsafe.svg").write_bytes(content)
    asset = bank["assets"][0]
    asset.update(
        locator={"kind": "PACKAGE", "path": "unsafe.svg"},
        sha256=hashlib.sha256(content).hexdigest(),
        byte_size=len(content),
    )
    assert "SVG_UNSAFE" in codes(bank, root=tmp_path)


def test_unmeasured_local_svg_is_staged_as_missing_metadata():
    bank = reference()
    bank["assets"][0].update(width_px=None, height_px=None)
    assert codes(bank) == set()
    assert "IMAGE_DIMENSIONS_MISSING" in codes(bank, ready=True)
