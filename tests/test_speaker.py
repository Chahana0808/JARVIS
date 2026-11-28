"""Speaker verification: only her voice is acted on (the model itself is replaced by a fake here)."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from jarvis import speaker
from jarvis.speaker import SpeakerCheck, enroll, fbank, similarity


def tone(freq, seconds=2.0, sr=16000):
    t = np.arange(int(seconds * sr)) / sr
    return (0.3 * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def test_filterbanks_have_the_shape_the_model_expects():
    feats = fbank(tone(440, 2.0))
    assert feats.shape == (198, 80) and feats.dtype == np.float32
    assert np.allclose(feats.mean(axis=0), 0, atol=1e-4)                   # mean-normalised over time


def test_a_low_and_a_high_tone_give_different_features():
    low, high = fbank(tone(300)), fbank(tone(3000))
    assert not np.allclose(low, high)


def test_very_short_audio_still_gives_features():
    assert fbank(np.zeros(100, dtype=np.float32)).shape == (1, 80)


class FakeModel:
    """Embeds by a 'voice' signature: the strongest frequency band (stands in for the real model)."""

    def embed(self, wave):
        spec = np.abs(np.fft.rfft(wave[:16000]))[:4000]
        vec = np.add.reduceat(spec, np.arange(0, 4000, 250))
        return vec / (np.linalg.norm(vec) + 1e-9)


def checker(threshold=0.9, min_speech=1.0):
    model = FakeModel()
    voiceprint = model.embed(tone(300))
    return SpeakerCheck(SimpleNamespace(enabled=True, threshold=threshold, min_speech_s=min_speech), model=model, voiceprint=voiceprint)


def test_her_voice_passes_and_another_does_not():
    check = checker()
    assert check.is_her(tone(300)) and check.last_score > 0.9
    assert not check.is_her(tone(2500)) and check.last_score < 0.9


def test_short_sounds_always_pass():
    assert checker().is_her(tone(2500, 0.6))                              # "yes" / "no": too short to judge


def test_without_a_voiceprint_everyone_passes():
    check = SpeakerCheck(SimpleNamespace(enabled=True, threshold="auto", min_speech_s=1.0), model=FakeModel(), voiceprint=None)
    assert not check.ready and check.is_her(tone(2500))


def test_switched_off_everyone_passes():
    check = SpeakerCheck(SimpleNamespace(enabled=False, threshold=0.5, min_speech_s=1.0), model=FakeModel(), voiceprint=FakeModel().embed(tone(300)))
    assert not check.ready and check.is_her(tone(2500))


def test_enrolment_averages_her_clips_and_picks_a_threshold():
    out = enroll(FakeModel(), [tone(300), tone(310), tone(295)])
    assert out["voiceprint"].shape == (16,) and 0.3 <= out["threshold"] <= 0.5 and len(out["self_scores"]) == 3
    assert similarity(out["voiceprint"], FakeModel().embed(tone(300))) > 0.9


def test_auto_threshold_comes_from_her_enrolment(tmp_path, monkeypatch):
    monkeypatch.setattr(speaker, "PRINT_FILE", tmp_path / "vp.npy")
    monkeypatch.setattr(speaker, "INFO_FILE", tmp_path / "vp.json")
    np.save(tmp_path / "vp.npy", FakeModel().embed(tone(300)))
    (tmp_path / "vp.json").write_text(json.dumps({"threshold": 0.37}))
    check = SpeakerCheck(SimpleNamespace(enabled=True, threshold="auto", min_speech_s=1.0), model=FakeModel())
    assert check.ready and check.threshold == 0.37


def test_the_engine_ignores_another_voice_and_says_so(monkeypatch):
    from jarvis.engine import Jarvis
    from jarvis.listen import Recording

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j._speaker = checker()
    assert j._her_voice(Recording(tone(300), 2.0))
    assert not j._her_voice(Recording(tone(2500), 2.0))
    assert any(state == "speaker" and "not your voice" in detail for state, detail in j.events)


def test_the_engine_lets_everyone_through_until_she_enrols():
    from jarvis.engine import Jarvis
    from jarvis.listen import Recording

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    assert j._her_voice(Recording(tone(2500), 2.0))                         # (no voiceprint in tests)
