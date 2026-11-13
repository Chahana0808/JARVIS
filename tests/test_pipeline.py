"""End-to-end tests: C's recorded clips are played through the whole pipeline
(wake word -> recording -> speech-to-text -> router -> skill), with apps not really
opened and no sound made.

These need the recordings made by scripts/08_record_commands.py and the speech
models, so they are marked "slow" and are skipped on a machine without them:

    .\\.venv\\Scripts\\python.exe -m pytest -m slow
"""
from pathlib import Path

import pytest

AUDIO = Path(__file__).resolve().parent.parent / "benchmarks" / "audio"
MODELS = Path(__file__).resolve().parent.parent / "models"
pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(not (AUDIO / "headset" / "manifest.json").exists() or not (MODELS / "wakeword").exists(),
                       reason="needs the voice recordings and downloaded models"),
]

# Clip numbers from 08_record_commands.py
OPEN_THREE, BLUETOOTH, BATTERY, ONE_BREATH = 1, 8, 9, 11
JARVIS_ALONE, HEY_JARVIS, HEY_JARVIS_2 = 13, 16, 17
NOT_WAKE = (19, 20, 21)          # includes "I think Travis said he would call me later"


@pytest.fixture(scope="module")
def jarvis():
    from jarvis.engine import Jarvis
    from jarvis.skills.apps import AppIndex

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    # A pretend Start Menu, so results don't depend on what is installed.
    j.apps = AppIndex(apps=[{"name": n, "id": n} for n in ("WhatsApp", "LinkedIn", "Spotify", "Google Chrome")],
                      aliases={}, websites={})
    j.start_audio()
    return j


def play(jarvis, mic: str, *clips: int):
    """Feed clips to JARVIS as if spoken, and return the list of (state, detail) events."""
    from jarvis.audio_in import FileSource

    jarvis.source = FileSource([AUDIO / mic / f"{c:02d}.wav" for c in clips])
    jarvis.running, jarvis.last = True, {}
    jarvis.events.clear()
    jarvis.wake.reset()
    jarvis.run()
    return list(jarvis.events)


def understood(events) -> list[str]:
    return [detail for state, detail in events if state == "understood"]


@pytest.mark.parametrize("mic, hey", [("headset", HEY_JARVIS), ("laptop", HEY_JARVIS_2)])
def test_wake_word_then_command(jarvis, mic, hey):
    events = play(jarvis, mic, hey, OPEN_THREE)
    assert any(state == "wake" for state, _ in events)
    assert jarvis.last["intent"] == "open_apps"
    assert jarvis.last["result"] == {"opened": ["WhatsApp", "LinkedIn", "Spotify"], "missing": []}


@pytest.mark.parametrize("mic", ["headset", "laptop"])
def test_wake_word_and_command_in_one_breath(jarvis, mic):
    play(jarvis, mic, ONE_BREATH)                       # "Hey Jarvis, open WhatsApp and Spotify"
    assert jarvis.last["intent"] == "open_apps"
    assert jarvis.last["result"]["opened"] == ["WhatsApp", "Spotify"]


@pytest.mark.parametrize("mic", ["headset", "laptop"])
def test_ordinary_talk_does_not_wake(jarvis, mic):
    events = play(jarvis, mic, *NOT_WAKE)
    assert not any(state == "wake" for state, _ in events)
    assert jarvis.last == {}


@pytest.mark.parametrize("mic, at_least", [("headset", 3), ("laptop", 2)])
def test_plain_jarvis_wakes_him(jarvis, mic, at_least):
    # Before the spoken-name check, the laptop mic caught 0 or 1 of these three.
    woke = sum(any(state == "wake" for state, _ in play(jarvis, mic, clip)) for clip in (13, 14, 15))
    assert woke >= at_least


@pytest.mark.parametrize("mic", ["headset", "laptop"])
def test_commands_without_his_name_do_not_wake_him(jarvis, mic):
    # Ten short sentences ("Open WhatsApp...", "Turn off Bluetooth"...) with no wake word.
    # The spoken-name check listens to each one and must stay asleep.
    events = play(jarvis, mic, *range(1, 11))
    assert not any(state == "wake" for state, _ in events)
    assert jarvis.last == {}


def test_follow_up_without_wake_word(jarvis):
    events = play(jarvis, "laptop", HEY_JARVIS, BATTERY, BLUETOOTH)
    heard = understood(events)
    assert len(heard) == 2
    assert heard[0].startswith("battery")
    assert heard[1].startswith("bluetooth")             # "Turn off Bluetooth" is a real command now (Phase 4)


def test_plain_jarvis_on_headset_wakes_and_is_not_mistaken_for_a_command(jarvis):
    events = play(jarvis, "headset", JARVIS_ALONE, BATTERY)
    assert any(state == "wake" for state, _ in events)
    assert understood(events) == [d for d in understood(events) if d.startswith("battery")]
    assert jarvis.last["intent"] == "battery"
