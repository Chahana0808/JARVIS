"""Speaking rhythm (Phase 7): each sentence's own silence is trimmed and a natural pause is added after it."""
import random
from types import SimpleNamespace

import numpy as np
import pytest

from jarvis.speak import PAUSES, VOICE_RATE, pause_after, trim_silence


def speech(lead=0.4, body=0.5, tail=0.6):
    return np.concatenate([np.zeros(int(lead * VOICE_RATE)), np.full(int(body * VOICE_RATE), .3), np.zeros(int(tail * VOICE_RATE))]).astype(np.float32)


def test_the_quiet_at_both_ends_is_trimmed_but_no_sound_is_lost():
    out = trim_silence(speech())
    assert abs(len(out) / VOICE_RATE - (0.5 + 2 * 0.05)) < 0.01
    assert np.count_nonzero(out) == int(0.5 * VOICE_RATE)


def test_silence_alone_trims_to_nothing():
    assert len(trim_silence(np.zeros(9000, np.float32))) == 0


@pytest.mark.parametrize("sentence, mark", [("It is late.", "."), ("Shall I send it?", "?"), ("Done!", "!"), ("Here is the plan:", ":"),
                                            ("No full stop", "")])
def test_the_pause_suits_how_the_sentence_ends(sentence, mark):
    seconds = len(pause_after(sentence, rng=random.Random(1))) / VOICE_RATE
    assert PAUSES[mark] * 0.87 <= seconds <= PAUSES[mark] * 1.13


def test_a_question_breathes_longer_than_a_statement():
    assert PAUSES["?"] > PAUSES["."] and PAUSES["passage"] > PAUSES["?"]


def test_the_voice_shapes_each_sentence_and_can_be_switched_off():
    from jarvis.speak import Voice

    voice = object.__new__(Voice)
    voice.cfg = SimpleNamespace(rhythm=True, pause_scale=1.0)
    shaped = voice.shaped(speech(), "Hello there.")
    assert 0.5 + 0.1 + PAUSES["."] * 0.87 <= len(shaped) / VOICE_RATE <= 0.5 + 0.1 + PAUSES["."] * 1.13
    voice.cfg = SimpleNamespace(rhythm=False)
    assert len(voice.shaped(speech(), "Hello there.")) == len(speech())
