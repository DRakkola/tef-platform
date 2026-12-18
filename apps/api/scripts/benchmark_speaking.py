"""Opt-in Gemini benchmark. Use synthetic 16 kHz mono French WAV only."""

import asyncio
import base64
import json
import sys
import time
import wave
from pathlib import Path

import httpx
import websockets

from app.core.config import settings
from app.modules.costs import meter
from app.workers.model_registry import register_domain_models


async def measure(path: Path):
    register_domain_models()
    meter.identify("admin", None)
    with wave.open(str(path)) as f:
        assert (f.getframerate(), f.getnchannels(), f.getsampwidth()) == (16000, 1, 2)
        pcm = f.readframes(f.getnframes())
    headers = {"x-goog-api-key": settings.GEMINI_API_KEY}

    async def live(stt):
        setup = {
            "model": "models/" + settings.SPEAKING_STT_MODEL
            if stt
            else "models/" + settings.GEMINI_LIVE_MODEL.removeprefix("models/"),
            "generationConfig": {"responseModalities": ["TEXT" if stt else "AUDIO"]},
        }
        if stt:
            setup["inputAudioTranscription"] = {"languageCodes": ["fr-FR"], "mode": "VERBATIM"}
        else:
            setup.update(
                systemInstruction={
                    "parts": [
                        {
                            "text": "Tu es secrétaire, aimable mais pressée. Réponds en français. Il reste trois places demain à 14 heures. Réponds en une phrase."
                        }
                    ]
                },
                outputAudioTranscription={},
                inputAudioTranscription={},
            )
        url = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
        async with (
            meter.measure(setup["model"], "oral_benchmark") as usage,
            websockets.connect(url, additional_headers=headers) as ws,
        ):
            await ws.send(json.dumps({"setup": setup}))
            assert "setupComplete" in json.loads(await ws.recv())

            async def send():
                raw = pcm + bytes(64000)
                for i in range(0, len(raw), 1600):
                    await ws.send(
                        json.dumps(
                            {
                                "realtimeInput": {
                                    "audio": {
                                        "mimeType": "audio/pcm;rate=16000",
                                        "data": base64.b64encode(raw[i : i + 1600]).decode(),
                                    }
                                }
                            }
                        )
                    )
                    await asyncio.sleep(0.05)

            start = time.monotonic()
            sender = asyncio.create_task(send())
            first = True
            try:
                while time.monotonic() - start < len(pcm) / 32000 + 5:
                    try:
                        event = json.loads(await asyncio.wait_for(ws.recv(), 3))
                    except TimeoutError:
                        if sender.done():
                            break
                        continue
                    if "usageMetadata" in event:
                        usage["usageMetadata"] = event["usageMetadata"]
                    c = event.get("serverContent", {})
                    if c.get("modelTurn") and first:
                        print(
                            "Live first audio vs end of file",
                            round(time.monotonic() - start - len(pcm) / 32000, 2),
                        )
                        first = False
                    for k in ("inputTranscription", "outputTranscription"):
                        if k in c:
                            print("STT" if stt else "Live", k, c[k].get("text"))
            finally:
                sender.cancel()
                await asyncio.gather(sender, return_exceptions=True)

    async def rest(stt):
        req = (
            {
                "model": settings.SPEAKING_BATCH_MODEL,
                "input": [
                    {
                        "type": "audio",
                        "mime_type": "audio/wav",
                        "data": base64.b64encode(path.read_bytes()).decode(),
                    }
                ],
            }
            if stt
            else {
                "model": settings.GEMINI_TTS_MODEL,
                "input": [
                    {
                        "type": "user_input",
                        "content": [
                            {
                                "type": "text",
                                "text": "Oui, <short pause> il nous reste trois places demain à quatorze heures.",
                                "annotations": [
                                    {"type": "speech_metadata", "style": "Aimable mais pressée"}
                                ],
                            }
                        ],
                    }
                ],
                "response_format": {"type": "audio", "mime_type": "audio/wav"},
                "generation_config": {"speech_config": [{"voice": "Aoede"}]},
            }
        )
        req["store"] = False
        if not stt:
            req["stream"] = True
        async with httpx.AsyncClient(timeout=30) as client:
            start = time.monotonic()
            async with (
                meter.measure(req["model"], "oral_benchmark") as usage,
                client.stream(
                    "POST",
                    "https://generativelanguage.googleapis.com/v1beta/interactions",
                    headers=headers,
                    json=req,
                ) as resp,
            ):
                if resp.status_code != 200:
                    print(req["model"], resp.status_code)
                    return
                if stt:
                    result = json.loads(await resp.aread())
                    usage.update(result)
                    print("Batch", result.get("status"))
                else:
                    async for line in resp.aiter_lines():
                        if line.startswith("data: {"):
                            event = json.loads(line[6:])
                            usage["usage"] = event.get("usage") or event.get("interaction", {}).get(
                                "usage"
                            )
                        if len(line) > 900:
                            print("TTS first audio", round(time.monotonic() - start, 2))
                            break

    for result in await asyncio.gather(
        live(True), live(False), rest(True), rest(False), return_exceptions=True
    ):
        if isinstance(result, Exception):
            print(type(result).__name__)


if __name__ == "__main__":
    asyncio.run(measure(Path(sys.argv[1])))
