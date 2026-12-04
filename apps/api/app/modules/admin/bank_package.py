"""Bounded, offline preparation of the explicitly supported portable bank contract."""

from __future__ import annotations

import hashlib
import io
import json
import uuid
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

import yaml
from pydantic import BaseModel, Field, ValidationError

from app.core.exceptions import AppException
from app.modules.admin.bank_contract.validator import Issue, key, validate_bank
from app.modules.admin.bank_identity import digest
from app.modules.assessments.bank_schemas import (
    GroupQuestionInput,
    GroupStimulusInput,
    QuestionBankFields,
    QuestionGroupWrite,
    StimulusBankFields,
)

MAX_BANK_BYTES = 32 * 1024 * 1024
MAX_ASSET_BYTES = 10 * 1024 * 1024
MAX_PACKAGE_BYTES = 256 * 1024 * 1024
MAX_ENTITIES = 10_000
MODULES = {"CE": "reading", "CO": "listening", "EE": "writing", "EO": "speaking"}
TASK_MAP = {
    "CE_DAILY_DOCUMENT": "daily_document",
    "CE_CLOZE_SENTENCE": "sentence_gap",
    "CE_CLOZE_TEXT": "text_gap",
    "CE_MULTI_DOCUMENT": "document_matching",
    "CE_GRAPH": "graph_matching",
    "CE_ADMIN_PRO": "professional_document",
    "CE_PRESS": "press_article",
    "CO_CONVERSATION_IMAGE": "conversation_extract",
    "CO_SHORT_MESSAGE": "short_announcement",
    "CO_RADIO_INTERVIEW": "radio_broadcast",
    "CO_EVERYDAY_AUDIO": "conversation_extract",
    "EE_A_CONTINUATION": "fait_divers",
    "EE_B_OPINION": "opinion_letter",
    "EO_A_INFORMATION": "information_gathering",
    "EO_B_PERSUASION": "persuasive_argumentation",
}
EXTENSIONS = {
    "image/svg+xml": "svg",
    "image/png": "png",
    "image/jpeg": "jpg",
    "audio/wav": "wav",
    "audio/mpeg": "mp3",
    "audio/mp4": "m4a",
    "audio/ogg": "ogg",
    "audio/webm": "webm",
}


class ImportIssue(BaseModel):
    code: str
    path: str
    message: str
    severity: str = "ERROR"
    category: str = "INTEGRITY"


class ImportReport(BaseModel):
    mode: str = "offline-dry-run"
    valid: bool = False
    committed: bool = False
    transaction_outcome: str = "not-started"
    database_checked: bool = False
    fingerprint: str | None = None
    counts: dict[str, int] = Field(default_factory=dict)
    actions: dict[str, dict[str, int]] = Field(default_factory=dict)
    errors: int = 0
    warnings: int = 0
    issue_counts: dict[str, int] = Field(default_factory=dict)
    issues: list[ImportIssue] = Field(default_factory=list)
    issues_truncated: bool = False
    cleanup_failed_keys: list[str] = Field(default_factory=list)

    def add(self, issue: Issue | ImportIssue) -> None:
        self.issue_counts[issue.code] = self.issue_counts.get(issue.code, 0) + 1
        if issue.severity == "ERROR":
            self.errors += 1
        else:
            self.warnings += 1
        if len(self.issues) < 500:
            self.issues.append(ImportIssue(**vars(issue)) if isinstance(issue, Issue) else issue)
        else:
            self.issues_truncated = True
            if issue.severity == "ERROR":
                replace = next(
                    (i for i, value in enumerate(self.issues) if value.severity != "ERROR"), None
                )
                if replace is not None:
                    self.issues[replace] = (
                        ImportIssue(**vars(issue)) if isinstance(issue, Issue) else issue
                    )
        self.valid = self.errors == 0


@dataclass
class PreparedBank:
    bank: dict[str, Any]
    report: ImportReport
    assets: dict[tuple[str, int], bytes] = field(default_factory=dict)
    pending_audio_assets: set[tuple[str, int]] = field(default_factory=set)
    pending_image_assets: set[tuple[str, int]] = field(default_factory=set)
    group_tasks: dict[tuple[str, int], str | None] = field(default_factory=dict)
    question_tasks: dict[tuple[str, int], str | None] = field(default_factory=dict)
    stimulus_modalities: dict[tuple[str, int], str] = field(default_factory=dict)

    @property
    def deferred_assets(self) -> set[tuple[str, int]]:
        return self.pending_audio_assets | self.pending_image_assets


def _asset_path(root: Path, relative: str) -> Path:
    parts = PurePosixPath(relative).parts
    if (
        not parts
        or PurePosixPath(relative).is_absolute()
        or ".." in parts
        or any(char in relative for char in ("\\", ":", "%", "\x00"))
    ):
        raise ValueError("Asset must use a safe relative package path")
    location = (root / relative).resolve()
    if not location.is_relative_to(root.resolve()):
        raise ValueError("Asset resolves outside the package")
    return location


def prepare_bank(
    path: Path,
    package_root: Path | None = None,
    task_map: dict[str, str] | None = None,
    *,
    allow_pending_audio: bool = False,
    allow_pending_images: bool = False,
) -> PreparedBank:
    """Read files only; never instantiate a database or storage client."""
    report = ImportReport()
    prepared = PreparedBank({}, report)
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_BANK_BYTES + 1)
        if len(raw) > MAX_BANK_BYTES:
            raise ValueError("Bank JSON exceeds 32 MiB")
        # The strict loader rejects duplicate keys and NaN/Infinity.
        bank = load_json_bytes(raw)
        if not isinstance(bank, dict):
            raise TypeError("Expected a bank JSON object")
        if (
            bank.get("schema_version") != "tef.bank.v2.1.0"
            or bank.get("catalog_version") != "tef.canada.catalog.v2.1.0"
        ):
            raise ValueError("Importer requires bank and canonical catalog version 2.1.0")
        prepared.bank = bank
        report.fingerprint = digest(bank)
        for collection in (
            "sources",
            "assets",
            "rubrics",
            "stimuli",
            "questions",
            "question_groups",
        ):
            values = bank.get(collection)
            if not isinstance(values, list) or len(values) > MAX_ENTITIES:
                raise ValueError("Invalid or oversized entity collection")
            report.counts[collection] = len(values)
        # Structural validation runs before touching entity fields or asset paths.
        issues = validate_bank(bank, package_root=None)
        for issue in issues:
            if issue.code != "ASSET_NOT_CHECKED":
                report.add(issue)
        if report.errors:
            return prepared
        root = (package_root or path.parent).resolve()
        from app.core.media_validation import validate_magic_bytes

        total = 0
        listening_bank = all(
            group["classification"]["module_code"] == "CO" for group in bank["question_groups"]
        )
        image_choices = {
            key(block["asset"])
            for question in bank["questions"]
            if question["format_code"] == "CO_AUDIO_IMAGE_MC4"
            for option in question["options"]
            for block in option["blocks"]
            if block["type"] == "image" and block["audience"] == "CANDIDATE"
        }
        for index, asset in enumerate(bank["assets"]):
            pointer = f"/assets/{index}"
            if (
                allow_pending_audio
                and asset["kind"] == "AUDIO"
                and all(
                    asset[name] is None
                    for name in ("locator", "sha256", "byte_size", "duration_ms")
                )
                and listening_bank
            ):
                prepared.pending_audio_assets.add(key(asset))
                report.add(
                    Issue(
                        "AUDIO_PENDING",
                        pointer,
                        "Imported as authoring drafts only; generate and attach the recording before delivery",
                        "WARNING",
                        "READINESS",
                    )
                )
                continue
            if (
                allow_pending_images
                and listening_bank
                and asset["kind"] == "IMAGE"
                and key(asset) in image_choices
                and all(
                    asset[name] is None
                    for name in (
                        "locator",
                        "sha256",
                        "byte_size",
                        "duration_ms",
                        "width_px",
                        "height_px",
                    )
                )
            ):
                prepared.pending_image_assets.add(key(asset))
                report.add(
                    Issue(
                        "IMAGE_PENDING",
                        pointer,
                        "Imported as authoring drafts only; attach the choice image before delivery",
                        "WARNING",
                        "READINESS",
                    )
                )
                continue
            try:
                locator = asset["locator"]
                if not locator or locator["kind"] != "PACKAGE":
                    raise ValueError(
                        "Importer requires materialized PACKAGE assets; no remote fetching"
                    )
                if asset["media_type"] not in EXTENSIONS:
                    raise ValueError("Unsupported asset MIME type")
                location = _asset_path(root, locator["path"])
                with location.open("rb") as stream:
                    content = stream.read(MAX_ASSET_BYTES + 1)
                total += len(content)
                if not content or len(content) > MAX_ASSET_BYTES or total > MAX_PACKAGE_BYTES:
                    raise ValueError("Asset or combined package exceeds import size limits")
                if (
                    len(content) != asset["byte_size"]
                    or hashlib.sha256(content).hexdigest() != asset["sha256"]
                ):
                    raise ValueError("Asset checksum or byte size differs from its manifest")
                validate_magic_bytes(io.BytesIO(content), asset["media_type"])
                prepared.assets[key(asset)] = content
            except (OSError, ValueError, AppException) as exc:
                report.add(Issue("ASSET_INVALID", pointer, str(exc)))
        # Local metadata checks (dimensions, WAV duration, SVG safety) are contract checks.
        if not report.errors:
            for issue in validate_bank(bank, package_root=root, asset_contents=prepared.assets):
                if issue.severity == "ERROR":
                    report.add(issue)
        if set(task_map or {}) - set(TASK_MAP):
            raise ValueError("Task override contains an unknown portable task code")
        _prepare_mapping(
            prepared, {**TASK_MAP, **(task_map or {})}, explicit_tasks=set(task_map or {})
        )
    except (OSError, ValueError, TypeError, RecursionError, ValidationError) as exc:
        report.add(Issue("INVALID_PACKAGE", "/", str(exc)))
    report.valid = report.errors == 0
    return prepared


def load_json_bytes(raw: bytes) -> Any:
    def pairs(items):
        result = {}
        for name, value in items:
            if name in result:
                raise ValueError(f"Duplicate JSON key: {name}")
            result[name] = value
        return result

    def constant(value):
        raise ValueError(f"Non-JSON number: {value}")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)


def _prepare_mapping(
    prepared: PreparedBank, task_map: dict[str, str], *, explicit_tasks: set[str]
) -> None:
    from app.modules.admin.bank_import_mapping import group_fields

    bank, report = prepared.bank, prepared.report
    seed_path = Path(__file__).parent / "seed/taxonomy_v1.yaml"
    taxonomy = yaml.safe_load(seed_path.read_text(encoding="utf-8"))
    skills = {s["code"]: s for s in taxonomy["skills"] if s["assessable"]}
    tasks = {t["code"]: t for t in taxonomy["task_types"]}
    binding = hashlib.sha256(seed_path.read_bytes()).hexdigest()
    questions = {key(q): q for q in bank["questions"]}
    for index, source in enumerate(bank["sources"]):
        if len(source["title"]) > 255:
            report.add(
                Issue(
                    "RUNTIME_FIELD_LIMIT",
                    f"/sources/{index}",
                    "Source title exceeds the application limit of 255 characters",
                )
            )
    for group in bank["question_groups"]:
        QuestionGroupWrite(
            **group_fields(prepared, group),
            stimuli=[
                GroupStimulusInput(stimulus_id=uuid.uuid5(uuid.NAMESPACE_URL, r["stimulus"]["id"]))
                for r in group["stimuli"]
            ],
            questions=[
                GroupQuestionInput(question_id=uuid.uuid5(uuid.NAMESPACE_URL, r["id"]))
                for r in group["questions"]
            ],
        )
        modality = MODULES[group["classification"]["module_code"]]
        task_code = group["classification"]["task_code"]
        task = task_map.get(task_code) if task_code else None
        if task_code == "CE_ADMIN_PRO" and task_code not in explicit_tasks:
            attached = {
                tag["code"]
                for ref in group["questions"]
                for tag in questions[key(ref)]["metadata"]["skill_tags"]
            }
            task = next(
                (
                    candidate
                    for candidate in ("professional_document", "administrative_document")
                    if attached <= set(taxonomy["task_type_skills"][candidate])
                ),
                task,
            )
        if task_code and (task not in tasks or tasks[task]["modality"] != modality):
            report.add(
                Issue(
                    "TASK_MAPPING",
                    "/question_groups",
                    f"No compatible canonical mapping for {task_code}",
                )
            )
        prepared.group_tasks[key(group)] = task
        for ref in group["questions"]:
            if key(ref) in prepared.question_tasks and prepared.question_tasks[key(ref)] != task:
                report.add(
                    Issue(
                        "TASK_MAPPING", "/questions", "Shared question has incompatible group tasks"
                    )
                )
            prepared.question_tasks[key(ref)] = task
        for entry in group["stimuli"]:
            ref = key(entry["stimulus"])
            if (
                ref in prepared.stimulus_modalities
                and prepared.stimulus_modalities[ref] != modality
            ):
                report.add(
                    Issue(
                        "MODALITY_MAPPING",
                        "/stimuli",
                        "Shared stimulus has incompatible modalities",
                    )
                )
            prepared.stimulus_modalities[ref] = modality
    for index, stimulus in enumerate(bank["stimuli"]):
        if len(stimulus["editorial_title"] or stimulus["id"]) > 255:
            report.add(
                Issue(
                    "RUNTIME_FIELD_LIMIT",
                    f"/stimuli/{index}",
                    "Editorial title exceeds the application limit of 255 characters",
                )
            )
        StimulusBankFields(
            external_id=stimulus["id"],
            source_revision=stimulus["revision"],
            content_type=stimulus["content_type"],
            content_blocks=stimulus["blocks"],
            student_presentation=stimulus.get("student_presentation"),
            source_metadata=stimulus["source_metadata"],
            provenance_payload=stimulus["provenance"],
        )
        if key(stimulus) not in prepared.stimulus_modalities:
            report.add(
                Issue(
                    "MODALITY_MAPPING", f"/stimuli/{index}", "Unused stimulus has no group modality"
                )
            )
    for index, q in enumerate(bank["questions"]):
        QuestionBankFields(external_id=q["id"], source_revision=q["revision"], bank_payload=q)
        generator = q["provenance"]["generator"] or {}
        if any(len(generator.get(field) or "") > 100 for field in ("model", "prompt_version")):
            report.add(
                Issue(
                    "RUNTIME_FIELD_LIMIT",
                    f"/questions/{index}",
                    "Generator model or prompt version exceeds the application limit of 100 characters",
                )
            )
        if key(q) not in prepared.question_tasks:
            report.add(
                Issue(
                    "TASK_MAPPING",
                    f"/questions/{index}",
                    "Unused question has no group task context",
                )
            )
        extra = q["metadata"]["additional_metadata"]
        declared = extra.get("taxonomy_binding")
        if declared and (
            declared.get("source_sha256") != binding
            or declared.get("taxonomy_version_id") != taxonomy["taxonomy_version"]["id"]
        ):
            report.add(
                Issue(
                    "TAXONOMY_BINDING",
                    f"/questions/{index}",
                    "Taxonomy binding differs from the bundled canonical seed",
                )
            )
        dimension_weights: dict[str, float] = {}
        primary_dimensions: Counter[str] = Counter()
        for tag in q["metadata"]["skill_tags"]:
            skill = skills.get(tag["code"])
            task = prepared.question_tasks.get(key(q))
            if not skill or (
                task and tag["code"] not in taxonomy["task_type_skills"].get(task, [])
            ):
                report.add(
                    Issue(
                        "SKILL_MAPPING",
                        f"/questions/{index}",
                        f"Skill {tag['code']} is not an applicable canonical leaf for {task}",
                    )
                )
                continue
            weight = extra.get("skill_weights", {}).get(tag["code"], 1.0)
            if (
                not isinstance(weight, (int, float))
                or isinstance(weight, bool)
                or not 0 < weight <= 1
            ):
                report.add(
                    Issue(
                        "SKILL_WEIGHT",
                        f"/questions/{index}",
                        "Skill weight must be between zero and one",
                    )
                )
                continue
            dimension_weights[skill["dimension"]] = (
                dimension_weights.get(skill["dimension"], 0.0) + weight
            )
            primary_dimensions[skill["dimension"]] += tag["role"] == "PRIMARY"
        if any(abs(w - 1) > 0.01 for w in dimension_weights.values()) or any(
            v > 1 for v in primary_dimensions.values()
        ):
            report.add(
                Issue(
                    "SKILL_WEIGHT",
                    f"/questions/{index}",
                    "Weights/primary roles do not satisfy canonical dimension rules",
                )
            )
