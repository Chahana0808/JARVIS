"""Saying "stop" while JARVIS talks: the words, the echo filter, the listener, and the player."""
import threading
import time

import numpy as np
import pytest

from jarvis.interrupt import BargeIn, is_echo, is_stop
from jarvis.settings import FRAME


@pytest.mark.parametrize("said", [
    "stop", "Stop.", "Stop!", "Jarvis, stop", "okay stop", "stop it", "stop talking", "enough", "that's enough",
    "be quiet", "shut up", "quiet", "hold on", "wait", "wait wait", "pause", "never mind", "Hey Jarvis stop",
])
def test_these_mean_stop(said):
    assert is_stop(said)


@pytest.mark.parametrize("said", [
    "", "open spotify", "what's the weather", "tell me more about this", "so then the market stopped rising yesterday evening",
    "bus stop is near the station", "I can't wait to see it", "weight", "stopwatch please",
])
def test_these_do_not(said):
    assert not is_stop(said)


def test_his_own_words_coming_back_are_not_a_stop():
    spoken = ["Markets are down today and traders say the rally may stop here.", "Nifty is at 25,144."]
    assert is_echo("traders say the rally may stop here", spoken)          # his own sentence, picked up by the microphone
    assert not is_echo("stop", spoken)                                     # one word is judged by loudness, not by this
    assert not is_echo("okay jarvis stop now", spoken)


# ------------------------------------------------------------------ the listener, with a pretend microphone
class PretendMic:
    """Hands out 80 ms frames: quiet room, then a loud 'voice' (ones the fake detector calls speech)."""

    def __init__(self, plan):
        self.plan = list(plan)                    # per frame: 'q' quiet, 'e' his echo (loud, but not you), 'v' your voice
        self.pos = 0
        self.rng = np.random.default_rng(1)

    def read(self, timeout=0.0):
        if self.pos >= len(self.plan):
            time.sleep(0.01)
            return None
        kind = self.plan[self.pos]
        self.pos += 1
        amp = {"q": 30, "e": 2500, "v": 6000}[kind]
        return (self.rng.normal(0, amp, FRAME)).astype(np.int16)


class PretendVad:
    def __init__(self, mic):
        self.mic = mic

    def reset_states(self):
        pass

    def predict(self, frame, frame_size=None):
        return 0.9 if self.mic.plan[self.mic.pos - 1] in ("e", "v") else 0.05


def listener(plan, heard_text, out=0.0, recent=()):
    mic = PretendMic(plan)
    stops = []
    transcribed = []

    def transcribe(audio):
        transcribed.append(len(audio))
        return heard_text

    barge = BargeIn(mic, PretendVad(mic), transcribe, stops.append, lambda: list(recent), lambda: out)
    barge.start()
    end = time.time() + 3
    while time.time() < end and mic.pos < len(plan) and not barge.fired:
        time.sleep(0.02)
    time.sleep(0.3)
    barge.stop()
    return barge, stops, transcribed


def test_your_voice_saying_stop_stops_him():
    barge, stops, _ = listener(list("qqqq") + list("vvvv") + list("qqqqqq"), "Stop.")
    assert stops == ["Stop."] and barge.fired


def test_a_quiet_room_does_nothing():
    barge, stops, transcribed = listener(list("q" * 30), "Stop.")
    assert not stops and transcribed == []


def test_other_speech_is_heard_but_does_not_stop_him():
    barge, stops, transcribed = listener(list("qqq") + list("vvvv") + list("qqqqqq"), "open spotify")
    assert not stops and len(transcribed) == 1 and barge.heard == ["open spotify"]


def test_his_own_echo_is_not_mistaken_for_you():
    # his voice is playing (level 0.5) and comes back at about 0.3 of that: not louder than expected, so ignored
    barge, stops, transcribed = listener(list("qqqq") + list("eeeeeeee") + list("qqqq"), "Stop.", out=0.5)
    assert not stops and transcribed == []


def test_his_own_words_that_contain_stop_are_ignored_by_the_echo_filter():
    barge, stops, _ = listener(list("qqqq") + list("vvvv") + list("qqqqqq"), "the rally may stop here",
                               recent=["analysts say the rally may stop here soon"])
    assert not stops


def test_stopping_the_listener_ends_its_thread():
    mic = PretendMic(list("q" * 5))
    barge = BargeIn(mic, PretendVad(mic), lambda a: "", lambda t: None, lambda: [], lambda: 0.0)
    barge.start()
    barge.stop()
    assert barge._thread is None


# ------------------------------------------------------------------ the player and the voice
class FakePlayer:
    def __init__(self):
        self.written, self.cleared, self.level = [], 0, 0.0

    def write(self, samples):
        self.written.append(len(samples))

    def wait(self, stop=None, timeout=0):
        return

    def clear(self):
        self.cleared += 1


class StubVoice:
    """A Voice whose speech engine is a stub, so no model is needed."""

    def __new__(cls):
        from types import SimpleNamespace

        from jarvis.speak import Voice

        voice = Voice(SimpleNamespace(name="bm_lewis", speed=1.0, threads=1), mute=False)
        voice.player = FakePlayer()
        voice.synth = lambda text, use_cache=True: np.ones(2400, np.float32) * 0.1
        return voice


def test_interrupting_the_voice_stops_the_sound_and_drops_the_rest():
    voice = StubVoice()
    gate = threading.Event()

    def sentences():
        yield "One."
        gate.set()
        time.sleep(0.1)
        voice.interrupt()                       # you say stop after the first sentence
        yield "Two."
        yield "Three."

    voice.say_stream(sentences())
    assert gate.is_set() and voice.interrupted and voice.player.cleared == 1
    assert len(voice.player.written) <= 2       # the later sentences were not played
    voice.reset_interrupt()
    assert not voice.interrupted


def test_a_stopped_voice_says_nothing_until_it_is_reset():
    voice = StubVoice()
    voice.interrupt()
    voice.say("Hello there. How are you?")
    assert voice.player.written == []
    voice.reset_interrupt()
    voice.say("Hello there.")
    assert voice.player.written


def test_the_player_joins_chunks_and_can_be_cleared():
    from jarvis.speak import Player

    player = Player()
    player._open = lambda: None                 # no sound card in a test
    player.write(np.ones(3000, np.float32))
    player.write(np.ones(500, np.float32))
    out = np.zeros((1024, 1), np.float32)
    player._fill(out, 1024, None, None)
    assert out[:, 0].min() == 1.0 and player.busy and player.level == pytest.approx(1.0)
    player.clear()
    assert not player.busy
    player._fill(out, 1024, None, None)
    assert out.max() == 0.0
    player.write(np.ones(100, np.float32))      # short audio: played, then silence
    player._fill(out, 1024, None, None)
    assert out[:100, 0].min() == 1.0 and out[100:, 0].max() == 0.0 and not player.busy


# ------------------------------------------------------------------ the engine
def test_stop_in_the_middle_of_a_briefing_ends_it_and_acknowledges(monkeypatch):
    import random

    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.persona.rng = random.Random(2)
    original = j.emit

    def emit(state, detail=""):
        original(state, detail)
        if state == "jarvis" and detail == "Two.":
            j.voice.interrupt()                 # "stop" arrives during the second passage

    j.emit = emit
    text = j._speak_script([{"say": "One.", "focus": "a"}, {"say": "Two.", "focus": "b"}, {"say": "Three.", "focus": "c"}])
    assert text == "One. Two." and [d for s, d in j.events if s == "jarvis"] == ["One.", "Two."]


def test_passages_start_in_order_as_one_stream():
    voice = StubVoice()
    voice.player = type("P", (FakePlayer,), {"mark": lambda self, fn: fn()})()      # markers fire straight away
    begun = []
    count = voice.say_script([("First one. Second sentence.", "a"), ("Next passage.", "b")], on_start=begun.append)
    assert begun == ["a", "b"] and count == 2
    assert len(voice.player.written) == 3             # three sentences, no waiting between passages


def test_the_player_runs_markers_when_the_audio_before_them_has_played():
    from jarvis.speak import Player

    player = Player()
    player._open = lambda: None
    fired = threading.Event()
    player.write(np.ones(1500, np.float32))
    player.mark(fired.set)
    player.write(np.ones(100, np.float32))
    out = np.zeros((1024, 1), np.float32)
    player._fill(out, 1024, None, None)               # first block: still inside the first chunk
    assert not fired.wait(0.1)
    player._fill(out, 1024, None, None)               # second block gets past the end of the first chunk
    assert fired.wait(1.0)
    player.mark(fired.clear)
    player.clear()                                    # a stop drops pending markers too
    player._fill(out, 1024, None, None)
    assert fired.is_set()
