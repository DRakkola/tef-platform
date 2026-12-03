"""Bounded Gemini TTS REST adapter. Neither transcripts nor keys are logged."""

import base64
import binascii
import io
import json
import re
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import batched

import httpx
import structlog

from app.core.config import settings

MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_AUDIO_SECONDS = 600
DIALOGUE_CONCURRENCY = 3
GEMINI_API = "https://generativelanguage.googleapis.com/v1beta"
VOICE_DESIGN_MODELS = {"gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"}
logger = structlog.get_logger("tef-api.listening.provider")


def read_response(response: httpx.Response) -> dict:
    response.raise_for_status()
    data = bytearray()
    for chunk in response.iter_bytes():
        data.extend(chunk)
        if len(data) > MAX_AUDIO_BYTES * 2:
            raise ValueError("Speech response exceeds the supported size")
    return json.loads(data)


def create_voice(client: httpx.Client, model: str, design: dict[str, str]) -> str:
    with client.stream(
        "POST",
        f"{GEMINI_API}/voices",
        timeout=65,
        json={
            "store": True,
            "voice": {
                "model": model,
                "type": "prompted",
                "display_name": "TEF Listening",
                "gender": design["gender"],
                "language_code": design["language_code"],
                "prompted": {"input": design["input"]},
            },
        },
    ) as response:
        voice_id = read_response(response).get("id")
    if not isinstance(voice_id, str) or not re.fullmatch(r"voice_[A-Za-z0-9_-]+", voice_id):
        raise ValueError("Invalid designed voice identifier")
    return voice_id


def generate_audio(client: httpx.Client, request: dict, voice: str, *, timeout: int = 180) -> bytes:
    payload = {
        "model": request["model"],
        "input": [
            {
                "type": "user_input",
                "content": [
                    {
                        "type": "text",
                        "text": request.get("spoken_transcript", request["transcript"]),
                        "annotations": [{"type": "speech_metadata", "style": request["style"]}],
                    }
                ],
            }
        ],
        "response_format": {"type": "audio", "mime_type": "audio/wav"},
        "generation_config": {"speech_config": [{"voice": voice}]},
    }
    with client.stream(
        "POST", f"{GEMINI_API}/interactions", json=payload, timeout=timeout
    ) as response:
        result = read_response(response)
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
    return content


def wav_frames(content: bytes) -> tuple[tuple[int, int, int], bytes, float]:
    try:
        with wave.open(io.BytesIO(content), "rb") as wav:
            channels, width, rate = wav.getnchannels(), wav.getsampwidth(), wav.getframerate()
            duration = wav.getnframes() / wav.getframerate()
            if channels not in (1, 2) or not 0 < duration <= MAX_AUDIO_SECONDS:
                raise ValueError("Unsupported audio duration or channels")
            frames = wav.readframes(wav.getnframes())
            if len(frames) != wav.getnframes() * width * channels:
                raise ValueError("Truncated audio response")
    except (wave.Error, EOFError, ZeroDivisionError) as exc:
        raise ValueError("Invalid WAV audio") from exc
    return (channels, width, rate), frames, duration


def release_voice(client: httpx.Client, voice: str) -> None:
    try:
        client.delete(f"{GEMINI_API}/voices/{voice}", timeout=10).raise_for_status()
    except httpx.HTTPError:
        logger.warning("listening_designed_voice_cleanup_failed")


def synthesize_dialogue(client: httpx.Client, request: dict) -> tuple[bytes, float]:
    model = request["model"]
    buffer = io.BytesIO()
    with ExitStack() as resources:
        voices = {}
        for speaker in request["speakers"]:
            voice = create_voice(client, model, speaker["voice_design"])
            resources.callback(release_voice, client, voice)
            voices[speaker["speaker"]] = (voice, speaker["style"])

        def synthesize_turn(turn: dict) -> bytes:
            voice, style = voices[turn["speaker"]]
            return generate_audio(
                client,
                {"model": model, "transcript": turn["spoken_text"], "style": style},
                voice,
                timeout=60,
            )

        # Gemini accepts custom voices one turn at a time. Keep each voice for
        # the whole conversation and write PCM frames in the original order.
        pool = resources.enter_context(ThreadPoolExecutor(max_workers=DIALOGUE_CONCURRENCY))
        writer = None
        expected_format = None
        duration = 0.0
        for batch in batched(request["turns"], DIALOGUE_CONCURRENCY):
            for content in pool.map(synthesize_turn, batch):
                audio_format, frames, segment_duration = wav_frames(content)
                channels, width, rate = audio_format
                if writer is None:
                    writer = resources.enter_context(wave.open(buffer, "wb"))
                    writer.setnchannels(channels)
                    writer.setsampwidth(width)
                    writer.setframerate(rate)
                    expected_format = audio_format
                elif audio_format != expected_format:
                    raise ValueError("Inconsistent dialogue WAV formats")
                duration += segment_duration
                if duration > MAX_AUDIO_SECONDS or buffer.tell() + len(frames) > MAX_AUDIO_BYTES:
                    raise ValueError("Dialogue audio exceeds the supported limits")
                writer.writeframesraw(frames)
    content = buffer.getvalue()
    if len(content) > MAX_AUDIO_BYTES:
        raise ValueError("Dialogue audio exceeds the supported size")
    return content, duration


def synthesize_speech(request: dict) -> tuple[bytes, float]:
    if not settings.GEMINI_API_KEY:
        raise ValueError("Speech generation is unavailable")
    with (
        httpx.Client(
            timeout=180,
            follow_redirects=False,
            headers={"x-goog-api-key": settings.GEMINI_API_KEY},
        ) as client,
        ExitStack() as resources,
    ):
        if request.get("turns"):
            return synthesize_dialogue(client, request)
        if design := request.get("voice_design"):
            voice = create_voice(client, request["model"], design)
            resources.callback(release_voice, client, voice)
        else:
            voice = request["voice"]
        content = generate_audio(client, request, voice)
    return content, wav_frames(content)[2]
