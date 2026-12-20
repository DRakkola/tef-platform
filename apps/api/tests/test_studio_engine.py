import base64
import uuid
from unittest.mock import Mock

import numpy as np
import pytest

from app.modules.admin import listening_provider as provider
from app.modules.admin import studio_mix as mix
from app.modules.admin.studio_engine import StudioRender, tag_text
from app.modules.admin.studio_schema import (
    ASSETS,
    VOICES,
    Ambience,
    Cue,
    Design,
    Line,
    Render,
    Script,
    Speaker,
)
from tests.conftest import MockStorageService
from tests.test_listening_authoring import ROOT, wav_bytes


def dialogue():
    return Script(
        lines=[
            Line(turn_id="A", speaker="Sophie", text="Bonjour monsieur."),
            Line(turn_id="B", speaker="Thomas", text="Bonjour madame."),
        ],
        cast=[Speaker(name=name, voice=key) for name, key in zip(["Sophie", "Thomas"], VOICES)],
    )


def test_word_timing_skips_leading_silence_and_the_pause_between_words():
    clip = np.zeros(mix.RATE * 4, dtype="float32")
    clip[mix.RATE : mix.RATE * 2] = 0.25
    clip[mix.RATE * 3 :] = 0.25
    line = Line(turn_id="A", speaker="Ana", text="oui oui")
    assert mix.turn_timing(clip, line)["starts"] == [1, 3]


def test_single_english_vocal_cue_at_each_boundary():
    line = Line(
        turn_id="A",
        speaker="Ana",
        text="On recommence.",
        cues=[Cue(pos=0, label="Soupir"), Cue(pos=0, label="<heavy breath>", manual=True)],
    )
    assert line.spoken(True) == "<heavy breath> On recommence."
    assert line.spoken() == "On recommence."


def test_all_presets_and_ambience():
    s = dialogue()
    voice = s.cast[0]
    x = mix.decode((ASSETS / (voice.voice + ".mp3")).read_bytes())
    for effect in Speaker.model_fields["effect"].annotation.__args__:
        voice.effect = effect
        voice.intensity = 0
        assert np.array_equal(mix.treatment(x, voice), x)
        voice.intensity = 100
        processed = mix.treatment(x, voice)
        assert np.isfinite(processed).all()
        assert np.array_equal(processed, x) == (effect == "Studio")
    bg = {
        k: mix.bed(mix.decode((ASSETS / (k + ".mp3")).read_bytes()))
        for k in ("cafe", "street", "keyboard")
    }
    voice.ambience = Ambience(source="keyboard", volume=60)
    silence = np.zeros(mix.RATE, dtype="float32")
    data, duration, peaks = mix.mix_audio(s, [silence, silence], bg)
    result = mix.decode(data)
    assert duration == 2 and len(peaks) == 150
    assert np.any(result[: mix.RATE]) and not np.any(result[mix.RATE :])
    s.ambience = Ambience(source="street")
    data, _, _ = mix.mix_audio(s, [silence, silence], bg)
    assert np.any(mix.decode(data)[mix.RATE :])
    fixed = silence.copy()
    ducked = silence.copy()
    for out, duck in [(fixed, False), (ducked, True)]:
        mix.layer(out, silence + 0.1, bg["street"], Ambience(source="street", duck=duck))
    assert np.std(ducked) < np.std(fixed) * 0.5


def test_tag_suggestions_preserve_manual_edits(monkeypatch):
    script = dialogue()
    l = script.lines[0]
    l.cues = [Cue(label="Soupir", manual=True, pos=0)]
    l.removed = [Cue(label="Euh…", pos=1)]
    fake = Mock(
        return_value={
            "steps": [
                {
                    "type": "model_output",
                    "content": [
                        {
                            "type": "text",
                            "text": '{"A":[{"label":"<giggle>","pos":1},{"label":"<short pause>","pos":0}],"B":[{"label":"<laugh>","pos":1}]}',
                        }
                    ],
                }
            ]
        }
    )
    monkeypatch.setattr(provider, "post_speech_request", fake)
    for mode in ("tags", "reset"):
        tag_text(Mock(), script, Render(mode=mode, turn_ids=["A"], version=1, revision=0), 120)
        assert not script.lines[1].cues
        if mode == "tags":
            assert l.spoken(True) == "<sigh> Bonjour monsieur."
        else:
            assert l.spoken(True) == "<short pause> Bonjour <giggle> monsieur."
            assert l.spoken() == "Bonjour monsieur."
            assert not l.removed


def test_voice_design_is_not_assigned_without_approval(monkeypatch):
    fake = Mock(
        return_value={
            "id": "voice_test",
            "sample_audio": {"data": base64.b64encode(wav_bytes()).decode()},
        }
    )
    monkeypatch.setattr(provider, "post_speech_request", fake)
    s = dialogue()
    base = s.cast[0].voice
    action = Render(mode="design", version=1, revision=0, design=Design(base=base))
    engine = StudioRender(MockStorageService(), {}, s, action, "model", {})
    engine.render(Mock())
    assert fake.call_args.args[2]["voice"]["prompted"]["base_voice"] == base
    assert s.cast[0].voice == base
    assert next(iter(engine.resources["voices"].values()))["provider"] == "voice_test"


@pytest.mark.asyncio
async def test_studio_authorization_and_catalogue(client, student_auth_headers, admin_auth_headers):
    for url in [ROOT + "/studio/voices", ROOT + "/studio/" + str(uuid.uuid4())]:
        assert (await client.get(url, headers=student_auth_headers)).status_code == 403
    result = await client.get(ROOT + "/studio/voices?featured=true", headers=admin_auth_headers)
    assert result.status_code == 200
    assert all(v["sample"] for v in result.json()["items"])
    assert result.json()["total"] >= 3
    assert (
        await client.get(ROOT + "/studio/samples/not-a-file", headers=admin_auth_headers)
    ).status_code == 404
