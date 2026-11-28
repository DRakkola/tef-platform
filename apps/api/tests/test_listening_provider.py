"""Exercise the speech adapter against real HTTP/WAV shapes without paid calls."""

import base64
import io
import json
import wave

import httpx
import pytest

from app.core.config import settings
from app.modules.admin import listening_provider as provider


def audio_bytes():
    stream = io.BytesIO()
    with wave.open(stream, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(b"\0\0" * 24000)
    return stream.getvalue()


def mock_provider(monkeypatch, content):
    real_client = httpx.Client

    def respond(request):
        payload = json.loads(request.content)
        assert payload["input"][0]["content"][0]["text"] == "Le train part à dix heures."
        assert payload["input"][0]["content"][0]["annotations"][0]["style"] == "Calme."
        assert request.headers["x-goog-api-key"] == "test-only-key"
        return httpx.Response(
            200,
            json={
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "audio", "data": base64.b64encode(content).decode()}],
                    }
                ]
            },
        )

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-only-key")
    monkeypatch.setattr(
        provider.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(respond), **kwargs),
    )


def test_speech_request_keeps_instructions_separate_and_measures_real_audio(monkeypatch):
    content = audio_bytes()
    mock_provider(monkeypatch, content)
    result, duration = provider.synthesize_speech(
        {
            "model": "tts-test",
            "transcript": "Le train part à dix heures.",
            "voice": "Kore",
            "style": "Calme.",
        }
    )
    assert result == content and duration == 1.0


@pytest.mark.parametrize(
    "content", [b"not-wav-audio", audio_bytes()[:-5]], ids=["invalid", "truncated"]
)
def test_speech_rejects_invalid_or_truncated_audio(monkeypatch, content):
    mock_provider(monkeypatch, content)
    with pytest.raises(ValueError):
        provider.synthesize_speech(
            {
                "model": "tts-test",
                "transcript": "Le train part à dix heures.",
                "voice": "Kore",
                "style": "Calme.",
            }
        )
