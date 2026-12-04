"""Exercise the speech adapter against real HTTP/WAV shapes without paid calls."""

import base64
import io
import json
import time
import wave

import httpx
import pytest

from app.core.config import settings
from app.modules.admin import listening_provider as provider


def audio_bytes(sample=b"\0\0"):
    stream = io.BytesIO()
    with wave.open(stream, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(sample * 24000)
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

    def design(client, model, voice, *, deadline):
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


@pytest.mark.parametrize(
    ("headers", "details", "expected_wait"),
    [
        ({"Retry-After": "12"}, [], 12),
        ({}, [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "9.5s"}], 9.5),
        ({}, [], 4),
    ],
)
def test_dialogue_retries_only_the_rate_limited_turn(monkeypatch, headers, details, expected_wait):
    calls = []
    waits = []
    real_client = httpx.Client

    def respond(request):
        if request.method == "DELETE":
            calls.append(request.url.path.rsplit("/", 1)[-1])
            return httpx.Response(200)
        payload = json.loads(request.content)
        if request.url.path == "/v1beta/voices":
            voice = payload["voice"]["prompted"]["input"]
            calls.append(voice)
            return httpx.Response(200, json={"id": voice})
        text = payload["input"][0]["content"][0]["text"]
        calls.append(text)
        if text == "2" and calls.count("2") == 1:
            return httpx.Response(429, headers=headers, json={"error": {"details": details}})
        return httpx.Response(
            200,
            json={
                "steps": [
                    {
                        "type": "model_output",
                        "content": [
                            {
                                "type": "audio",
                                "data": base64.b64encode(audio_bytes(text.encode() * 2)).decode(),
                            }
                        ],
                    }
                ]
            },
        )

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-only-key")
    monkeypatch.setattr(provider.time, "sleep", waits.append)
    monkeypatch.setattr(provider.secrets, "randbelow", lambda _: 0)
    monkeypatch.setattr(
        provider.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(respond), **kwargs),
    )
    content, duration = provider.synthesize_speech(
        {
            "model": "tts-test",
            "speakers": [
                {
                    "speaker": speaker,
                    "style": "Calme.",
                    "voice_design": {
                        "input": f"voice_{speaker}",
                        "gender": "female",
                        "language_code": "fr-FR",
                    },
                }
                for speaker in ("A", "B")
            ],
            "turns": [
                {"speaker": speaker, "spoken_text": text}
                for speaker, text in [("A", "1"), ("B", "2"), ("A", "3")]
            ],
        }
    )
    assert waits == [expected_wait]
    assert calls == ["voice_A", "voice_B", "1", "2", "2", "3", "voice_B", "voice_A"]
    assert duration == 3.0
    with wave.open(io.BytesIO(content), "rb") as audio:
        assert audio.readframes(audio.getnframes()) == b"1" * 48000 + b"2" * 48000 + b"3" * 48000


@pytest.mark.parametrize(
    ("headers", "time_budget", "expected_waits"),
    [({}, 300, [4, 8, 16, 32]), ({"Retry-After": "120"}, 300, []), ({}, 1, [])],
)
def test_persistent_rate_limit_stops_with_a_bounded_retry_budget(
    monkeypatch, headers, time_budget, expected_waits
):
    calls = []
    waits = []

    def respond(request):
        calls.append(request.url.path)
        return httpx.Response(429, headers=headers)

    monkeypatch.setattr(provider.time, "sleep", waits.append)
    monkeypatch.setattr(provider.secrets, "randbelow", lambda _: 0)
    with (
        httpx.Client(transport=httpx.MockTransport(respond)) as client,
        pytest.raises(httpx.HTTPStatusError) as exc,
    ):
        provider.post_speech_request(
            client, "voices", {}, timeout=65, deadline=time.monotonic() + time_budget
        )
    assert exc.value.response.status_code == 429
    assert waits == expected_waits
    assert calls == ["/v1beta/voices"] * (len(waits) + 1)


@pytest.mark.parametrize(
    "mime, expected_mime, spoken_text",
    [
        ("audio/wav", "audio/wav", "  Bonjour, le train arrive.  "),
        ("audio/mpeg", "audio/mp3", "Le train arrive."),
        ("audio/wav", "audio/wav", "[inaudible]"),
    ],
)
def test_transcription_uses_private_inline_audio_and_requires_a_result(
    monkeypatch, mime, expected_mime, spoken_text
):
    from app.core.exceptions import AppException
    from app.modules.admin import listening_transcription

    real_client = httpx.Client
    frame = bytes.fromhex("fffb9064") + bytes(413)
    content = audio_bytes() if mime == "audio/wav" else frame * 50
    extension = ".wav" if mime == "audio/wav" else ".mp3"
    actual_mime, actual_extension, duration = listening_transcription.inspect_audio(
        content, mime, f"source{extension}"
    )
    assert (actual_mime, actual_extension) == (mime, extension)
    assert duration >= 1

    def respond(request):
        assert request.url.path == "/v1beta/interactions"
        assert request.headers["x-goog-api-key"] == "fixture-key"
        payload = json.loads(request.content)
        assert payload["model"] == "gemini-3.8-flash"
        assert payload["store"] is False
        assert payload["input"][1]["mime_type"] == expected_mime
        assert base64.b64decode(payload["input"][1]["data"]) == content
        return httpx.Response(
            200,
            json={
                "status": "completed",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "text", "text": spoken_text}],
                    }
                ],
            },
        )

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fixture-key")
    monkeypatch.setattr(
        listening_transcription.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(respond), **kwargs),
    )
    if spoken_text == "[inaudible]":
        with pytest.raises(AppException) as rejected:
            listening_transcription.transcribe_audio(content, mime, "gemini-3.8-flash")
        assert rejected.value.code == "INVALID_TRANSCRIPTION_RESULT"
    else:
        assert (
            listening_transcription.transcribe_audio(content, mime, "gemini-3.8-flash")
            == spoken_text.strip()
        )
