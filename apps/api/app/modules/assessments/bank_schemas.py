"""Typed authoring and public contracts for rich stimuli and reusable question groups."""

from __future__ import annotations

import json
import re
import uuid
from typing import Annotated, Literal, Self
from urllib.parse import unquote, urlsplit

from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter, model_validator

Code = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_.:-]{0,127}$")]
Text = Annotated[str, Field(min_length=1, max_length=100_000)]
Audience = Literal["CANDIDATE", "REVIEW_ONLY", "INTERLOCUTOR", "EVALUATOR"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AssetReference(StrictModel):
    id: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")]
    revision: int = Field(ge=1)


class TextRun(StrictModel):
    type: Literal["text"]
    text: Text
    marks: list[
        Literal["STRONG", "EMPHASIS", "UNDERLINE", "STRIKETHROUGH", "SUPERSCRIPT", "SUBSCRIPT"]
    ] = Field(default_factory=list, max_length=6)


class GapRun(StrictModel):
    type: Literal["gap"]
    gap_id: Code
    source_label: Text | None = None


Run = Annotated[TextRun | GapRun, Field(discriminator="type")]


class BlockBase(StrictModel):
    block_id: Code
    audience: Audience


class ParagraphBlock(BlockBase):
    type: Literal["paragraph"]
    runs: list[Run] = Field(min_length=1, max_length=500)


class HeadingBlock(BlockBase):
    type: Literal["heading"]
    level: int = Field(ge=1, le=6)
    text: Text


class ListItem(StrictModel):
    item_id: Code
    runs: list[Run] = Field(min_length=1, max_length=500)


class ListBlock(BlockBase):
    type: Literal["list"]
    ordered: bool
    items: list[ListItem] = Field(min_length=1, max_length=500)


class DocumentField(StrictModel):
    field_id: Code
    label: Text
    value: Text


class FieldGroupBlock(BlockBase):
    type: Literal["field_group"]
    fields: list[DocumentField] = Field(min_length=1, max_length=500)


class TableColumn(StrictModel):
    column_id: Code
    label: Text


class TableCell(StrictModel):
    column_id: Code
    runs: list[Run] = Field(min_length=1, max_length=500)


class TableRow(StrictModel):
    row_id: Code
    cells: list[TableCell] = Field(min_length=1, max_length=100)


class TableBlock(BlockBase):
    type: Literal["table"]
    columns: list[TableColumn] = Field(min_length=1, max_length=100)
    rows: list[TableRow] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def rectangular(self) -> Self:
        columns = [c.column_id for c in self.columns]
        if len(columns) != len(set(columns)):
            raise ValueError("Duplicate table column ID")
        if len({r.row_id for r in self.rows}) != len(self.rows):
            raise ValueError("Duplicate table row ID")
        for row in self.rows:
            if sorted(c.column_id for c in row.cells) != sorted(columns):
                raise ValueError("Each row must have exactly one cell per column")
        return self


class ImageBlock(BlockBase):
    type: Literal["image"]
    asset: AssetReference
    caption: Text | None = None
    alternative_text: Text
    alternative_text_policy: Literal["DISPLAY", "ASSISTIVE_ONLY", "REVIEW_ONLY"]


class AudioInterval(StrictModel):
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)

    @model_validator(mode="after")
    def increasing(self) -> Self:
        if self.end_ms <= self.start_ms:
            raise ValueError("Audio interval end must follow its start")
        return self


class AudioBlock(BlockBase):
    type: Literal["audio"]
    asset: AssetReference
    segment: AudioInterval | None = None


class DialogueTurn(StrictModel):
    turn_id: Code
    speaker: Text
    text: Text
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def paired_interval(self) -> Self:
        if (self.start_ms is None) != (self.end_ms is None):
            raise ValueError("Dialogue timestamps must be paired")
        if self.start_ms is not None and (self.end_ms is None or self.end_ms <= self.start_ms):
            raise ValueError("Dialogue interval end must follow its start")
        return self


class DialogueBlock(BlockBase):
    type: Literal["dialogue"]
    turns: list[DialogueTurn] = Field(min_length=1, max_length=500)
    audio_asset: AssetReference | None = None


RichBlock = Annotated[
    ParagraphBlock
    | HeadingBlock
    | ListBlock
    | FieldGroupBlock
    | TableBlock
    | ImageBlock
    | AudioBlock
    | DialogueBlock,
    Field(discriminator="type"),
]


class PresentationGap(StrictModel):
    gap_id: Code
    markdown_token: Text
    display_label: Text


class StudentPresentation(StrictModel):
    """Only allowlisted public fields; no source, rubric or answer data."""

    version: Literal["tef.stimulus.presentation.v1.0.0"]
    format: Literal["GFM"]
    document_type: Literal[
        "EMAIL",
        "E_TICKET",
        "EVENT_TICKET",
        "DELIVERY_NOTICE",
        "APPOINTMENT_NOTICE",
        "ENROLMENT_NOTICE",
        "SERVICE_NOTICE",
        "PROPERTY_LISTING",
        "CLASSIFIED_AD",
        "JOB_AD",
        "PRODUCT_LISTING",
        "SERVICE_LISTING",
        "TRAVEL_OFFER",
        "RESTAURANT_LISTING",
        "BOOK_LISTING",
        "PET_AD",
        "NOTICE_SIGN",
        "PUBLIC_NOTICE",
        "PUBLIC_BULLETIN",
        "INTERNAL_MEMO",
        "REGULATIONS",
        "PROCEDURE",
        "CONTRACT_EXCERPT",
        "PRESS_ARTICLE",
        "ARTICLE_EXCERPT",
        "CLOZE_SENTENCE",
        "CLOZE_DOCUMENT",
        "REPORT_INTRO",
        "CHART",
    ]
    markdown: Text
    source_block_ids: list[Code] = Field(max_length=2000)
    gap_tokens: list[PresentationGap] = Field(max_length=500)
    asset_refs: list[AssetReference] = Field(max_length=100)
    data_basis: Literal["SOURCE_TEXT", "SOURCE_VALUES", "ILLUSTRATIVE_TREND"]

    @model_validator(mode="after")
    def safe_markdown(self) -> Self:
        if not self.markdown.strip():
            raise ValueError("Student Markdown cannot be empty")
        if re.search(r"<\s*(?:/?[A-Za-z]|!)", self.markdown):
            raise ValueError("Raw HTML is not accepted in student Markdown")
        for match in re.finditer(r"(!?)\[[^\]]*\]\(([^\s)]+)(?:\s+[^)]*)?\)", self.markdown):
            destination = match[2].strip("<>")
            destination = unquote(destination)
            if any(ord(char) < 32 for char in destination):
                raise ValueError("Markdown destinations cannot contain control characters")
            if match[1]:
                if (
                    not destination.startswith("assets/")
                    or any(c in destination for c in ("\\", ":", "?", "#", "%"))
                    or ".." in destination.split("/")
                ):
                    raise ValueError("Images must reference safe relative assets/ paths")
            elif urlsplit(destination).scheme not in ("https", "mailto"):
                raise ValueError("Unsupported Markdown link scheme")
        if len(set(self.source_block_ids)) != len(self.source_block_ids):
            raise ValueError("Duplicate source block IDs")
        if len({g.gap_id for g in self.gap_tokens}) != len(self.gap_tokens):
            raise ValueError("Duplicate presentation gap IDs")
        if len({(a.id, a.revision) for a in self.asset_refs}) != len(self.asset_refs):
            raise ValueError("Duplicate presentation asset references")
        for gap in self.gap_tokens:
            if self.markdown.count(gap.markdown_token) != 1:
                raise ValueError("Every presentation gap token must occur exactly once")
        return self


class StimulusBankFields(BaseModel):
    external_id: Code | None = None
    source_revision: int | None = Field(default=None, ge=1)
    content_type: Literal["DOCUMENT", "TEXT", "AUDIO", "IMAGE", "GRAPH", "MIXED"] | None = None
    content_blocks: list[RichBlock] | None = Field(default=None, max_length=2000)
    student_presentation: StudentPresentation | None = None
    source_metadata: dict[str, JsonValue] | None = None
    provenance_payload: dict[str, JsonValue] | None = None

    @model_validator(mode="after")
    def validate_bank_content(self) -> Self:
        if len(json.dumps(self.model_dump(mode="json"), ensure_ascii=False).encode()) > 1_048_576:
            raise ValueError("Stimulus authoring payload exceeds 1 MiB")
        if self.content_blocks is not None:
            ids = [block.block_id for block in self.content_blocks]
            if len(ids) != len(set(ids)):
                raise ValueError("Duplicate stimulus block IDs")
            gap_ids: list[str] = []
            public_gap_ids: set[str] = set()
            for block in self.content_blocks:
                local_ids: list[str] = []
                if isinstance(block, ListBlock):
                    local_ids = [item.item_id for item in block.items]
                elif isinstance(block, FieldGroupBlock):
                    local_ids = [field.field_id for field in block.fields]
                elif isinstance(block, DialogueBlock):
                    local_ids = [turn.turn_id for turn in block.turns]
                if len(local_ids) != len(set(local_ids)):
                    raise ValueError("Duplicate local IDs inside stimulus block")

                def collect_gaps(value: JsonValue) -> list[str]:
                    if isinstance(value, dict):
                        if value.get("type") == "gap":
                            return [str(value["gap_id"])]
                        return [gap for child in value.values() for gap in collect_gaps(child)]
                    if isinstance(value, list):
                        return [gap for child in value for gap in collect_gaps(child)]
                    return []

                block_gaps = collect_gaps(block.model_dump(mode="json"))
                gap_ids.extend(block_gaps)
                if block.audience == "CANDIDATE":
                    public_gap_ids.update(block_gaps)
            if len(gap_ids) != len(set(gap_ids)):
                raise ValueError("Duplicate stimulus gap IDs")
            if self.student_presentation is not None:
                public_ids = {b.block_id for b in self.content_blocks if b.audience == "CANDIDATE"}
                if not set(self.student_presentation.source_block_ids) <= public_ids:
                    raise ValueError("Presentation references missing or private source blocks")
                if not {g.gap_id for g in self.student_presentation.gap_tokens} <= public_gap_ids:
                    raise ValueError("Presentation references missing or private source gaps")
        return self


class QuestionBankFields(BaseModel):
    external_id: Code | None = None
    source_revision: int | None = Field(default=None, ge=1)
    bank_payload: dict[str, JsonValue] | None = None

    @model_validator(mode="after")
    def bounded_payload(self) -> Self:
        if len(json.dumps(self.bank_payload, ensure_ascii=False).encode()) > 1_048_576:
            raise ValueError("Question authoring payload exceeds 1 MiB")
        if self.bank_payload is not None and "targets" in self.bank_payload:
            TypeAdapter(list[StimulusSelector]).validate_python(self.bank_payload["targets"])
        return self


class StimulusSelector(StrictModel):
    kind: Literal["BLOCK", "FIELD", "GAP", "TABLE_CELL", "AUDIO_INTERVAL", "IMAGE_REGION"]
    stimulus: AssetReference
    block_id: Code
    field_id: Code | None = None
    gap_id: Code | None = None
    row_id: Code | None = None
    column_id: Code | None = None
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, ge=0)
    x: float | None = Field(default=None, ge=0, le=1)
    y: float | None = Field(default=None, ge=0, le=1)
    width: float | None = Field(default=None, gt=0, le=1)
    height: float | None = Field(default=None, gt=0, le=1)

    @model_validator(mode="after")
    def required_coordinates(self) -> Self:
        required = {
            "BLOCK": (),
            "FIELD": ("field_id",),
            "GAP": ("gap_id",),
            "TABLE_CELL": ("row_id", "column_id"),
            "AUDIO_INTERVAL": ("start_ms", "end_ms"),
            "IMAGE_REGION": ("x", "y", "width", "height"),
        }[self.kind]
        if any(getattr(self, key) is None for key in required):
            raise ValueError("Selector is missing its required coordinates")
        if self.kind == "AUDIO_INTERVAL" and (
            self.start_ms is None or self.end_ms is None or self.end_ms <= self.start_ms
        ):
            raise ValueError("Invalid selector interval")
        if self.kind == "IMAGE_REGION":
            if self.x is None or self.y is None or self.width is None or self.height is None:
                raise ValueError("Image selector requires coordinates")
            if self.x + self.width > 1 or self.y + self.height > 1:
                raise ValueError("Image region exceeds image bounds")
        return self


class GroupStimulusInput(StrictModel):
    stimulus_id: uuid.UUID
    version: int | None = Field(default=None, ge=1)
    display_label: str | None = Field(default=None, max_length=255)


class GroupQuestionInput(StrictModel):
    question_id: uuid.UUID
    version: int | None = Field(default=None, ge=1)


class QuestionGroupWrite(StrictModel):
    title: str = Field(min_length=1, max_length=255)
    external_id: Code | None = None
    source_revision: int | None = Field(default=None, ge=1)
    instruction: str | None = Field(default=None, max_length=100_000)
    modality: Literal["reading", "listening", "writing", "speaking"]
    task_type_id: uuid.UUID | None = None
    assembly_policy: Literal["KEEP_TOGETHER", "MAY_SPLIT", "UNKNOWN"] = "UNKNOWN"
    classification: dict[str, JsonValue] = Field(default_factory=dict)
    presentation: dict[str, JsonValue] = Field(default_factory=dict)
    source_metadata: dict[str, JsonValue] = Field(default_factory=dict)
    stimuli: list[GroupStimulusInput] = Field(default_factory=list, max_length=16)
    questions: list[GroupQuestionInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_members(self) -> Self:
        for values in (
            [s.stimulus_id for s in self.stimuli],
            [q.question_id for q in self.questions],
        ):
            if len(values) != len(set(values)):
                raise ValueError("Duplicate group member")
        if len(self.model_dump_json().encode()) > 1_048_576:
            raise ValueError("Group payload exceeds 1 MiB")
        return self


class QuestionGroupUpdate(QuestionGroupWrite):
    expected_version: int = Field(ge=1)


class StimulusPatch(StimulusBankFields):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=255)
    modality: Literal["reading", "listening", "writing", "speaking"] | None = None
    content_text: str | None = Field(default=None, max_length=100_000)
    text_format: Literal["plain", "plain_text", "markdown", "table", "multi_doc"] | None = None
    source_citation: str | None = Field(default=None, max_length=10_000)


class GroupVersionResponse(StrictModel):
    id: uuid.UUID
    group_id: uuid.UUID
    version: int
    snapshot: dict[str, JsonValue]


class GroupListResponse(StrictModel):
    items: list[GroupVersionResponse]
    total: int
    page: int
    page_size: int


class CandidateImage(StrictModel):
    asset: AssetReference
    alt: str
    caption: str | None = None


class PublicGroupOption(StrictModel):
    id: str
    content: str
    order_index: int
    stimulus_target: StimulusSelector | None = None
    image: CandidateImage | None = None


class ResolvedBankAsset(StrictModel):
    asset: AssetReference | None = None
    path: str
    url: str
    media_type: str
    expires_in: int


class ResolvedBankAssetList(StrictModel):
    items: list[ResolvedBankAsset]
    total: int
    page: int
    page_size: int


class PublicGroupQuestion(StrictModel):
    id: uuid.UUID
    version: int
    prompt: str
    instructions: str | None = None
    response_type: str
    options: list[PublicGroupOption]
    response_config: dict[str, JsonValue] = Field(default_factory=dict)
    targets: list[StimulusSelector] = Field(default_factory=list)


class PublicGroupStimulus(StrictModel):
    id: uuid.UUID
    version: int
    reference: AssetReference | None = None
    display_label: str | None = None
    content_text: str | None = None
    text_format: str
    student_presentation: StudentPresentation | None = None
    audio_assets: list[AssetReference] = Field(default_factory=list)


class PublicGroupPreview(StrictModel):
    id: uuid.UUID
    version: int
    instruction: str | None
    stimuli: list[PublicGroupStimulus]
    questions: list[PublicGroupQuestion]
