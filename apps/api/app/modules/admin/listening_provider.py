"""Bounded Gemini TTS REST adapter. Neither transcripts nor keys are logged."""

import base64
import binascii
import io
import json
import wave

import httpx

from app.core.config import settings

MAX_AUDIO_BYTES = 10 * 1024 * 1024


def synthesize_speech(request: dict) -> tuple[bytes, float]:
    if not settings.GEMINI_API_KEY:
        raise ValueError("Speech generation is unavailable")
    payload = {
        "model": request["model"],
        "input": [
            {
                "type": "user_input",
                "content": [
                    {
                        "type": "text",
                        "text": request["transcript"],
                        "annotations": [{"type": "speech_metadata", "style": request["style"]}],
                    }
                ],
            }
        ],
        "response_format": {"type": "audio", "mime_type": "audio/wav"},
        "generation_config": {"speech_config": [{"voice": request["voice"]}]},
    }
    with (
        httpx.Client(timeout=180, follow_redirects=False) as client,
        client.stream(
            "POST",
            "https://generativelanguage.googleapis.com/v1beta/interactions",
            headers={"x-goog-api-key": settings.GEMINI_API_KEY},
            json=payload,
        ) as response,
    ):
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_bytes():
            data.extend(chunk)
            if len(data) > MAX_AUDIO_BYTES * 2:
                raise ValueError("Speech response exceeds the supported size")
    result = json.loads(data)
    audio = [
        part
        for step in result.get("steps", [])
        if step.get("type") == "model_output"
        for part in step.get("content", [])
        if part.get("type") == "audio"
    ]
    if not audio:
        raise ValueError("No audio was returned")
    try:
        content = base64.b64decode(audio[-1]["data"], validate=True)
    except (KeyError, binascii.Error) as exc:
        raise ValueError("Invalid speech response") from exc
    if not content or len(content) > MAX_AUDIO_BYTES:
        raise ValueError("Audio exceeds the supported size")
    try:
        with wave.open(io.BytesIO(content), "rb") as wav:
            duration = wav.getnframes() / wav.getframerate()
            if wav.getnchannels() not in (1, 2) or not 0 < duration <= 600:
                raise ValueError("Unsupported audio duration or channels")
            if (
                len(wav.readframes(wav.getnframes()))
                != wav.getnframes() * wav.getsampwidth() * wav.getnchannels()
            ):
                raise ValueError("Truncated audio response")
    except (wave.Error, EOFError, ZeroDivisionError) as exc:
        raise ValueError("Invalid WAV audio") from exc
    return content, duration
