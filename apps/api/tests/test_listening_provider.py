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


@pytest.mark.parametrize("synthesis_status", [200, 503])
def test_designed_voice_is_used_and_released(monkeypatch, synthesis_status):
    real_client = httpx.Client
    calls = []
    content = audio_bytes()

    def respond(request):
        calls.append((request.method, request.url.path))
        assert request.headers["x-goog-api-key"] == "test-only-key"
        if request.url.path == "/v1beta/voices":
            assert json.loads(request.content)["voice"] == {
                "model": "gemini-3.8-flash-tts",
                "type": "prompted",
                "display_name": "TEF Listening",
                "gender": "female",
                "language_code": "fr-FR",
                "prompted": {"input": "Une voix âgée et québécoise."},
            }
            return httpx.Response(200, json={"id": "voice_test"})
        if request.method == "DELETE":
            return httpx.Response(200, json={})
        payload = json.loads(request.content)
        assert payload["generation_config"]["speech_config"] == [{"voice": "voice_test"}]
        assert payload["input"][0]["content"][0] == {
            "type": "text",
            "text": "Eh bien, le train part à dix heures.",
            "annotations": [{"type": "speech_metadata", "style": "Sarcastique, très rapide."}],
        }
        return httpx.Response(
            synthesis_status,
            json={
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "audio", "data": base64.b64encode(content).decode()}],
                    }
                ],
            },
        )

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-only-key")
    monkeypatch.setattr(
        provider.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(respond), **kwargs),
    )
    request = {
        "model": "gemini-3.8-flash-tts",
        "transcript": "Le train part à dix heures.",
        "spoken_transcript": "Eh bien, le train part à dix heures.",
        "style": "Sarcastique, très rapide.",
        "voice_design": {
            "gender": "female",
            "language_code": "fr-FR",
            "input": "Une voix âgée et québécoise.",
        },
    }
    if synthesis_status == 200:
        assert provider.synthesize_speech(request) == (content, 1.0)
    else:
        with pytest.raises(httpx.HTTPStatusError):
            provider.synthesize_speech(request)
    assert calls == [
        ("POST", "/v1beta/voices"),
        ("POST", "/v1beta/interactions"),
        ("DELETE", "/v1beta/voices/voice_test"),
    ]


def test_dialogue_keeps_a_voice_per_speaker_and_merges_wav_in_turn_order(monkeypatch):
    voices = []
    released = []
    calls = {}

    def design(client, model, voice):
        voices.append(voice["input"])
        return voice["input"]

    def synthesize(client, request, voice, **kwargs):
        line = request["transcript"]
        calls[line] = (voice, request["style"])
        result = io.BytesIO()
        with wave.open(result, "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(24_000)
            audio.writeframes(line.encode() * 2)
        return result.getvalue()

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-only-key")
    monkeypatch.setattr(provider, "create_voice", design)
    monkeypatch.setattr(provider, "generate_audio", synthesize)
    monkeypatch.setattr(provider, "release_voice", lambda client, voice: released.append(voice))
    content, duration = provider.synthesize_speech(
        {
            "model": "tts-test",
            "speakers": [
                {
                    "speaker": speaker,
                    "style": speaker,
                    "voice_design": {"input": f"voice_{speaker}"},
                }
                for speaker in ["A", "B", "C"]
            ],
            "turns": [
                {"speaker": speaker, "spoken_text": text}
                for speaker, text in [("A", "1"), ("B", "2"), ("C", "3"), ("A", "4")]
            ],
        }
    )
    assert calls == {
        "1": ("voice_A", "A"),
        "2": ("voice_B", "B"),
        "3": ("voice_C", "C"),
        "4": ("voice_A", "A"),
    }
    assert voices == ["voice_A", "voice_B", "voice_C"]
    assert released == ["voice_C", "voice_B", "voice_A"]
    with wave.open(io.BytesIO(content), "rb") as audio:
        assert audio.readframes(audio.getnframes()) == b"11223344"
        assert duration == pytest.approx(audio.getnframes() / audio.getframerate())
