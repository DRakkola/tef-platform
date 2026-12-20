"""Mix bounded mono takes in the listening worker. No provider calls here."""

import io

import numpy as np
import soundfile as sf

from app.modules.admin.listening_provider import MAX_AUDIO_BYTES, MAX_AUDIO_SECONDS
from app.modules.admin.studio_schema import LEGACY_CUES, Ambience, Line, Script, Speaker

RATE = 24000
MAX_FRAMES = RATE * MAX_AUDIO_SECONDS


def decode(data: bytes, limit: int = MAX_FRAMES) -> np.ndarray:
    if not 0 < len(data) <= MAX_AUDIO_BYTES:
        raise ValueError("Invalid audio size")
    with sf.SoundFile(io.BytesIO(data)) as audio:
        if (
            audio.format not in {"WAV", "MP3", "WAVEX"}
            or audio.channels > 2
            or not 8000 <= audio.samplerate <= 96000
            or audio.frames <= 0
        ):
            raise ValueError("Invalid audio")
        rate = audio.samplerate
        length = round(audio.frames * RATE / rate)
        if length > limit or length < 1:
            raise ValueError("Audio duration limit")
        samples = audio.read(audio.frames, dtype="float32", always_2d=True).mean(axis=1)
    if not len(samples) or not np.isfinite(samples).all():
        raise ValueError("Invalid samples")
    if rate != RATE:
        samples = np.interp(
            np.arange(length) * rate / RATE, np.arange(len(samples)), samples
        ).astype("float32")
    return np.clip(samples, -1, 1)


def encode(samples: np.ndarray) -> bytes:
    out = io.BytesIO()
    # Preserve speech bandwidth for short clips. Bound long recordings to the media limit.
    if len(samples) * 2 + 128 > MAX_AUDIO_BYTES:
        sf.write(out, samples, RATE, format="MP3", compression_level=0.6)
    else:
        sf.write(out, samples, RATE, format="WAV", subtype="PCM_16")
    if out.tell() > MAX_AUDIO_BYTES:
        raise ValueError("Audio file limit")
    return out.getvalue()


def smooth(x: np.ndarray, size: int) -> np.ndarray:
    n = min(size, len(x))
    acc = np.cumsum(np.pad(x, (n // 2, n - n // 2), mode="edge"), dtype="float64")
    return ((acc[n:] - acc[:-n]) / n).astype("float32")


def delay(x: np.ndarray, ms: int) -> np.ndarray:
    shift = ms * RATE // 1000
    result = np.zeros_like(x)
    result[shift:] = x[:-shift]
    return result


def treatment(x: np.ndarray, speaker: Speaker) -> np.ndarray:
    kind = speaker.effect
    if kind == "Studio" or not speaker.intensity:
        return x.copy()
    if kind in {"Écho", "Grande salle"}:
        wet = x.copy()
        taps = (
            [(220, 0.42), (440, 0.19)]
            if kind == "Écho"
            else [
                (29, 0.22),
                (47, 0.19),
                (73, 0.16),
                (109, 0.13),
                (167, 0.11),
                (231, 0.08),
                (283, 0.05),
            ]
        )
        for ms, gain in taps:
            wet += delay(x, ms) * gain
    else:
        # High-pass window, low-pass window, soft saturation gain.
        hp, lp, drive = {
            "Téléphone": (38, 6, 2.4),
            "Smartphone": (72, 2, 1.4),
            "Radio": (100, 3, 3.2),
            "Haut-parleur": (40, 5, 3.5),
            "Interphone": (24, 7, 5.0),
            "Message vocal": (50, 4, 2.0),
            "Visioconférence": (54, 5, 1.8),
        }[kind]
        wet = np.tanh(smooth(x - smooth(x, hp), lp) * drive) / drive
        if kind in {"Interphone", "Haut-parleur"}:
            wet += 0.35 * delay(wet, 13 if kind == "Interphone" else 76)
        if kind == "Visioconférence":
            wet = np.round(wet * 96) / 96
        wet *= min(3, np.std(x) / max(np.std(wet), 0.0001))
    return x + (wet - x) * (speaker.intensity / 100)


def bed(source: np.ndarray) -> np.ndarray:
    x = source - source.mean()
    fade = min(len(x) // 4, RATE // 8)
    if fade:
        a = np.linspace(0, 1, fade)
        x[:fade] = x[-fade:] * (1 - a) + x[:fade] * a
        x = x[:-fade]
    return x * (0.09 / max(np.std(x), 0.001))


def layer(
    out: np.ndarray,
    speech: np.ndarray,
    background: np.ndarray,
    mix: Ambience,
    offset: int = 0,
    fade: bool = False,
) -> None:
    if mix.volume == 0:
        return
    level = mix.volume / 100
    if mix.duck:
        envelope = smooth(np.abs(speech), RATE // 15)
        gains = level * (1 - 0.65 * smooth(np.clip(envelope * 65, 0, 1), RATE // 8))
    else:
        gains = np.full(len(out), level, dtype="float32")
    if fade:
        n = min(RATE // 25, len(out) // 2)
        if n:
            gains[:n] *= np.linspace(0, 1, n)
            gains[-n:] *= np.linspace(1, 0, n)
    for start in range(0, len(out), RATE * 10):
        end = min(start + RATE * 10, len(out))
        out[start:end] += (
            background[(np.arange(start, end) + offset) % len(background)] * gains[start:end]
        )


def mix_audio(
    script: Script, takes: list[np.ndarray], sounds: dict[str, np.ndarray]
) -> tuple[bytes, float, list[float]]:
    frames = sum(map(len, takes))
    if frames > MAX_FRAMES or frames < 1:
        raise ValueError("Audio duration limit")
    voice = np.concatenate(takes)
    mix = np.empty_like(voice)
    pos = 0
    for line, clip in zip(script.lines, takes, strict=True):
        person = script.speaker(line)
        block = mix[pos : pos + len(clip)]
        block[:] = treatment(clip, person)
        env = person.ambience
        if env.source != "none":
            layer(block, clip, sounds[str(env.source)], env, pos, True)
        pos += len(clip)
    env = script.ambience
    if env.source != "none":
        layer(mix, voice, sounds[str(env.source)], env)
    mix /= max(1, float(np.max(np.abs(mix))) / 0.97)
    peaks = [float(np.max(np.abs(x))) for x in np.array_split(mix, min(150, frames))]
    return encode(mix), frames / RATE, peaks


def turn_timing(clip: np.ndarray, line: Line) -> dict:
    """Estimate onsets along voiced frames so leading silence and pauses don't advance words."""
    hop = RATE // 100
    energy = np.maximum.reduceat(np.abs(clip), np.arange(0, len(clip), hop))
    voiced = np.flatnonzero(energy > max(0.002, np.percentile(energy, 90) * 0.06))
    if not len(voiced):
        voiced = np.arange(len(energy))
    offsets = []
    total = 0
    cues = {c.pos: LEGACY_CUES.get(c.label, c.label) for c in line.cues}
    for index, word in enumerate(line.text.split()):
        cue = cues.get(index, "")
        if cue and "pause>" not in cue:
            total += 4 if cue.startswith("<") else len(cue)
        offsets.append(total)
        total += max(1, sum(ch.isalnum() for ch in word)) ** 0.7
    starts = [round(int(voiced[int(pos / total * len(voiced))]) * hop / RATE, 3) for pos in offsets]
    return {
        "turn_id": line.turn_id,
        "text": line.text,
        "duration": len(clip) / RATE,
        "starts": starts,
    }
