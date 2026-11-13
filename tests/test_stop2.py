"""Saying "stop", second version (after C's live test): meaning not just the word, his own words are not you, and
the echo of his voice is expected LATE (the sound card and room delay it) rather than instantly."""
import numpy as np
import pytest

from jarvis.interrupt import BargeIn, is_stop
from jarvis.settings import FRAME, FRAME_S


@pytest.mark.parametrize("said", [
    "thank you Jarvis", "Thank you.", "thanks", "I'm done", "I am done", "that's enough", "okay okay", "that's all",
    "that will do", "got it", "no no no", "enough", "stop", "Jarvis stop", "stop it please", "be quiet", "okay thanks Jarvis",
])
def test_things_that_mean_stop_by_meaning(said):
    assert is_stop(said)


@pytest.mark.parametrize("said", [
    "thanksgiving is coming", "open spotify", "what's the weather", "tell me more about the second one",
    "I'm done with the first part but not the second and third", "the market may stop rising",
])
def test_ordinary_speech_is_not_a_stop(said):
    assert not is_stop(said)


def test_a_word_he_just_said_himself_is_not_you():
    his = ["The trend is up, but it looks stretched, so a pause or pullback would not be a surprise."]
    assert not is_stop("pause", his)                                          # his own word, coming back
    assert not is_stop("a pause", his)
    assert is_stop("pause", ["Here is the weather."])                         # nothing like it was said: it is you
    assert is_stop("stop", his + ["stop"])                                    # the plain word is always taken
    assert is_stop("Jarvis, pause", his)                                      # addressed to him: you
    assert is_stop("that's enough", his)


# ------------------------------------------------------------------ the echo model, in virtual time
LAG, COUPLING = 0.28, 0.8


def his_voice(t: float) -> float:
    """How loud he is at time t: syllable-like bursts with gaps, the way speech is."""
    return 0.08 if (t % 1.1) < 0.7 else 0.01


class World:
    """His voice, delayed by the room and the sound card, plus (when asked) yours. Each frame is 80 ms."""

    def __init__(self, voice_at=(), voice_level=0.12, coupling=COUPLING, lag=LAG, say="stop", echo_text="markets are up today"):
        self.t, self.voice_at, self.voice_level = 0.0, set(voice_at), voice_level
        self.coupling, self.lag, self.say, self.echo_text = coupling, lag, say, echo_text
        self.rng = np.random.default_rng(5)
        self.heard_voice = False
        self.reports = []
        self.stops = []
        self.recent = ["Nifty is at 25,144 and the markets are up today."]

    def window(self, a: float, b: float) -> float:            # what the player reports having sent to the speakers
        times = np.arange(a, b, 0.01)
        return float(np.sqrt(np.mean([his_voice(max(x, 0.0)) ** 2 for x in times]))) if len(times) else 0.0

    def frame(self) -> np.ndarray:
        echo = self.coupling * self.window(self.t - FRAME_S - self.lag, self.t - self.lag)
        voice = self.voice_level if round(self.t / FRAME_S) in self.voice_at else 0.0
        self.heard_voice = self.heard_voice or voice > 0
        rms = float(np.hypot(echo, voice)) + 0.003
        return (self.rng.normal(0, rms, FRAME) * 32768).clip(-32768, 32767).astype(np.int16)

    # the pretend voice detector and speech recogniser
    def predict(self, frame, frame_size=None):
        return 0.9 if np.sqrt(np.mean((frame.astype(float) / 32768) ** 2)) > 0.012 else 0.05

    def reset_states(self):
        pass

    def transcribe(self, audio):
        text = self.say if self.heard_voice else self.echo_text
        self.heard_voice = False
        return text

    def listener(self, **kw):
        return BargeIn(self, self, self.transcribe, self.stops.append, lambda: self.recent, lambda: his_voice(self.t),
                       out_window=self.window, report=lambda text, what: self.reports.append((text, what)),
                       clock=lambda: self.t, **kw)

    def run(self, barge, seconds: float) -> float | None:
        """Feed frames; returns the time "stop" was acted on, or None."""
        for _ in range(int(seconds / FRAME_S)):
            self.t += FRAME_S
            if barge.step(self.frame(), self.t):
                return self.t
        return None


def test_the_echo_alone_never_stops_him_and_the_delay_and_strength_are_learned():
    world = World()
    barge = world.listener()
    assert world.run(barge, 40) is None and not world.stops
    assert barge.fitted and abs(barge.lag - LAG) <= 0.05 and abs(barge.coupling - COUPLING) / COUPLING < 0.3
    assert len(barge.heard) < 8                                              # it did not keep transcribing his own voice


def test_your_voice_over_his_is_heard_once_the_echo_is_understood():
    world = World(voice_at=range(500, 506))                                   # a word, 0.5 s long, 40 s in
    barge = world.listener()
    at = world.run(barge, 60)
    assert at is not None and 40.0 <= at <= 42.5 and world.stops == ["stop"]  # stopped within about two seconds of the word
    assert ("stop", "STOP") in world.reports


def test_a_quieter_voice_than_the_old_gate_demanded_is_now_enough():
    # the old gate wanted your voice about 2.2 times his echo; this one is 0.1, only a little over the echo's peak of 0.064
    world = World(voice_at=range(500, 506), voice_level=0.1)
    barge = world.listener()
    assert world.run(barge, 60) is not None


def test_his_own_word_coming_back_does_not_stop_him_but_is_reported():
    world = World(echo_text="pause")
    world.recent = ["The trend is up, but a pause or pullback would not be a surprise."]
    barge = world.listener()
    assert world.run(barge, 30) is None and not world.stops
    assert any(what == "heard, not a stop" for text, what in world.reports)    # visible in the terminal log


def test_meaning_is_enough_thank_you_jarvis():
    world = World(voice_at=range(500, 506), say="thank you Jarvis")
    barge = world.listener()
    assert world.run(barge, 60) is not None and world.stops == ["thank you Jarvis"]


def test_other_speech_is_heard_but_does_not_stop_him():
    world = World(voice_at=range(500, 506), say="could you pass me the water")
    barge = world.listener()
    assert world.run(barge, 60) is None and ("could you pass me the water", "heard, not a stop") in world.reports


def test_a_loud_echo_is_learned_not_treated_as_you():
    world = World(coupling=2.0)                                               # his speakers shouting at the microphone
    barge = world.listener()
    assert world.run(barge, 40) is None and barge.coupling > 1.2


def test_the_player_remembers_how_loud_it_was_and_when():
    from jarvis.speak import Player

    player = Player()
    player._levels.extend([(10.0, 0.1, 2400), (10.1, 0.0, 2400), (10.2, 0.1, 2400)])     # 0.1 s blocks at 24 kHz
    assert player.level_between(10.0, 10.1) == pytest.approx(0.1)
    assert player.level_between(10.1, 10.2) == 0.0
    assert player.level_between(10.05, 10.15) == pytest.approx(0.1 / np.sqrt(2))
    assert player.level_between(9.0, 9.5) == 0.0 and player.level_between(10.2, 10.2) == 0.0


# ------------------------------------------------------------------ "continue where you left off", and the Stop button
def _jarvis():
    import random

    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.persona.rng = random.Random(3)
    return j


def _said(j):
    return [d for s, d in j.events if s == "jarvis"]


SCRIPT = [{"say": "One.", "focus": "a"}, {"say": "Two.", "focus": "b"}, {"say": "Three.", "focus": "c"}, {"say": "Four.", "focus": None}]


def _stop_during(j, passage):
    original = j.emit

    def emit(state, detail=""):
        original(state, detail)
        if state == "jarvis" and detail == passage:
            j.voice.interrupt()                       # "stop" arrives while this passage is being said

    j.emit = emit


def test_continue_picks_up_from_the_passage_that_was_cut_off():
    j = _jarvis()
    _stop_during(j, "Two.")
    j._speak_script(SCRIPT, {"type": "digest"})
    assert _said(j) == ["One.", "Two."] and j.resume["from"] == 1
    j.emit = type(j).emit.__get__(j)                   # the interruption was a one-off
    j.voice.reset_interrupt()
    j.handle("continue with the news")
    said = _said(j)
    assert said[2] in j.persona.lines["resume_go"] and said[3:] == ["Two.", "Three.", "Four."]
    assert j.resume is None and j.last["result"]["resumed"] is True and j.last["intent"] == "resume"


def test_a_finished_briefing_leaves_nothing_to_continue():
    j = _jarvis()
    j._speak_script(SCRIPT, {"type": "digest"})
    assert j.resume is None
    j.handle("continue")
    assert _said(j)[-1] in j.persona.lines["resume_nothing"] and j.last["result"] == {"error": "nothing_to_resume"}


def test_a_stopped_briefing_can_be_stopped_and_continued_again():
    j = _jarvis()
    _stop_during(j, "One.")
    j._speak_script(SCRIPT)
    assert j.resume["from"] == 0                       # stopped in the very first passage: continue starts from the top
    j.emit = type(j).emit.__get__(j)
    j.voice.reset_interrupt()
    _stop_during(j, "Three.")
    j.handle("carry on")
    assert j.resume["from"] == 2                       # and stopped again later: the next continue starts from there


def test_old_resume_points_expire():
    j = _jarvis()
    _stop_during(j, "Two.")
    j._speak_script(SCRIPT)
    j.resume["at"] -= 1000
    j.emit = type(j).emit.__get__(j)
    j.voice.reset_interrupt()
    j.handle("continue")
    assert j.last["result"] == {"error": "nothing_to_resume"}


def test_the_stop_button_on_the_screen_stops_him_only_while_he_is_talking():
    j = _jarvis()
    assert j._stop_from_screen() == {"stopped": False} and not j.voice.interrupted
    j._barge_depth = 1                                  # he is in the middle of speaking
    assert j._stop_from_screen() == {"stopped": True} and j.voice.interrupted
    assert any(s == "interrupted" for s, _ in j.events)
