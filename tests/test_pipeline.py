import numpy as np

from conftest import requires_models
from lis_moi.audio import read_wav
from lis_moi.pipeline import MODE_DIALOGUE, MODE_NARRATOR, Synthesizer, build_utterances
from lis_moi.tts import VoiceRegistry

TEXT = "Il entra dans la pièce.\n— Bonjour, dit-il.\n— Salut ! Ça va ?\nElle sourit."


def test_narrator_mode_uses_one_voice():
    us = build_utterances(TEXT, MODE_NARRATOR, "siwis")
    assert {u.voice_id for u in us} == {"siwis"}
    assert all(TEXT[u.start : u.end] for u in us)


def test_dialogue_mode_assigns_voices():
    us = build_utterances(TEXT, MODE_DIALOGUE, "siwis", {"Personnage 1": "tom", "Personnage 2": "pierre"})
    assert [(u.text, u.voice_id) for u in us] == [
        ("Il entra dans la pièce.", "siwis"),
        ("Bonjour,", "tom"),
        ("dit-il.", "siwis"),
        ("Salut !", "pierre"),
        ("Ça va ?", "pierre"),
        ("Elle sourit.", "siwis"),
    ]


def test_pauses_are_longer_between_speakers():
    us = build_utterances(TEXT, MODE_DIALOGUE, "siwis", {"Personnage 1": "tom", "Personnage 2": "pierre"})
    salut, cava = us[3], us[2]
    assert us[3].pause_after < us[4].pause_after  # "Salut !" -> "Ça va ?" same speaker


@requires_models
def test_every_voice_speaks_french_at_24k():
    reg = VoiceRegistry()
    assert reg.sample_rate == 24000
    assert set(reg.ids()) >= {"siwis", "tom", "pierre", "jessica"}
    for vid in reg.ids():
        a = reg.synthesize(vid, "Bonjour, je lis un texte en français.", speed=1.0)
        assert a.dtype == np.float32
        assert 1.0 < len(a) / 24000 < 6.0, vid
        assert np.abs(a).max() > 0.05, vid


@requires_models
def test_speed_changes_duration():
    reg = VoiceRegistry()
    for vid in ("siwis", "tom"):
        slow = reg.synthesize(vid, "Une phrase assez longue pour mesurer la vitesse de lecture.", 0.7)
        fast = reg.synthesize(vid, "Une phrase assez longue pour mesurer la vitesse de lecture.", 1.5)
        assert len(slow) > 1.5 * len(fast), vid


@requires_models
def test_render_dialogue_sample_to_wav_and_m4a(tmp_path, samples):
    from lis_moi.cleaning import clean_text

    text = clean_text((samples / "dialogue.txt").read_text(encoding="utf-8"))
    us = build_utterances(text, MODE_DIALOGUE, "siwis", {"Personnage 1": "tom", "Personnage 2": "jessica"})
    syn = Synthesizer(VoiceRegistry())
    assert syn.render(us, 1.0, tmp_path / "out.wav")
    audio, sr = read_wav(tmp_path / "out.wav")
    assert sr == 24000 and len(audio) / sr > 20
    assert syn.render(us, 1.0, tmp_path / "out.m4a")  # second run hits the cache
    assert (tmp_path / "out.m4a").stat().st_size > 10_000
    assert not (tmp_path / "out.tmp.wav").exists()
