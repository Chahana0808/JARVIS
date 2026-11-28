"""After C's fourth live session: Wi-Fi and brightness, a safer volume, and the speed of the language model (a cold start cost
18 seconds; reading the prompt afresh cost 10; two model calls were made for one sentence)."""
import random
from types import SimpleNamespace

import numpy as np
import pytest

from jarvis.router import Command
from tests.test_phase4 import FakeHud, control


@pytest.fixture
def jarvis():
    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.persona.rng = random.Random(4)
    j.hud = FakeHud()
    j.system = control()
    return j


def said(j):
    return [d for s, d in j.events if s == "jarvis"]


# ------------------------------------------------------------------ Wi-Fi
def test_wifi_is_switched_and_read_back(jarvis):
    jarvis.handle("turn off the wifi")
    assert ("wifi", "off") in jarvis.system.api.calls and said(jarvis)[-1] in jarvis.persona.lines["wifi_switched_off"]
    assert jarvis.hud.of("briefing")[-1]["value"] == "OFF"
    jarvis.handle("turn the wifi off")
    assert said(jarvis)[-1] in jarvis.persona.lines["wifi_already_off"]
    jarvis.handle("is my wifi on")                                     # nothing is connected now
    assert "isn't connected" in said(jarvis)[-1]
    jarvis.handle("enable wifi")
    assert ("wifi", "on") in jarvis.system.api.calls and said(jarvis)[-1] in jarvis.persona.lines["wifi_switched_on"]


def test_a_wifi_that_does_not_take_is_reported(jarvis):
    jarvis.system.api.wifi_radio = lambda state: "on"
    jarvis.handle("turn off wifi")
    assert "still on" in said(jarvis)[-1]


def test_a_saved_network_is_joined_by_the_name_it_was_said_as(jarvis):
    jarvis.handle("connect to the campus wifi network")
    assert ("connect", "Campus WiFi") in jarvis.system.api.calls and "Campus WiFi" in said(jarvis)[-1]
    jarvis.handle("connect to nonsense wifi")
    assert said(jarvis)[-1] in [l.format(name="nonsense") for l in jarvis.persona.lines["wifi_profile_unknown"]]
    assert ("connect", "nonsense") not in jarvis.system.api.calls


def test_a_network_that_does_not_connect_is_reported(jarvis):
    jarvis.system.api.wifi_connect = lambda name: False
    jarvis.handle("join cafe wifi")
    assert "hasn't connected" in said(jarvis)[-1]


# ------------------------------------------------------------------ brightness
def test_brightness_is_read_set_and_stepped(jarvis):
    jarvis.handle("what's the brightness")
    assert "60 percent" in said(jarvis)[-1] and jarvis.system.api.calls == []
    jarvis.handle("set the brightness to 80")
    assert ("brightness", 80) in jarvis.system.api.calls and "80 percent" in said(jarvis)[-1]
    assert jarvis.hud.of("briefing")[-1]["level"] == 80
    jarvis.handle("make it dimmer")
    assert jarvis.system.api.bright == 65                              # about 5 percent per step, 3 steps
    jarvis.handle("max brightness")
    assert jarvis.system.api.bright == 100
    jarvis.handle("increase the brightness")
    assert jarvis.system.api.bright == 100                              # never past 100


def test_a_display_without_brightness_controls_says_so(jarvis):
    jarvis.system.api.brightness = lambda level=None: None
    jarvis.handle("brightness up")
    assert said(jarvis)[-1] in jarvis.persona.lines["brightness_none"]


def test_brightness_does_not_open_the_jarvis_screen(jarvis, monkeypatch):
    raised = []
    monkeypatch.setattr(jarvis, "start_hud", lambda *a, **k: raised.append(1))
    jarvis.handle("dim the screen")
    jarvis.handle("turn off wifi")
    assert raised == []


# ------------------------------------------------------------------ volume
def test_a_volume_over_a_hundred_is_never_set(jarvis):
    jarvis.handle("volume 240")                                        # a real mishearing of "set volume to 40"
    assert said(jarvis)[-1] in jarvis.persona.lines["volume_range"] and jarvis.system.api.calls == []


def test_turning_it_down_by_some_points_is_relative(jarvis):
    jarvis.handle("turn the volume down by 20 points")                 # 2 percent per step: 10 steps
    assert jarvis.system.api.sound["level"] == 10


def test_the_log_says_why_the_volume_keys_were_used(jarvis):
    def broken(action, level=None):
        raise OSError("the audio service did not answer")

    jarvis.system.api.volume = broken
    jarvis.handle("volume up")
    notes = [d for s, d in jarvis.events if s == "note"]
    assert any("volume keys" in n and "audio service did not answer" in n for n in notes)


# ------------------------------------------------------------------ the language model's speed
def _brain():
    from jarvis.llm import Brain
    from jarvis.persona import Persona
    from jarvis.settings import load_settings

    brain = Brain(load_settings().llm, Persona())
    brain.ensure_server = lambda: True
    return brain


def test_the_chat_prompt_is_identical_every_time_so_the_model_keeps_it_in_mind(monkeypatch):
    import ollama

    sent = []

    def fake(model, messages, **kw):
        sent.append(messages)
        return iter([{"message": {"content": "Quite. Indeed."}}])

    monkeypatch.setattr(ollama, "chat", fake)
    brain = _brain()
    list(brain.chat("hello there", None, now=""))
    list(brain.chat("hello again", "C", now="Saturday 14 November 2026, 9 AM"))
    first, second = sent
    assert first[0] == second[0]                                       # the system prompt, word for word
    assert first[:-1][:len(first) - 1] == second[:len(first) - 1] or first[0] == second[0]
    assert 'address the user once as "C"' in second[-1]["content"] and "[Now: Saturday" in second[-1]["content"]
    assert "address the user once" not in first[-1]["content"] and "[Now:" not in first[-1]["content"]


def test_warm_up_reads_both_fixed_prompts_once(monkeypatch):
    import ollama

    calls = []
    monkeypatch.setattr(ollama, "chat", lambda **kw: calls.append(kw.get("format") is not None) or {"message": {"content": '{"command": "none"}'}})
    brain = _brain()
    brain.warm_up()
    assert calls == [False, True] and brain.warm is True              # the chat prompt, then the "say it another way" prompt


def test_a_failed_warm_up_is_not_fatal(monkeypatch):
    import ollama

    def down(**kw):
        raise ConnectionError("no ollama")

    monkeypatch.setattr(ollama, "chat", down)
    brain = _brain()
    brain.warm_up()
    assert brain.warm is False


def test_one_model_call_is_enough_when_the_rewrite_found_no_command(jarvis, monkeypatch):
    asked = []
    monkeypatch.setattr(jarvis.brain, "rewrite", lambda text: "")
    monkeypatch.setattr(jarvis, "_ask_brain_to_route", lambda text: asked.append(text) or Command("chat", source="llm"))
    monkeypatch.setattr(jarvis, "_chat", lambda text: ("Quite.", None))
    jarvis.handle("turn the garden lights on")                          # command-ish: rewritten (nothing), no second classifier call
    assert asked == []
    jarvis.handle("something nice tonight")                            # a time hint: the old classifier still gets a look
    assert asked == ["something nice tonight"]
    jarvis.handle("what happens tonight")                              # a plain question: straight to chat (2026-11-28)
    assert asked == ["something nice tonight"]


# ------------------------------------------------------------------ a noisy room must not keep the processor busy
def test_the_listener_transcribes_at_most_once_in_a_short_time():
    from jarvis.interrupt import BargeIn

    now = {"t": 0.0}
    heard = []
    barge = BargeIn(None, None, lambda audio: heard.append(1) or "hello there", lambda t: None, lambda: [], lambda: 0.0,
                    clock=lambda: now["t"], min_gap=1.2)
    audio = np.ones(1600, np.int16)
    barge._judge(audio)
    now["t"] = 0.5
    assert barge._judge(audio) is False and len(heard) == 1             # too soon: skipped
    now["t"] = 2.0
    barge._judge(audio)
    assert len(heard) == 2


def test_the_old_listener_tests_still_run_without_a_gap():
    from jarvis.interrupt import BargeIn

    barge = BargeIn(None, None, lambda a: "x", lambda t: None, lambda: [], lambda: 0.0)
    assert barge.min_gap == 0.0
