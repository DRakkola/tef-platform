"""Resolve generation options once, before a listening audio job is dispatched."""

import re
from secrets import choice
from typing import get_args

from app.modules.admin.listening_schemas import (
    AudioGenerationOptions,
    AudioGenerationProfile,
    VoiceAccent,
    VoiceAge,
    VoiceGender,
)

AGE_DIRECTIONS = {
    "young_adult": "voix d'une personne adulte de 25 ans",
    "adult": "voix adulte d'âge moyen",
    "older_adult": "voix d'une personne âgée de 70 ans",
}
ACCENT_DIRECTIONS = {
    "canadian": "français canadien hors Québec, avec une prononciation franco-ontarienne",
    "parisian": "français parisien contemporain",
    "marseille": "français de Marseille, avec des intonations méridionales naturelles",
    "quebec": "français québécois contemporain",
    "second_language": "français langue seconde, influencé par la prononciation de la langue première",
    "belgian": "français de Belgique avec une prononciation bruxelloise francophone",
    "moroccan": "français du Maroc, avec des intonations marocaines naturelles",
}
TONE_DIRECTIONS = {
    "neutral": "ton neutre",
    "caricature": "jeu théâtral caricatural, expressif, avec des intonations exagérées",
    "humorous": "ton humoristique et enjoué",
    "sarcastic": "ton sarcastique avec une ironie audible",
}
REGISTER_DIRECTIONS = {
    "neutral": "registre courant",
    "formal": "registre formel et soigné",
    "informal": "registre informel et conversationnel",
}
PACE_DIRECTIONS = {
    "natural": "débit naturel",
    "fast": "débit rapide et fluide",
    "very_fast": "débit très rapide, enchaînements serrés et articulation intelligible",
}
MARKER_BOUNDARY = re.compile(r"(?<=[!?…])\s+(?=[A-ZÀ-ÖØ-Þ])|(?<!\b[A-Z])(?<=\.)\s+(?=[A-ZÀ-ÖØ-Þ])")


def resolve_profile(options: AudioGenerationOptions) -> AudioGenerationProfile:
    accent = choice(get_args(VoiceAccent)) if options.accent == "random" else options.accent
    return AudioGenerationProfile(
        voice_gender=(
            choice(get_args(VoiceGender))
            if options.voice_gender == "random"
            else options.voice_gender
        ),
        voice_age=choice(get_args(VoiceAge))
        if options.voice_age == "random"
        else options.voice_age,
        accent=accent,
        first_language=choice(("espagnol", "portugais", "italien"))
        if accent == "second_language"
        else None,
        tone=options.tone,
        speech_register=options.speech_register,
        pace=options.pace,
        oral_markers=options.oral_markers,
    )


def voice_design(profile: AudioGenerationProfile) -> dict[str, str]:
    accent = ACCENT_DIRECTIONS[profile.accent]
    if profile.first_language:
        accent = f"{accent} ({profile.first_language})"
    gender = "masculine" if profile.voice_gender == "male" else "féminine"
    return {
        "gender": profile.voice_gender,
        "language_code": "fr-FR",
        "input": f"Une {AGE_DIRECTIONS[profile.voice_age]} {gender}, parlant en {accent}.",
    }


def delivery_style(profile: AudioGenerationProfile) -> str:
    return ", ".join(
        (
            TONE_DIRECTIONS[profile.tone],
            REGISTER_DIRECTIONS[profile.speech_register],
            PACE_DIRECTIONS[profile.pace],
        )
    )


def add_oral_markers(
    transcript: str, profile: AudioGenerationProfile, *, opening: bool = True
) -> str:
    if not profile.oral_markers:
        return transcript
    if profile.speech_register == "formal":
        prefix, transition = "<breath> ", "<short pause> "
    else:
        prefix, transition = "Eh bien, ", "euh… "
    return (prefix if opening else "") + MARKER_BOUNDARY.sub(
        lambda boundary: boundary[0] + transition, transcript, count=1
    )
