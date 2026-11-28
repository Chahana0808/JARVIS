"""Standby: "Jarvis, go to sleep" or the space bar stops him listening at once; only "Hey Jarvis" wakes him again."""
import random
from types import SimpleNamespace

import numpy as np
import pytest

from jarvis import router
from jarvis.listen import record_command
from jarvis.standby import VK_CONTROL, VK_SPACE, SpaceWatcher


@pytest.mark.parametrize("said", [
    "jarvis go to sleep", "go to sleep", "sleep", "let's sleep for now", "lets sleep for now", "go to sleep now", "okay sleep",
    "sleep mode", "go back to sleep", "time to sleep", "you can sleep now", "go into sleep mode", "sleep jarvis", "sleep now please",
    "go to sleep for now", "stop listening",
])
def test_ways_of_saying_go_to_sleep(said):
    cmd = router.route_rules(said)
    assert cmd is not None and cmd.intent == "sleep", said


@pytest.mark.parametrize("said", ["what is sleep apnea", "i need sleep tips", "how much sleep do i need", "play sleep music"])
def test_questions_about_sleep_are_not_the_command(said):
    cmd = router.route_rules(said)
    assert cmd is None or cmd.intent != "sleep", said


@pytest.fixture
def jarvis():
    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.persona.rng = random.Random(4)
    j.wake = SimpleNamespace(strict=False)
    return j


def test_go_to_sleep_puts_him_in_standby(jarvis):
    keep = jarvis.handle("jarvis go to sleep")
    assert keep is False and jarvis.standby and jarvis._sleep_now.is_set() and jarvis.wake.strict


def test_sleep_while_a_question_is_open_also_means_standby(jarvis):
    jarvis.pending = {"kind": "query", "site": "youtube", "tries": 0}
    jarvis.handle("go to sleep")
    assert jarvis.standby and jarvis.pending is None


def test_waking_up_leaves_standby(jarvis):
    jarvis.handle("go to sleep")
    jarvis._leave_standby()
    assert not jarvis.standby and not jarvis._sleep_now.is_set() and not jarvis.wake.strict


def test_the_space_bar_stops_him_and_says_how_to_wake_him(jarvis):
    jarvis._space_pressed()
    assert jarvis.standby and ("standby", 'space bar: not listening now. Say "Hey Jarvis" to wake me') in jarvis.events


# ------------------------------------------------------------------ the space bar watcher
def _watcher(active=True):
    keys, fired = set(), []
    watcher = SpaceWatcher(lambda: fired.append(1), lambda: active, key_down=lambda vk: vk in keys)
    return watcher, keys, fired


def test_a_fresh_press_fires_once_however_long_it_is_held():
    watcher, keys, fired = _watcher()
    keys.add(VK_SPACE)
    watcher.poll(), watcher.poll(), watcher.poll()
    assert fired == [1]
    keys.clear(); watcher.poll(); keys.add(VK_SPACE); watcher.poll()
    assert fired == [1, 1]


def test_space_is_ignored_while_he_is_asleep():
    watcher, keys, fired = _watcher(active=False)
    keys.add(VK_SPACE)
    watcher.poll()
    assert fired == []


def test_a_shortcut_with_space_is_not_a_sleep_request():
    watcher, keys, fired = _watcher()
    keys.update({VK_CONTROL, VK_SPACE})
    watcher.poll()
    assert fired == []


# ------------------------------------------------------------------ listening stops at once
class Silence:
    finished, live = False, False

    def read(self):
        return np.zeros(1280, dtype=np.int16)


def test_listening_stops_the_moment_sleep_is_asked():
    vad = SimpleNamespace(reset_states=lambda: None, predict=lambda frame, frame_size: 0.0)
    cfg = SimpleNamespace(vad_threshold=0.5, end_silence_s=0.7, max_seconds=10)
    calls = []
    assert record_command(Silence(), vad, cfg, start_timeout_s=60, cancel=lambda: calls.append(1) or len(calls) > 3) is None
    assert len(calls) == 4                                   # (it gave up after four checks, not after 60 seconds)


def test_in_standby_only_the_wake_word_model_counts_and_nothing_is_written_down():
    from collections import deque

    from jarvis.wake import WakeDetector

    det = object.__new__(WakeDetector)
    det._recent, det.threshold, det.strict, det.spoken_names = deque(maxlen=40), 0.5, True, True
    det.verify = lambda audio: (_ for _ in ()).throw(AssertionError("the speech model must not run in standby"))
    det._maybe_check = lambda score: (_ for _ in ()).throw(AssertionError("no 'maybe' checks in standby"))
    det._spoken_check = lambda frame: (_ for _ in ()).throw(AssertionError("no name checks in standby"))
    frame = np.zeros(1280, dtype=np.int16)
    det.model = SimpleNamespace(predict=lambda f: {"hey_jarvis": 0.3})
    assert det.process(frame) is None
    det.model = SimpleNamespace(predict=lambda f: {"hey_jarvis": 0.9})
    assert det.process(frame) == "wake"
