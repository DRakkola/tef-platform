"""Bounded contracts for private, editable listening projects."""

import datetime
import json
import uuid
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.admin.listening_schemas import TranscriptTurn

ASSETS = Path(__file__).with_name("studio_assets")
VOICES = {v["id"]: v for v in json.loads((ASSETS / "voices.json").read_text(encoding="utf-8"))}
VocalTag = Literal[
    "<laugh>",
    "<chuckle>",
    "<giggle>",
    "<snicker>",
    "<cackle>",
    "<cheer>",
    "<breath>",
    "<heavy breath>",
    "<exhales>",
    "<sigh>",
    "<pant>",
    "<yawn>",
    "<phew>",
    "<gasp>",
    "<cry>",
    "<sob>",
    "<whimper>",
    "<groan>",
    "<moan>",
    "<scream>",
    "<shout>",
    "<shriek>",
    "<argh>",
    "<grr>",
    "<growl>",
    "<grunt>",
    "<hiss>",
    "<pff>",
    "<snort>",
    "<tsk>",
    "<cough>",
    "<sneeze>",
    "<throat-clearing>",
    "<whispers>",
    "<short pause>",
    "<long pause>",
]

LEGACY_CUES = {
    "Pause courte": "<short pause>",
    "Pause longue": "<long pause>",
    "Inspiration": "<breath>",
    "Soupir": "<sigh>",
    "Rire": "<laugh>",
    "Euh…": "euh…",
    "Eh bien…": "eh bien…",
    "Alors…": "alors…",
}
BUILTINS = ("cafe", "street", "keyboard")
Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^<>\r\n]+$"),
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Cue(Strict):
    pos: int = Field(ge=0, le=12000)
    label: (
        VocalTag
        | Literal[
            "Pause courte",
            "Pause longue",
            "Inspiration",
            "Soupir",
            "Rire",
            "Euh…",
            "Eh bien…",
            "Alors…",
        ]
    )
    manual: bool = False


class Delivery(Strict):
    mood: Literal[
        "Conversationnel",
        "Motivé",
        "Pessimiste",
        "Neutre",
        "Hésitant",
        "Déçu",
        "Rassurant",
        "Chaleureux",
        "Professionnel",
        "Impatient",
        "Enthousiaste",
        "Ironique",
        "Surpris",
        "Journalistique",
        "Pédagogique",
        "Inquiet",
        "Sarcastique",
        "Humoristique",
        "Caricatural",
        "Optimiste",
        "Détendu",
        "Spontané",
        "Agacé",
        "Frustré",
        "Autoritaire",
        "Diplomatique",
        "Nerveux",
        "Triste",
        "Soulagé",
        "Publicitaire",
        "Documentaire",
        "Annonce publique",
    ] = "Conversationnel"
    strength: Literal["Subtile", "Modérée", "Forte"] = "Modérée"
    note: str = Field(default="", max_length=450, pattern="^[^<>]*$")


class Ambience(Strict):
    source: Literal["none", "cafe", "street", "keyboard"] | uuid.UUID = "none"
    volume: int = Field(default=15, ge=0, le=100)
    duck: bool = True


class Design(Strict):
    base: str | None = Field(default=None, max_length=100)
    gender: Literal["female", "male"] = "female"
    age: Literal["Jeune adulte", "Adulte", "Senior"] = "Adulte"
    accent: Literal[
        "Paris",
        "Québec",
        "Marseille",
        "Belgique",
        "Maroc",
        "Canada hors Québec",
        "Français langue seconde",
    ] = "Paris"
    pitch: Literal["Grave", "Médium", "Aiguë"] = "Médium"
    tone: Literal["Chaleureux", "Rauque", "Doux", "Clair", "Nasillard"] = "Chaleureux"
    description: str = Field(default="", max_length=500, pattern="^[^<>]*$")

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.base is not None and self.base not in VOICES:
            raise ValueError("Voix de départ inconnue")
        return self


class Speaker(Strict):
    name: Name
    voice: str = Field(min_length=1, max_length=100)
    delivery: Delivery = Field(default_factory=Delivery)
    pace: Literal["Naturel", "Rapide", "Très rapide", "Lent"] = "Naturel"
    speech_register: Literal["Courant", "Formel", "Informel"] = "Courant"
    effect: Literal[
        "Studio",
        "Téléphone",
        "Smartphone",
        "Message vocal",
        "Radio",
        "Haut-parleur",
        "Interphone",
        "Écho",
        "Grande salle",
        "Visioconférence",
    ] = "Studio"
    intensity: int = Field(default=60, ge=0, le=100)
    ambience: Ambience = Field(default_factory=Ambience)


class Line(TranscriptTurn):
    speaker: Name
    text: str = Field(min_length=1, max_length=12000, pattern=r"^[^<>]+$")
    cues: list[Cue] = Field(default_factory=list, max_length=64)
    removed: list[Cue] = Field(default_factory=list, max_length=64)
    override: Delivery | None = None

    @model_validator(mode="after")
    def one_vocal_cue_per_boundary(self) -> Self:
        # Older drafts can contain stacked cues. Prefer a manual direction at
        # each position, keeping spoken fillers and the author's original order.
        vocal_at: dict[int, Cue] = {}
        for cue in self.cues:
            if LEGACY_CUES.get(cue.label, cue.label).startswith("<") and (
                cue.pos not in vocal_at or cue.manual and not vocal_at[cue.pos].manual
            ):
                vocal_at[cue.pos] = cue
        self.cues = [
            cue
            for cue in self.cues
            if not LEGACY_CUES.get(cue.label, cue.label).startswith("<") or vocal_at[cue.pos] is cue
        ]
        return self

    def spoken(self, performance: bool = False) -> str:
        if not self.cues:
            return self.text
        words = self.text.split()
        for c in sorted(self.cues, key=lambda c: c.pos, reverse=True):
            token = LEGACY_CUES.get(c.label, c.label)
            if performance or not token.startswith("<"):
                words.insert(c.pos, token)
        return " ".join(words)


class Script(Strict):
    lines: list[Line] = Field(min_length=1, max_length=40)
    cast: list[Speaker] = Field(min_length=1, max_length=6)
    ambience: Ambience = Field(default_factory=Ambience)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if len({x.turn_id for x in self.lines}) != len(self.lines):
            raise ValueError("Répliques en double")
        names = {x.name for x in self.cast}
        if len(names) != len(self.cast) or names != {line.speaker for line in self.lines}:
            raise ValueError("Intervenants incohérents")
        if any(
            not l.text.strip() or any(c.pos > len(l.text.split()) for c in l.cues)
            for l in self.lines
        ):
            raise ValueError("Position de tag invalide")
        if (
            max(
                len("\n".join(l.text for l in self.lines)),
                len("\n".join(l.spoken() for l in self.lines)),
            )
            > 12000
        ):
            raise ValueError("Limite de 12 000 caractères")
        return self

    def speaker(self, line: Line) -> Speaker:
        return next(p for p in self.cast if p.name == line.speaker)


class Revision(Strict):
    version: int = Field(ge=1)
    revision: int = Field(ge=0)


class Save(Revision):
    script: Script


class Render(Revision):
    mode: Literal["smart", "full", "line", "design", "sample", "tags", "reset"]
    turn_ids: list[str] = Field(default_factory=list, max_length=40)
    voice: Name | None = None
    design: Design | None = None
    convert: bool = False


class CustomVoice(Strict):
    id: str
    design: Design
    expires: str
    sample: str | None = None


class TurnTiming(Strict):
    turn_id: str
    text: str
    duration: float = Field(ge=0)
    # Estimated word onsets in seconds, indexed by the raw script words.
    starts: list[float] = Field(default_factory=list, max_length=12000)


class StudioView(Revision):
    timings: dict[str, TurnTiming]
    sample_timing: TurnTiming | None = None
    approved_timings: list[TurnTiming] = Field(max_length=40)
    title: str
    script: Script
    approved_id: uuid.UUID | None
    approved_text: str
    preview: str | None
    preview_version: int | None = None
    preview_generated_at: datetime.datetime | None = None
    takes: dict[str, str]
    sample: str | None
    voices: list[CustomVoice]
    needs_conversion: bool
    enabled: bool
    job_id: uuid.UUID | None
    peaks: list[float] = Field(max_length=160)
    pending: list[str] = Field(max_length=40)


class Voice(Strict):
    id: str
    name: str
    accent: str
    age: int | None
    gender: str
    pitch: str
    tone: str | None
    featured: bool
    sample: bool


class Catalogue(Strict):
    items: list[Voice]
    total: int
