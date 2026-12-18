"""Bounded Gemini TTS REST adapter. Neither transcripts nor keys are logged."""

import base64
import binascii
import datetime
import io
import json
import re
import secrets
import time
import wave
from contextlib import ExitStack
from email.utils import parsedate_to_datetime

import httpx
import structlog

from app.core.config import settings
from app.modules.costs import meter

MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_AUDIO_SECONDS = 600
SYNTHESIS_TIMEOUT_SECONDS = (
    600  # Leave time for voice cleanup and persistence before Celery stops the job.
)
RATE_LIMIT_BACKOFF_SECONDS = (4, 8, 16, 32)
MAX_RATE_LIMIT_DELAY_SECONDS = 60
GEMINI_API = "https://generativelanguage.googleapis.com/v1beta"
VOICE_DESIGN_MODELS = {"gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"}
logger = structlog.get_logger("tef-api.listening.provider")


def read_json(response: httpx.Response, max_bytes: int) -> dict:
    data = bytearray()
    for chunk in response.iter_bytes():
        data.extend(chunk)
        if len(data) > max_bytes:
            raise ValueError("Gemini response exceeds the supported size")
    return json.loads(data)


def rate_limit_delay(response: httpx.Response) -> float:
    retry_after = response.headers.get("Retry-After", "").strip()
    if retry_after.isascii() and retry_after.isdecimal():
        return float(retry_after)
    if retry_after:
        try:
            retry_at = parsedate_to_datetime(retry_after)
        except ValueError, OverflowError:
            retry_at = None
        if retry_at is not None:
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=datetime.UTC)
            return max(0.0, (retry_at - datetime.datetime.now(datetime.UTC)).total_seconds())

    try:
        details = read_json(response, 16_384)["error"]["details"]
    except ValueError, KeyError, TypeError, httpx.RequestError:
        return 0.0
    if not isinstance(details, list):
        return 0.0
    for detail in details:
        if (
            isinstance(detail, dict)
            and detail.get("@type") == "type.googleapis.com/google.rpc.RetryInfo"
        ):
            duration = detail.get("retryDelay")
            if isinstance(duration, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]{1,9})?s", duration):
                return float(duration[:-1])
    return 0.0


def post_speech_request(
    client: httpx.Client,
    path: str,
    payload: dict,
    *,
    timeout: int,
    deadline: float,
    max_bytes: int = MAX_AUDIO_BYTES * 2,
) -> dict:
    for backoff in (*RATE_LIMIT_BACKOFF_SECONDS, None):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Gemini speech generation exceeded its time budget")
        loop = meter.worker_loop.get()
        row = None
        if loop:
            model = payload.get("model") or payload["voice"]["model"]
            feature = (
                "voice_design"
                if path == "voices"
                else "listening"
                if "response_format" in payload
                else "listening_transcription"
            )
            row = meter.sync_bridge(loop, meter.begin(model, feature))
        started = time.monotonic()
        with client.stream(
            "POST", f"{GEMINI_API}/{path}", timeout=min(timeout, remaining), json=payload
        ) as response:
            if row and response.status_code >= 400:
                meter.sync_bridge(loop, meter.finish(row, started, {}, "failed"))
            if response.status_code != 429 or backoff is None:
                response.raise_for_status()
                result = read_json(response, max_bytes)
                if row:
                    meter.sync_bridge(loop, meter.finish(row, started, result))
                return result
            delay = max(backoff, rate_limit_delay(response))
            if delay > MAX_RATE_LIMIT_DELAY_SECONDS:
                response.raise_for_status()
            delay = min(delay + secrets.randbelow(1000) / 1000, MAX_RATE_LIMIT_DELAY_SECONDS)
            if delay >= deadline - time.monotonic():
                response.raise_for_status()
        # Release the connection while Gemini's rate limit window clears.
        time.sleep(delay)
    raise AssertionError("Unreachable speech retry state")


def create_voice(
    client: httpx.Client, model: str, design: dict[str, str], *, deadline: float
) -> str:
    voice_id = post_speech_request(
        client,
        "voices",
        {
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
        timeout=65,
        deadline=deadline,
    ).get("id")
    if not isinstance(voice_id, str) or not re.fullmatch(r"voice_[A-Za-z0-9_-]+", voice_id):
        raise ValueError("Invalid designed voice identifier")
    return voice_id


def generate_audio(
    client: httpx.Client, request: dict, voice: str, *, deadline: float, timeout: int = 180
) -> bytes:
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
    result = post_speech_request(
        client, "interactions", payload, timeout=timeout, deadline=deadline
    )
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


def synthesize_dialogue(
    client: httpx.Client, request: dict, *, deadline: float
) -> tuple[bytes, float]:
    model = request["model"]
    buffer = io.BytesIO()
    with ExitStack() as resources:
        voices = {}
        for speaker in request["speakers"]:
            voice = create_voice(client, model, speaker["voice_design"], deadline=deadline)
            resources.callback(release_voice, client, voice)
            voices[speaker["speaker"]] = (voice, speaker["style"])

        # Send one turn at a time so a dialogue does not burst against Gemini's quota.
        writer = None
        expected_format = None
        duration = 0.0
        for turn in request["turns"]:
            voice, style = voices[turn["speaker"]]
            audio = generate_audio(
                client,
                {"model": model, "transcript": turn["spoken_text"], "style": style},
                voice,
                deadline=deadline,
                timeout=60,
            )
            audio_format, frames, segment_duration = wav_frames(audio)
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
    deadline = time.monotonic() + SYNTHESIS_TIMEOUT_SECONDS
    with (
        httpx.Client(
            timeout=180,
            follow_redirects=False,
            headers={"x-goog-api-key": settings.GEMINI_API_KEY},
        ) as client,
        ExitStack() as resources,
    ):
        if request.get("turns"):
            return synthesize_dialogue(client, request, deadline=deadline)
        if design := request.get("voice_design"):
            voice = create_voice(client, request["model"], design, deadline=deadline)
            resources.callback(release_voice, client, voice)
        else:
            voice = request["voice"]
        content = generate_audio(client, request, voice, deadline=deadline)
    return content, wav_frames(content)[2]
