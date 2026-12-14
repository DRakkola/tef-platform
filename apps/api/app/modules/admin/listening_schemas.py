"""Validated admin listening authoring and generation contracts."""

import datetime
import uuid
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.assessments.bank_schemas import Code

MAX_DIALOGUE_SPEAKERS = 6
MAX_DIALOGUE_TURNS = 40
MAX_TRANSCRIPT_LENGTH = 12_000
SpeakerName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]

VoiceGender = Literal["male", "female"]
VoiceAge = Literal["young_adult", "adult", "older_adult"]
VoiceAccent = Literal[
    "canadian", "parisian", "marseille", "quebec", "second_language", "belgian", "moroccan"
]


class AudioDelivery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tone: Literal["neutral", "caricature", "humorous", "sarcastic"] = "neutral"
    speech_register: Literal["neutral", "formal", "informal"] = "neutral"
    pace: Literal["natural", "fast", "very_fast"] = "natural"
    oral_markers: bool = False


class AudioGenerationOptions(AudioDelivery):
    voice_gender: VoiceGender | Literal["random"] = "random"
    voice_age: VoiceAge | Literal["random"] = "random"
    accent: VoiceAccent | Literal["random"] = "random"


class AudioGenerationProfile(AudioDelivery):
    voice_gender: VoiceGender
    voice_age: VoiceAge
    accent: VoiceAccent
    first_language: Literal["espagnol", "portugais", "italien"] | None = None


class TranscriptTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    turn_id: Code
    speaker: SpeakerName
    text: str = Field(min_length=1, max_length=MAX_TRANSCRIPT_LENGTH)


class TranscriptContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transcript: str | None = Field(default=None, min_length=1, max_length=MAX_TRANSCRIPT_LENGTH)
    turns: list[TranscriptTurn] | None = Field(
        default=None, min_length=2, max_length=MAX_DIALOGUE_TURNS
    )

    @model_validator(mode="after")
    def validate_content(self) -> Self:
        if (self.transcript is None) == (self.turns is None):
            raise ValueError("Renseignez un monologue ou des répliques de dialogue.")
        if self.turns is not None:
            if any(not turn.text.strip() for turn in self.turns):
                raise ValueError("Renseignez chaque réplique du dialogue.")
            if len({turn.turn_id for turn in self.turns}) != len(self.turns):
                raise ValueError("Chaque réplique doit avoir un identifiant distinct.")
            if len({turn.speaker for turn in self.turns}) > MAX_DIALOGUE_SPEAKERS:
                raise ValueError("Limitez le dialogue à six intervenants.")
            if (
                sum(len(turn.text) for turn in self.turns) + len(self.turns) - 1
                > MAX_TRANSCRIPT_LENGTH
            ):
                raise ValueError("Limitez le dialogue à 12 000 caractères.")
        return self


class TranscriptCreate(TranscriptContent):
    title: str = Field(min_length=1, max_length=255)


class TranscriptWrite(TranscriptContent):
    expected_version: int = Field(ge=1)


class SpeakerOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    speaker: SpeakerName
    options: AudioGenerationOptions


class SpeakerProfile(BaseModel):
    speaker: SpeakerName
    profile: AudioGenerationProfile


class AudioGenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    voice: Literal["Kore", "Puck", "Charon", "Aoede"] = "Kore"
    style: str = Field(
        default="Débit naturel, articulation claire, ton informatif.", max_length=500
    )
    options: AudioGenerationOptions | None = None
    speaker_options: list[SpeakerOptions] | None = Field(
        default=None, min_length=1, max_length=MAX_DIALOGUE_SPEAKERS
    )

    @model_validator(mode="after")
    def validate_options(self) -> Self:
        if self.options and self.speaker_options:
            raise ValueError("Choisissez un profil de narration ou des profils par intervenant.")
        return self


class TranscriptResponse(BaseModel):
    stimulus_id: uuid.UUID
    version: int
    transcript: str
    turns: list[TranscriptTurn] = Field(default_factory=list)
    supported: bool
    generation_available: bool
    profile_generation_available: bool
    model: str
    latest_job_id: uuid.UUID | None = None
    attached_job_id: uuid.UUID | None = None
    audio_media_asset_id: uuid.UUID | None = None
    linked_question_count: int = Field(default=0, ge=0)
    uploaded_audio: bool = False


class AudioJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    stimulus_id: uuid.UUID
    stimulus_version: int
    operation: Literal["generation", "transcription"] = "generation"
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    media_asset_id: uuid.UUID | None
    error_message: str | None
    created_at: datetime.datetime
    profile: AudioGenerationProfile | None = None
    speaker_profiles: list[SpeakerProfile] = Field(default_factory=list)


class TranscriptionSettings(BaseModel):
    available: bool
    max_bytes: int


LISTENING_REMOVED_AT = "listening_removed_at"


class TranscriptRemovalPreview(BaseModel):
    token: str
    linked_question_count: int
    audio_count: int
    retained_audio_count: int
    blocked_reason: str | None = None


class TranscriptRemovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(pattern=r"^[0-9a-f]{64}$")


class TranscriptRemovalResult(BaseModel):
    archived_questions: int
    audio_cleanup_failures: int
