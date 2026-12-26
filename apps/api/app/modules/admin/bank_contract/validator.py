"""Validate the portable data contract without importing the app or connecting to a database.

Run here with: uv run --no-project --python 3.14 --with-requirements requirements.txt python validate_bank.py FILE
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import unicodedata
import wave
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent
COLLECTIONS = ("sources", "assets", "rubrics", "stimuli", "question_groups", "questions")
ENTITY_COLLECTION = {
    "asset": "assets",
    "rubric": "rubrics",
    "stimulus": "stimuli",
    "group": "question_groups",
    "question": "questions",
}


@dataclass(frozen=True)
class Issue:
    code: str
    path: str
    message: str
    severity: str = "ERROR"
    category: str = "INTEGRITY"


def load_json(path: Path) -> Any:
    """Reject duplicate JSON keys and non-JSON numbers instead of silently replacing them."""

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for name, value in items:
            if name in result:
                raise ValueError(f"Duplicate JSON key: {name}")
            result[name] = value
        return result

    def constant(value: str) -> Any:
        raise ValueError(f"Non-JSON number: {value}")

    return json.loads(
        path.read_text(encoding="utf-8"), object_pairs_hook=pairs, parse_constant=constant
    )


def key(value: dict[str, Any]) -> tuple[str, int]:
    return value["id"], value["revision"]


def walk(value: Any, path: str = ""):
    yield path, value
    if isinstance(value, dict):
        for name, child in value.items():
            escaped = name.replace("~", "~0").replace("/", "~1")
            yield from walk(child, f"{path}/{escaped}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, f"{path}/{index}")


def block_text(block: dict[str, Any]) -> str:
    if "runs" in block:
        return "".join(run.get("text", "") for run in block["runs"])
    if "text" in block:
        return block["text"]
    return "\n".join(
        value
        for path, value in walk(block)
        if isinstance(value, str)
        and path.rsplit("/", 1)[-1] in {"text", "label", "value", "caption"}
    )


def normalize_answer(text: str, rules: dict[str, Any]) -> str:
    """Reference normalization for finite-key practice answers; never rewrite source text."""
    text = unicodedata.normalize("NFC", text)
    if not rules["case_sensitive"]:
        text = text.casefold()
    if not rules["accent_sensitive"]:
        text = "".join(
            c
            for c in unicodedata.normalize("NFD", text)
            if not unicodedata.category(c).startswith("M")
        )
    if not rules["punctuation_sensitive"]:
        text = "".join(c for c in text if not unicodedata.category(c).startswith("P"))
    if rules["collapse_whitespace"]:
        text = re.sub(r"\s+", " ", text)
    if rules["trim_whitespace"]:
        text = text.strip()
    return unicodedata.normalize("NFC", text)


def question_selectors(question: dict[str, Any]):
    """Inspect only contract fields; arbitrary preserved source metadata is not a selector."""
    for i, target in enumerate(question["targets"]):
        yield f"/targets/{i}", target
    for i, option in enumerate(question["options"]):
        if option["stimulus_target"] is not None:
            yield f"/options/{i}/stimulus_target", option["stimulus_target"]
    for i, gap in enumerate(question["response_config"].get("gaps", [])):
        for j, option in enumerate(gap.get("options", [])):
            if option["stimulus_target"] is not None:
                yield (
                    f"/response_config/gaps/{i}/options/{j}/stimulus_target",
                    option["stimulus_target"],
                )
    feedbacks = [("/feedback", question["feedback"])]
    feedbacks += [
        (f"/feedback/option_feedback/{i}", f)
        for i, f in enumerate(question["feedback"]["option_feedback"])
    ]
    for path, feedback in feedbacks:
        for i, evidence in enumerate(feedback["evidence"]):
            yield f"{path}/evidence/{i}/target", evidence["target"]


class BankValidator:
    def __init__(
        self,
        bank: dict[str, Any],
        ready: bool = False,
        package_root: Path | None = None,
        catalog: dict[str, Any] | None = None,
        asset_contents: dict[tuple[str, int], bytes] | None = None,
    ):
        self.bank = bank
        self.ready = ready
        self.package_root = package_root
        self.asset_contents = asset_contents
        self.catalog = catalog or load_json(ROOT / "catalog.json")
        self.issues: list[Issue] = []
        self.index: dict[str, dict[tuple[str, int], dict[str, Any]]] = {}

    def error(self, code: str, path: str, message: str):
        self.issues.append(Issue(code, path, message))

    def pending(self, code: str, path: str, message: str):
        self.issues.append(
            Issue(code, path, message, "ERROR" if self.ready else "WARNING", "READINESS")
        )

    def resolve(self, collection: str, reference: dict[str, Any], path: str):
        found = self.index[collection].get(key(reference))
        if found is None:
            self.error("BROKEN_REFERENCE", path, f"Missing {collection} revision {key(reference)}")
        return found

    def unique(self, values: list[Any], path: str, label: str):
        duplicates = [str(v) for v, count in Counter(values).items() if count > 1]
        if duplicates:
            self.error("DUPLICATE_ID", path, f"Duplicate {label}: {', '.join(duplicates)}")

    def check_review(self, review: dict[str, Any], path: str):
        if review["status"] == "REVIEWED":
            if not review["reviewer_ref"] or not review["reviewed_at"]:
                self.error(
                    "REVIEW_ATTRIBUTION", path, "Reviewed content needs reviewer and timestamp"
                )
        else:
            self.pending("REVIEW_PENDING", path, "Review is pending or rejected")

    def check_text_key(self, answer: dict[str, Any], path: str):
        values = [
            normalize_answer(text, answer["normalization"]) for text in answer["accepted_answers"]
        ]
        if any(not value.strip() for value in values):
            self.error(
                "ANSWER_TEXT_EMPTY", path, "Accepted answer becomes empty under normalization"
            )
        if len(values) != len(set(values)):
            self.issues.append(
                Issue(
                    "DUPLICATE_NORMALIZED_ANSWER",
                    path,
                    "Accepted answers collapse to the same normalized string",
                    "WARNING",
                    "EDITORIAL",
                )
            )

    def check_provenance(self, entity: dict[str, Any], path: str):
        provenance = entity["provenance"]
        origin = provenance["origin"]
        if origin == "UNKNOWN":
            self.pending("ORIGIN_UNKNOWN", path, "Determine origin before delivery")
        if origin == "HUMAN_AUTHORED" and not provenance["creator_ref"]:
            self.pending(
                "CREATOR_UNKNOWN", path, "Attribute newly human-authored content before delivery"
            )
        if origin == "SOURCE_AUTHORED" and not provenance["source_refs"]:
            self.pending("SOURCE_MISSING", path, "Source-authored content needs a source locator")
        if origin == "ADAPTED" and not (provenance["source_refs"] or provenance["derived_from"]):
            self.pending(
                "DERIVATION_MISSING", path, "Adapted content needs its source or parent revision"
            )
        generator = provenance["generator"]
        ai_changes = any(c["method"] == "AI" for c in provenance["changes"])
        if (origin == "AI_AUTHORED" or ai_changes) and (
            not generator
            or not generator["provider"]
            or not generator["model"]
            or not generator["prompt_version"]
        ):
            self.pending(
                "GENERATOR_INCOMPLETE",
                path,
                "AI provenance requires provider, model and prompt version",
            )
        for i, locator in enumerate(provenance["source_refs"]):
            source = self.resolve(
                "sources", locator["source"], f"{path}/provenance/source_refs/{i}"
            )
            if source and source["usage"] != "PERMITTED":
                self.pending(
                    "SOURCE_USAGE_UNRESOLVED", path, "Resolve source usage before delivery"
                )
        for i, parent in enumerate(provenance["derived_from"]):
            self.resolve(
                ENTITY_COLLECTION[parent["entity_type"]],
                parent["ref"],
                f"{path}/provenance/derived_from/{i}",
            )
            if key(parent["ref"]) == key(entity) and parent["entity_type"] == path.split("/")[
                1
            ].removesuffix("s"):
                self.error("SELF_DERIVATION", path, "An entity cannot derive from itself")
        for i, change in enumerate(provenance["changes"]):
            self.check_review(change["review"], f"{path}/provenance/changes/{i}/review")
        self.check_review(entity["review"], f"{path}/review")

    def check_blocks(self, blocks: list[dict[str, Any]], path: str):
        self.unique([b["block_id"] for b in blocks], path, "block IDs")
        gaps: list[str] = []
        for i, block in enumerate(blocks):
            bp = f"{path}/{i}"
            for _, value in walk(block):
                if isinstance(value, dict) and value.get("type") == "gap":
                    gaps.append(value["gap_id"])
            typ = block["type"]
            if typ == "field_group":
                self.unique([f["field_id"] for f in block["fields"]], bp, "field IDs")
            if typ == "list":
                self.unique([f["item_id"] for f in block["items"]], bp, "list item IDs")
            if typ == "dialogue":
                self.unique([t["turn_id"] for t in block["turns"]], bp, "dialogue turn IDs")
                asset = None
                if block["audio_asset"]:
                    asset = self.resolve("assets", block["audio_asset"], bp)
                    if asset and asset["kind"] != "AUDIO":
                        self.error("ASSET_KIND", bp, "Dialogue timestamps require an audio asset")
                for turn in block["turns"]:
                    start, end = turn["start_ms"], turn["end_ms"]
                    if (start is None) != (end is None) or (start is not None and end <= start):
                        self.error(
                            "TIME_INTERVAL",
                            bp,
                            "Dialogue intervals need paired increasing timestamps",
                        )
                    if (
                        end is not None
                        and asset
                        and asset["duration_ms"]
                        and end > asset["duration_ms"]
                    ):
                        self.error("TIME_INTERVAL", bp, "Dialogue interval exceeds audio duration")
            if typ == "table":
                columns = [c["column_id"] for c in block["columns"]]
                self.unique(columns, bp, "column IDs")
                self.unique([r["row_id"] for r in block["rows"]], bp, "row IDs")
                for row in block["rows"]:
                    cell_columns = [c["column_id"] for c in row["cells"]]
                    if len(cell_columns) != len(set(cell_columns)) or set(cell_columns) != set(
                        columns
                    ):
                        self.error(
                            "TABLE_SHAPE",
                            bp,
                            "Each row must supply exactly one cell for every column",
                        )
            if typ in {"audio", "image"}:
                asset = self.resolve("assets", block["asset"], f"{bp}/asset")
                expected = "AUDIO" if typ == "audio" else "IMAGE"
                if asset and asset["kind"] != expected:
                    self.error("ASSET_KIND", bp, f"Block requires {expected} asset")
                if typ == "audio" and block["segment"]:
                    segment = block["segment"]
                    if segment["end_ms"] <= segment["start_ms"] or (
                        asset
                        and asset["duration_ms"] is not None
                        and segment["end_ms"] > asset["duration_ms"]
                    ):
                        self.error("TIME_INTERVAL", bp, "Invalid audio segment")
        self.unique(gaps, path, "gap IDs")

    def selector(
        self, target: dict[str, Any], path: str, allowed: set[tuple[str, int]] | None = None
    ):
        stimulus = self.resolve("stimuli", target["stimulus"], path)
        if allowed is not None and key(target["stimulus"]) not in allowed:
            self.error("CONTEXT_MISMATCH", path, "Target is outside the group's stimulus revisions")
        if not stimulus:
            return None, None
        block = next((b for b in stimulus["blocks"] if b["block_id"] == target["block_id"]), None)
        if not block:
            self.error("TARGET_MISSING", path, "Block does not exist")
            return None, None
        kind = target["kind"]
        text: str | None = block_text(block)
        valid = True
        if kind == "FIELD":
            field = next(
                (f for f in block.get("fields", []) if f["field_id"] == target["field_id"]), None
            )
            valid = block["type"] == "field_group" and field is not None
            text = field["value"] if field else ""
        elif kind == "GAP":
            valid = any(
                isinstance(v, dict) and v.get("type") == "gap" and v["gap_id"] == target["gap_id"]
                for _, v in walk(block)
            )
        elif kind == "TABLE_CELL":
            row = next((r for r in block.get("rows", []) if r["row_id"] == target["row_id"]), None)
            cell = (
                next((c for c in row["cells"] if c["column_id"] == target["column_id"]), None)
                if row
                else None
            )
            valid = block["type"] == "table" and cell is not None
            text = block_text(cell) if cell else ""
        elif kind == "AUDIO_INTERVAL":
            valid = block["type"] == "audio" and target["end_ms"] > target["start_ms"]
            if valid:
                asset = self.index["assets"].get(key(block["asset"]))
                segment = block["segment"]
                lower = segment["start_ms"] if segment else 0
                upper = segment["end_ms"] if segment else (asset or {}).get("duration_ms")
                valid = target["start_ms"] >= lower and (upper is None or target["end_ms"] <= upper)
            text = None
        elif kind == "IMAGE_REGION":
            valid = (
                block["type"] == "image"
                and target["x"] + target["width"] <= 1
                and target["y"] + target["height"] <= 1
            )
            text = None
        if not valid:
            self.error("TARGET_INVALID", path, "Selector does not match the referenced content")
        return block, text

    def check_asset(self, asset: dict[str, Any], path: str):
        if not asset["media_type"].startswith("audio/" if asset["kind"] == "AUDIO" else "image/"):
            self.error("ASSET_MIME", path, "Media type contradicts asset kind")
        if asset["kind"] == "AUDIO" and asset["duration_ms"] is None:
            self.pending("AUDIO_DURATION_MISSING", path, "Audio duration is unknown")
        if asset["kind"] == "IMAGE" and (asset["width_px"] is None or asset["height_px"] is None):
            self.pending("IMAGE_DIMENSIONS_MISSING", path, "Image dimensions are unknown")
        locator = asset["locator"]
        if not locator or not asset["sha256"] or not asset["byte_size"]:
            self.pending(
                "ASSET_INCOMPLETE", path, "Resolve asset, checksum and byte size before delivery"
            )
        if not locator:
            return
        if locator["kind"] == "EXTERNAL_REFERENCE":
            url = urlsplit(locator["uri"])
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username
                or url.password
                or url.query
                or url.fragment
            ):
                self.error(
                    "ASSET_URI",
                    path,
                    "Use a stable HTTPS reference without credentials, query or fragment",
                )
            self.pending(
                "ASSET_NOT_LOCAL", path, "Materialize and verify external media before delivery"
            )
            return
        relative = locator["path"]
        parts = PurePosixPath(relative).parts
        if (
            not parts
            or PurePosixPath(relative).is_absolute()
            or ".." in parts
            or "\\" in relative
            or ":" in relative
        ):
            self.error("ASSET_PATH", path, "Asset path must be a safe relative POSIX path")
            return
        if self.package_root is None:
            self.pending("ASSET_NOT_CHECKED", path, "Supply the package root to verify local media")
            return
        root = self.package_root.resolve()
        location = (root / relative).resolve()
        if not location.is_relative_to(root):
            self.error("ASSET_PATH", path, "Asset resolves outside package root")
            return
        if self.asset_contents is not None:
            content = self.asset_contents.get(key(asset))
            if content is None:
                self.error("ASSET_MISSING", path, "Missing validated asset bytes")
                return
        elif not location.is_file():
            self.pending("ASSET_MISSING", path, f"Missing asset {relative}")
            return
        else:
            content = location.read_bytes()
        if asset["sha256"] != hashlib.sha256(content).hexdigest() or asset["byte_size"] != len(
            content
        ):
            self.error(
                "ASSET_CHECKSUM", path, "Asset checksum or byte size differs from declaration"
            )
        if asset["media_type"] == "image/svg+xml":
            try:
                text = content.decode("utf-8")
                if re.search(r"<!DOCTYPE|<!ENTITY", text, re.IGNORECASE):
                    raise ValueError("DTD/entity declarations are forbidden")
                svg = ElementTree.fromstring(text)
                if svg.tag != "{http://www.w3.org/2000/svg}svg":
                    raise ValueError("Expected a namespaced SVG root element")
                for field, attribute in (("width_px", "width"), ("height_px", "height")):
                    fixed = re.fullmatch(r"(\d+(?:\.\d+)?)(?:px)?", svg.get(attribute, ""))
                    if fixed and asset[field] is not None and float(fixed[1]) != asset[field]:
                        self.error(
                            "IMAGE_DIMENSIONS", path, "SVG pixel dimensions differ from declaration"
                        )
                for node in svg.iter():
                    if node.tag.rsplit("}", 1)[-1] in {"script", "foreignObject", "style"}:
                        raise ValueError("Active SVG content is forbidden")
                    for name, value in node.attrib.items():
                        local = name.rsplit("}", 1)[-1].lower()
                        if (
                            local.startswith("on")
                            or local == "style"
                            or (local == "href" and not value.startswith("#"))
                            or "url(" in value.lower()
                        ):
                            raise ValueError("Active or external SVG attributes are forbidden")
            except (ValueError, UnicodeError, SyntaxError, DefusedXmlException) as exc:
                self.error("SVG_UNSAFE", path, str(exc))
        if asset["media_type"] == "audio/wav":
            try:
                with wave.open(io.BytesIO(content), "rb") as audio:
                    actual = audio.getnframes() * 1000 / audio.getframerate()
                if asset["duration_ms"] is not None and abs(actual - asset["duration_ms"]) > 2:
                    self.error("AUDIO_DURATION", path, "WAV duration differs from declaration")
            except wave.Error, EOFError:
                self.error("AUDIO_INVALID", path, "Invalid WAV file")

    def check_question(self, q: dict[str, Any], path: str):
        typ, config, answer = q["response_type"], q["response_config"], q["answer_key"]
        for target_path, target in question_selectors(q):
            self.selector(target, f"{path}{target_path}")
        for feedback in [q["feedback"], *q["feedback"]["option_feedback"]]:
            for evidence in feedback["evidence"]:
                _, text = self.selector(evidence["target"], path)
                if evidence["quote"] is not None and (
                    text is None or evidence["quote"] not in text
                ):
                    self.error(
                        "EVIDENCE_QUOTE", path, "Quote is not literal text at the evidence target"
                    )
        formats = {f["code"]: f for f in self.catalog["formats"]}
        if q["format_code"] is None:
            self.pending("FORMAT_MISSING", path, "Select a format before delivery")
        elif q["format_code"] not in formats:
            self.error("FORMAT_UNKNOWN", path, "Unknown format code")
        elif formats[q["format_code"]]["response_type"] != typ:
            self.error("FORMAT_RESPONSE", path, "Format and response type disagree")
        self.check_blocks(q["prompt"], f"{path}/prompt")
        for i, option in enumerate(q["options"]):
            self.check_blocks(option["blocks"], f"{path}/options/{i}/blocks")
            if (
                not any(b["audience"] == "CANDIDATE" for b in option["blocks"])
                and not option["stimulus_target"]
            ):
                self.pending(
                    "OPTION_NOT_VISIBLE",
                    f"{path}/options/{i}",
                    "Option has no candidate-visible content or document target",
                )
        for field in ("left_items", "right_items", "items"):
            for i, item in enumerate(config.get(field, [])):
                self.check_blocks(item["blocks"], f"{path}/response_config/{field}/{i}/blocks")
        for i, gap in enumerate(config.get("gaps", [])):
            self.unique(
                [o["option_id"] for o in gap.get("options", [])],
                f"{path}/response_config/gaps/{i}",
                "gap option IDs",
            )
            for j, option in enumerate(gap.get("options", [])):
                self.check_blocks(
                    option["blocks"], f"{path}/response_config/gaps/{i}/options/{j}/blocks"
                )
        ids = [o["option_id"] for o in q["options"]]
        self.unique(ids, path, "option IDs")
        if typ in {"SINGLE_CHOICE", "MULTIPLE_CHOICE"}:
            if len(ids) < 2:
                self.pending(
                    "OPTIONS_INCOMPLETE", path, "Choice response needs at least two options"
                )
            if answer:
                correct = answer["correct_option_ids"]
                if not set(correct) <= set(ids):
                    self.error("ANSWER_OPTION", path, "Answer key contains missing option IDs")
                if typ == "SINGLE_CHOICE" and len(correct) != 1:
                    self.error("SINGLE_CHOICE_KEY", path, "Exactly one correct option is required")
            if typ == "MULTIPLE_CHOICE" and not (
                config["min_selections"] <= config["max_selections"] <= len(ids)
            ):
                self.error("SELECTION_LIMITS", path, "Invalid selection bounds")
            if (
                typ == "MULTIPLE_CHOICE"
                and answer
                and not (
                    config["min_selections"]
                    <= len(answer["correct_option_ids"])
                    <= config["max_selections"]
                )
            ):
                self.error(
                    "UNANSWERABLE_CONFIG", path, "Correct selection violates response bounds"
                )
        elif typ == "MATCHING":
            left = [x["item_id"] for x in config["left_items"]]
            right = [x["item_id"] for x in config["right_items"]]
            self.unique(left, path, "left item IDs")
            self.unique(right, path, "right item IDs")
            if answer:
                pairs = answer["pairs"]
                if Counter(p["left_id"] for p in pairs) != Counter(left) or any(
                    p["right_id"] not in right for p in pairs
                ):
                    self.error(
                        "MATCHING_KEY", path, "Every left item needs exactly one valid target"
                    )
                if not config["allow_target_reuse"] and len({p["right_id"] for p in pairs}) != len(
                    pairs
                ):
                    self.error("MATCHING_REUSE", path, "Key reuses a target when reuse is disabled")
        elif typ == "ORDERING":
            items = [x["item_id"] for x in config["items"]]
            self.unique(items, path, "ordering item IDs")
            if answer and any(
                Counter(sequence) != Counter(items) for sequence in answer["accepted_sequences"]
            ):
                self.error(
                    "ORDERING_KEY", path, "Each sequence must contain all items exactly once"
                )
        elif typ == "GAP_FILL":
            gaps = {g["gap_id"]: g for g in config["gaps"]}
            self.unique([g["gap_id"] for g in config["gaps"]], path, "gap IDs")
            target_ids = [t["gap_id"] for t in q["targets"] if t["kind"] == "GAP"]
            if Counter(target_ids) != Counter(gaps.keys()):
                self.error(
                    "GAP_TARGETS", path, "Each configured gap needs exactly one explicit target"
                )
            if answer:
                self.unique([g["gap_id"] for g in answer["gaps"]], path, "gap answer IDs")
                if {g["gap_id"] for g in answer["gaps"]} != set(gaps):
                    self.error("GAP_KEY", path, "Gap definitions and answer IDs must match")
                for solution in answer["gaps"]:
                    gap = gaps.get(solution["gap_id"])
                    if gap and gap["input_type"] == "CHOICE":
                        options = [o["option_id"] for o in gap["options"]]
                        self.unique(options, path, "gap option IDs")
                        if (
                            "correct_option_ids" not in solution
                            or len(solution["correct_option_ids"]) != 1
                            or not set(solution["correct_option_ids"]) <= set(options)
                        ):
                            self.error("GAP_CHOICE_KEY", path, "Choice gap needs one valid option")
                    elif gap and "accepted_answers" not in solution:
                        self.error(
                            "GAP_TEXT_KEY",
                            path,
                            "Text gap needs accepted strings and normalization",
                        )
                    elif gap:
                        self.check_text_key(solution, path)
        elif typ == "SHORT_TEXT" and answer:
            self.check_text_key(answer, path)
        elif typ == "LONG_TEXT":
            if (
                config["min_words"]
                and config["max_words"]
                and config["max_words"] < config["min_words"]
            ):
                self.error("WORD_LIMITS", path, "Maximum words is below minimum")
        elif typ == "SPOKEN_RESPONSE":
            if (
                config["min_recording_seconds"] is not None
                and config["max_recording_seconds"] is not None
                and config["min_recording_seconds"] > config["max_recording_seconds"]
            ):
                self.error("RECORDING_LIMITS", path, "Maximum recording time is below minimum")
        production = typ in {"LONG_TEXT", "SPOKEN_RESPONSE", "INTERACTION"}
        if production:
            if not q["evaluation"]:
                self.pending(
                    "EVALUATION_MISSING", path, "Production task needs evaluation criteria"
                )
            else:
                self.resolve("rubrics", q["evaluation"]["rubric"], f"{path}/evaluation/rubric")
                expected = "WHOLE_INTERACTION" if typ == "INTERACTION" else "WHOLE_TASK"
                if q["evaluation"]["assessment_unit"] != expected:
                    self.error(
                        "ASSESSMENT_UNIT", path, "Evaluation unit does not match response type"
                    )
        elif answer is None:
            self.pending("ANSWER_MISSING", path, "Objective response needs an answer key")
        self.check_review(q["answer_review"], f"{path}/answer_review")
        if not production and not q["feedback"]["explanation"]:
            self.pending(
                "EXPLANATION_MISSING", path, "Objective question needs a reviewed explanation"
            )
        if not q["prompt"] and not q["instruction"] and not q["targets"]:
            self.pending(
                "PROMPT_MISSING", path, "Question has no prompt, instruction or explicit target"
            )
        for feedback in q["feedback"]["option_feedback"]:
            if feedback["option_id"] not in ids:
                self.error("FEEDBACK_OPTION", path, "Feedback references a missing option")
        self.unique(
            [f["option_id"] for f in q["feedback"]["option_feedback"]], path, "option feedback IDs"
        )
        tags = q["metadata"]["skill_tags"]
        known = {s["code"] for s in self.catalog["skills"]}
        self.unique([t["code"] for t in tags], path, "skill tags")
        if any(t["code"] not in known for t in tags):
            self.error("SKILL_UNKNOWN", path, "Unknown educational skill code")
        if sum(t["role"] == "PRIMARY" for t in tags) != 1:
            self.pending("PRIMARY_SKILL", path, "Assign exactly one primary educational skill")
        level = q["metadata"]["level"]
        if level["normalized_value"] and (
            level["basis"] == "UNKNOWN" or level["status"] != "REVIEWED"
        ):
            self.pending("LEVEL_UNREVIEWED", path, "Review the basis of an assigned level")
        if level["basis"] == "SOURCE" and level["source_value"] is None:
            self.pending(
                "LEVEL_SOURCE_MISSING", path, "Source-assigned level needs the original label"
            )
        if (
            q["metadata"]["difficulty"] is not None
            and q["metadata"]["difficulty_basis"] == "UNKNOWN"
        ):
            self.pending("DIFFICULTY_BASIS", path, "Assigned difficulty needs a stated basis")

    def check_group(self, group: dict[str, Any], path: str, usages: dict):
        classification = group["classification"]
        tasks = {t["code"]: t for t in self.catalog["tasks"]}
        profiles = self.catalog["profiles"]
        formats = {f["code"]: f for f in self.catalog["formats"]}
        task = tasks.get(classification["task_code"])
        if classification["task_code"] is not None and task is None:
            self.error("TASK_UNKNOWN", path, "Unknown task code")
        if task and (
            task["module"] != classification["module_code"]
            or task["section"] != classification["section_code"]
        ):
            self.error("TASK_MODULE", path, "Task, module and section disagree")
        mode = group["mode"]
        exam = mode == "TEF_CANADA_FORMAT"
        profile = profiles.get(group["profile_code"])
        if group["profile_code"] is not None and profile is None:
            self.error("PROFILE_UNKNOWN", path, "Unknown delivery profile")
        if exam:
            if (
                classification["exam_variant_code"] != "TEF_CANADA"
                or classification["mapping_status"] != "REVIEWED"
                or not task
                or not profile
            ):
                self.pending(
                    "EXAM_MAPPING_PENDING",
                    path,
                    "Exam compatibility needs variant, task, profile and reviewed mapping",
                )
            if profile and (
                profile["module"] != classification["module_code"]
                or profile["section"] != classification["section_code"]
            ):
                self.error("PROFILE_MODULE", path, "Profile contradicts module or section")
        elif group["profile_code"] is not None:
            self.error("PRACTICE_PROFILE", path, "Practice extensions cannot claim an exam profile")
        if group["assembly_policy"] == "UNKNOWN":
            self.pending("ASSEMBLY_UNKNOWN", path, "Decide whether this group may be split")
        stimulus_keys = [key(entry["stimulus"]) for entry in group["stimuli"]]
        self.unique(stimulus_keys, path, "group stimulus revisions")
        for i, entry in enumerate(group["stimuli"]):
            stimulus = self.resolve("stimuli", entry["stimulus"], f"{path}/stimuli/{i}")
            if (
                exam
                and classification["module_code"] == "CO"
                and stimulus
                and any(
                    b["type"] == "dialogue" and b["audience"] == "CANDIDATE"
                    for b in stimulus["blocks"]
                )
            ):
                self.error(
                    "TRANSCRIPT_EXPOSED",
                    path,
                    "Listening dialogue transcript must not be candidate-visible",
                )
        question_keys = {key(r) for r in group["questions"]}
        for i, reference in enumerate(group["questions"]):
            qp = f"{path}/questions/{i}"
            q = self.resolve("questions", reference, qp)
            if q is None:
                continue
            usages.setdefault(key(q), set()).add(
                (
                    classification["module_code"],
                    classification["task_code"],
                    group["profile_code"],
                    mode,
                )
            )
            fmt = formats.get(q["format_code"])
            if fmt and (
                fmt["mode"] != mode or (exam and task and task["code"] not in fmt["task_codes"])
            ):
                self.error("FORMAT_CONTEXT", qp, "Format is incompatible with group task or mode")
            if exam and profile and q["response_type"] != profile["response_type"]:
                self.error("EXAM_RESPONSE", qp, "Response type does not match TEF Canada profile")
            if exam and classification["module_code"] in {"CE", "CO"} and len(q["options"]) != 4:
                self.pending(
                    "EXAM_FOUR_OPTIONS", qp, "CE/CO examination item requires exactly four options"
                )
            if exam and not q["targets"]:
                self.pending(
                    "TARGET_MISSING", qp, "Exam-compatible item needs explicit material targets"
                )
            if exam and task and task["code"] in {"CE_CLOZE_SENTENCE", "CE_CLOZE_TEXT"}:
                gaps = [t for t in q["targets"] if t["kind"] == "GAP"]
                if len(gaps) != 1:
                    self.error(
                        "EXAM_GAP_TARGET",
                        qp,
                        "Each cloze exam question must target exactly one gap",
                    )
            if (
                exam
                and classification["module_code"] in {"EE", "EO"}
                and len(group["questions"]) != 1
            ):
                self.error(
                    "PRODUCTION_GROUP_UNIT",
                    path,
                    "One production group represents one whole section task",
                )
            if (
                exam
                and profile
                and classification["module_code"] == "EE"
                and q["response_type"] == "LONG_TEXT"
            ):
                config = q["response_config"]
                if (
                    config["min_words"] != profile["min_words"]
                    or config["genre"] != profile["genre"]
                    or config["max_words"] is not None
                ):
                    self.error(
                        "WRITING_REQUIREMENTS",
                        qp,
                        "Writing minimum/genre must match profile; no invented official maximum",
                    )
                if (
                    profile.get("minimum_arguments")
                    and config["minimum_arguments"] != profile["minimum_arguments"]
                ):
                    self.error(
                        "WRITING_ARGUMENTS", qp, "Section B requires at least three arguments"
                    )
                if not config["audience"] or not config["purpose"] or not config["requirements"]:
                    self.pending(
                        "WRITING_CONTEXT",
                        qp,
                        "Writing task needs audience, purpose and requirements",
                    )
            if (
                exam
                and classification["module_code"] == "EO"
                and q["response_type"] == "INTERACTION"
            ):
                if not all(
                    q["response_config"][f]
                    for f in ("learner_role", "interlocutor_role", "objective", "requirements")
                ):
                    self.pending(
                        "ROLEPLAY_CONTEXT",
                        qp,
                        "Role-play needs both roles, objective and requirements",
                    )
                if profile and q["response_config"]["objective"] != profile["objective"]:
                    self.error(
                        "ROLEPLAY_OBJECTIVE", qp, "Role-play objective contradicts section profile"
                    )
            for target_path, value in question_selectors(q):
                if key(value["stimulus"]) not in set(stimulus_keys):
                    self.error(
                        "CONTEXT_MISMATCH",
                        f"{qp}{target_path}",
                        "Target is outside the group's stimulus revisions",
                    )
            if (
                exam
                and classification["module_code"] in {"CE", "CO"}
                and not q["feedback"]["evidence"]
            ):
                self.pending(
                    "EVIDENCE_MISSING", qp, "Objective exam practice needs supporting evidence"
                )
        events = group["presentation"]["playback_events"]
        self.unique([e["event_id"] for e in events], path, "playback event IDs")
        covered = set()
        scheduled_ms = 0
        audio_uses: list[tuple[tuple[str, int], float, float | None]] = []
        for i, event in enumerate(events):
            ep = f"{path}/presentation/playback_events/{i}"
            block, _ = self.selector(event["audio_target"], ep, set(stimulus_keys))
            if event["audio_target"]["kind"] != "BLOCK" or (block and block["type"] != "audio"):
                self.error("PLAYBACK_TARGET", ep, "Playback event must target a whole audio block")
            refs = {key(r) for r in event["question_refs"]}
            if not refs <= question_keys:
                self.error("PLAYBACK_QUESTION", ep, "Playback references questions outside group")
            covered |= refs
            if block and block["type"] == "audio":
                segment = block["segment"]
                asset = self.index["assets"].get(key(block["asset"]))
                lower = segment["start_ms"] if segment else 0
                upper = segment["end_ms"] if segment else (asset or {}).get("duration_ms")
                current = (key(block["asset"]), lower, upper)
                if exam and any(
                    previous[0] == current[0]
                    and (previous[2] is None or current[1] < previous[2])
                    and (current[2] is None or previous[1] < current[2])
                    for previous in audio_uses
                ):
                    self.error(
                        "AUDIO_REPLAY",
                        path,
                        "Exam profile cannot repeat overlapping audio intervals",
                    )
                audio_uses.append(current)
                if exam and upper is not None:
                    terms = (
                        lower,
                        upper,
                        event["preview_ms"],
                        event["response_ms"],
                        event.get("transition_gap_ms", 0),
                    )
                    if all(v is not None for v in terms):
                        if any(type(v) is not int for v in terms):
                            self.error("CO_SCHEDULE_INVALID", ep, "Use integer milliseconds")
                        scheduled_ms += upper - lower + terms[2] + terms[3] + terms[4]
                        if scheduled_ms > 2_400_000:
                            self.error(
                                "CO_SCHEDULE_INVALID", ep, "Listening schedule exceeds 2400000 ms"
                            )
            if (
                event["preview_ms"] is None
                or event["response_ms"] is None
                or event["timing_basis"] == "UNKNOWN"
            ):
                self.pending("AUDIO_TIMING_UNKNOWN", ep, "Resolve activity timing before delivery")
            if exam and event["timing_basis"] != "SOURCE":
                self.pending(
                    "AUDIO_TIMING_UNVERIFIED", ep, "Exam format requires source-supported timing"
                )
            if event["timing_basis"] == "SOURCE" and not event["timing_source_refs"]:
                self.error("AUDIO_TIMING_SOURCE", ep, "Source timing needs a locator")
            for locator in event["timing_source_refs"]:
                self.resolve("sources", locator["source"], ep)
            for reference in event["question_refs"]:
                q = self.index["questions"].get(key(reference))
                if q and not any(
                    key(t["stimulus"]) == key(event["audio_target"]["stimulus"])
                    and t["block_id"] == event["audio_target"]["block_id"]
                    for t in q["targets"]
                ):
                    self.error(
                        "AUDIO_QUESTION_TARGET",
                        ep,
                        "Question must explicitly target its audio block",
                    )
        if exam and classification["module_code"] == "CO":
            if covered != question_keys:
                self.pending(
                    "AUDIO_COVERAGE", path, "Every listening question needs a playback event"
                )
        elif exam and events:
            self.error("UNEXPECTED_PLAYBACK", path, "Only CO exam groups use playback events")

    def validate(self) -> list[Issue]:
        schema = load_json(ROOT / "bank.schema.json")
        Draft202012Validator.check_schema(schema)
        errors = sorted(
            Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(self.bank),
            key=lambda e: str(list(e.absolute_path)),
        )
        if errors:
            return [
                Issue(
                    "SCHEMA",
                    "/" + "/".join(map(str, e.absolute_path)),
                    e.message,
                    category="STRUCTURE",
                )
                for e in errors
            ]
        if self.catalog["catalog_version"] != self.bank["catalog_version"]:
            return [Issue("CATALOG_VERSION", "/catalog_version", "Catalog version mismatch")]
        for collection in COLLECTIONS:
            values = self.bank[collection]
            self.unique([key(v) for v in values], f"/{collection}", "entity revisions")
            self.index[collection] = {key(v): v for v in values}
        for path, value in walk(self.bank):
            if isinstance(value, str) and value != unicodedata.normalize("NFC", value):
                self.error("UNICODE_NFC", path, "Text must be NFC; normalize and record the change")
        if self.ready and self.bank["export_purpose"] == "EXAMPLE":
            self.pending(
                "EXAMPLE_NOT_DELIVERABLE",
                "/export_purpose",
                "Examples are not reviewed production content",
            )
        for i, source in enumerate(self.bank["sources"]):
            if source["usage"] != "PERMITTED":
                self.pending(
                    "SOURCE_USAGE_UNRESOLVED",
                    f"/sources/{i}",
                    "Resolve source usage before delivery",
                )
        for collection in COLLECTIONS[1:]:
            for i, entity in enumerate(self.bank[collection]):
                self.check_provenance(entity, f"/{collection}/{i}")
        for i, asset in enumerate(self.bank["assets"]):
            self.check_asset(asset, f"/assets/{i}")
        subtypes = set(self.catalog["content_subtypes"])
        for i, stimulus in enumerate(self.bank["stimuli"]):
            if (
                stimulus["content_subtype"] is not None
                and stimulus["content_subtype"] not in subtypes
            ):
                self.error("CONTENT_SUBTYPE", f"/stimuli/{i}", "Unknown content subtype")
            self.check_blocks(stimulus["blocks"], f"/stimuli/{i}/blocks")
        for i, rubric in enumerate(self.bank["rubrics"]):
            path = f"/rubrics/{i}"
            self.unique(
                [c["criterion_id"] for c in rubric["criteria"]], path, "rubric criterion IDs"
            )
            for criterion in rubric["criteria"]:
                self.unique([b["band_id"] for b in criterion["bands"]], path, "rubric band IDs")
        for i, question in enumerate(self.bank["questions"]):
            self.check_question(question, f"/questions/{i}")
        usages: dict[tuple[str, int], set] = {}
        for i, group in enumerate(self.bank["question_groups"]):
            self.check_group(group, f"/question_groups/{i}", usages)
        for i, question in enumerate(self.bank["questions"]):
            contexts = usages.get(key(question), set())
            if not contexts:
                self.pending(
                    "QUESTION_UNGROUPED", f"/questions/{i}", "Question needs a delivery group"
                )
            elif len(contexts) > 1:
                self.error(
                    "QUESTION_CONTEXT_REUSE",
                    f"/questions/{i}",
                    "Reuse requires identical module/task/profile/mode; otherwise derive a new question",
                )
        # Detect circular derivations across entity types, not just immediate self-links.
        edges = {}
        for typ, collection in ENTITY_COLLECTION.items():
            for entity in self.bank[collection]:
                edges[(typ, *key(entity))] = [
                    (p["entity_type"], *key(p["ref"])) for p in entity["provenance"]["derived_from"]
                ]
        active, done = set(), set()

        def visit(node):
            if node in active:
                self.error("DERIVATION_CYCLE", "/", "Derivation graph contains a cycle")
                return
            if node in done:
                return
            active.add(node)
            for parent in edges.get(node, []):
                visit(parent)
            active.remove(node)
            done.add(node)

        for node in edges:
            visit(node)
        content_hashes = {}
        for i, asset in enumerate(self.bank["assets"]):
            checksum = asset["sha256"]
            if checksum is not None:
                if checksum in content_hashes:
                    self.issues.append(
                        Issue(
                            "DUPLICATE_ASSET_BYTES",
                            f"/assets/{i}",
                            "Identical bytes occur in multiple asset revisions; review reuse",
                            "WARNING",
                            "EDITORIAL",
                        )
                    )
                content_hashes[checksum] = key(asset)
        return list(dict.fromkeys(self.issues))


def validate_bank(
    bank: dict[str, Any],
    *,
    ready: bool = False,
    package_root: Path | None = None,
    asset_contents: dict[tuple[str, int], bytes] | None = None,
) -> list[Issue]:
    return BankValidator(
        bank, ready=ready, package_root=package_root, asset_contents=asset_contents
    ).validate()


def compare_revisions(bank: dict[str, Any], previous: dict[str, Any]) -> list[Issue]:
    issues = []
    for collection in COLLECTIONS:
        old = {key(e): e for e in previous[collection]}
        for entity in bank[collection]:
            if key(entity) in old and entity != old[key(entity)]:
                issues.append(
                    Issue(
                        "REVISION_REUSED",
                        f"/{collection}",
                        f"Changed entity {key(entity)} must have a new revision",
                    )
                )
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    parser.add_argument("--ready", action="store_true", help="Treat delivery blockers as errors")
    parser.add_argument("--package-root", type=Path, help="Defaults to the JSON file's directory")
    parser.add_argument(
        "--previous", type=Path, help="Check immutable revisions against an earlier valid export"
    )
    parser.add_argument("--json", action="store_true", help="Emit a machine-readable report")
    args = parser.parse_args()
    try:
        bank = load_json(args.bank)
        issues = validate_bank(
            bank, ready=args.ready, package_root=args.package_root or args.bank.parent
        )
        if args.previous:
            previous = load_json(args.previous)
            previous_issues = validate_bank(previous, package_root=args.previous.parent)
            if any(i.severity == "ERROR" for i in previous_issues):
                issues.append(
                    Issue("PREVIOUS_INVALID", "/", "Previous export must pass ingest validation")
                )
            elif not any(i.severity == "ERROR" for i in issues):
                issues += compare_revisions(bank, previous)
    except (OSError, ValueError) as exc:
        issues = [Issue("INPUT", "/", str(exc), category="STRUCTURE")]
    errors = sum(i.severity == "ERROR" for i in issues)
    warnings = sum(i.severity == "WARNING" for i in issues)
    report = {
        "valid": errors == 0,
        "mode": "ready" if args.ready else "ingest",
        "errors": errors,
        "warnings": warnings,
        "issues": [asdict(i) for i in issues],
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for issue in issues:
            print(f"{issue.severity} {issue.code} {issue.path}: {issue.message}")
        print(f"{'PASS' if errors == 0 else 'FAIL'}: {errors} errors, {warnings} warnings")
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
