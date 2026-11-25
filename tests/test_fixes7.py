"""Fixes after C's third live session: a crash in the stop listener, a false "busy" for File Explorer, the chat model
announcing the time, the JARVIS screen jumping up when it was not asked for, app-name aliases, and "say it another way"."""
import random
import threading
import time

import numpy as np
import pytest

from jarvis.router import Command, route_rules
from jarvis.skills.system import SystemControl
from tests.test_phase4 import DESKTOP, FakeApi, FakeHud, control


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


# ------------------------------------------------------------------ the crash in the stop listener
def test_the_player_can_be_read_while_the_sound_card_thread_is_writing():
    from jarvis.speak import Player

    player = Player()
    stop = threading.Event()

    def sound_card():
        t = time.monotonic()
        while not stop.is_set():
            player._levels.append((t, 0.1, 1024))
            t += 0.04

    writer = threading.Thread(target=sound_card, daemon=True)
    writer.start()
    try:
        for _ in range(3000):                       # "deque mutated during iteration" used to be raised here
            player.level_between(time.monotonic() - 0.5, time.monotonic())
    finally:
        stop.set()
        writer.join()


def test_one_odd_frame_does_not_end_the_listening():
    from jarvis.interrupt import BargeIn
    from tests.test_stop2 import World

    world = World(voice_at=range(500, 506))
    calls = {"n": 0}
    real = world.window

    def flaky(a, b):
        calls["n"] += 1
        if calls["n"] in (50, 51, 52):
            raise RuntimeError("deque mutated during iteration")
        return real(a, b)

    barge = BargeIn(world, world, world.transcribe, world.stops.append, lambda: world.recent, lambda: 0.05,
                    out_window=flaky, report=lambda text, what: world.reports.append((text, what)), clock=lambda: world.t)
    assert world.run(barge, 60) is not None and world.stops                      # it still heard the word afterwards
    assert any("hiccup" in what for _, what in world.reports)


# ------------------------------------------------------------------ File Explorer is not "busy" because of what you launched from it
def test_explorers_children_do_not_make_it_busy():
    seen = []

    class Spy(FakeApi):
        def probe(self, pids, seconds=0.6, descend=True):
            seen.append((tuple(pids), descend))
            return {"cpu": 0, "tasks": [] if not descend else ["python", "cmd"]}

    c = SystemControl({}, api=Spy(DESKTOP))
    apps = [a for a in c.apps() if a["name"] in ("File Explorer", "Claude")]
    busy = c.busy(apps)
    assert "File Explorer" not in busy and "Claude" in busy                        # Claude's own commands still count
    assert dict((p, d) for p, d in seen)[(100,)] is False and dict(seen)[(70,)] is True


# ------------------------------------------------------------------ the chat model is only told the time when asked about time
def test_the_clock_is_handed_to_the_chat_model_only_for_time_questions(jarvis, monkeypatch):
    given = []

    def chat(text, name=None, now=""):
        given.append(now)
        yield "Quite."

    monkeypatch.setattr(jarvis.brain, "chat", chat)
    monkeypatch.setattr(jarvis.brain, "is_loaded", lambda: True)
    jarvis._chat("what is infinity minus infinity")
    jarvis._chat("nope thank you")
    jarvis._chat("what day does my exam fall on")
    assert given[0] == "" and given[1] == "" and given[2] != ""


# ------------------------------------------------------------------ system answers never raise the JARVIS screen
def test_system_questions_do_not_bring_the_jarvis_screen_up(jarvis, monkeypatch):
    raised = []
    monkeypatch.setattr(jarvis, "start_hud", lambda *a, **k: raised.append(a))
    monkeypatch.setattr(jarvis, "_show_hud_for_briefing", lambda: raised.append("briefing"))
    for sentence in ("what's open", "which window is in front", "which video is playing", "is bluetooth on", "how much storage is left",
                     "is my internet on", "turn the volume up", "open the downloads folder", "close calculator"):
        jarvis.handle(sentence)
    assert raised == []
    assert jarvis.hud.of("briefing")                                                # it is still drawn, for a screen that is open


def test_a_briefing_still_brings_it_up(jarvis, monkeypatch):
    from tests.test_phase3 import make_briefings

    jarvis.briefings = make_briefings()
    raised = []
    monkeypatch.setattr(jarvis, "_show_hud_for_briefing", lambda: raised.append(1))
    jarvis.handle("what's the weather")
    assert raised == [1]


# ------------------------------------------------------------------ app names
@pytest.mark.parametrize("spoken, expected", [
    ("the browser", "Google Chrome"), ("my browser", "Google Chrome"), ("calc", "Calculator"), ("the file manager", "File Explorer"),
    ("files", "File Explorer"), ("vscode", "VS Code"), ("visual studio code", "VS Code"), ("microsoft word", "Word"),
    ("the claude app", "Claude"), ("music", "Spotify"), ("notes", "Notepad"), ("calculator window", "Calculator"),
])
def test_apps_are_found_by_the_other_names_people_use(spoken, expected):
    assert [a["name"] for a in control().match(spoken)] == [expected]


# ------------------------------------------------------------------ "say it another way"
def test_a_sentence_no_rule_knows_is_rewritten_by_the_model_and_run_by_the_rules(jarvis, monkeypatch):
    monkeypatch.setattr(jarvis.brain, "rewrite", lambda text: "close claude")
    jarvis.handle("get claude out of here")
    assert jarvis.system.api.calls == [("close", 7)] and jarvis.last["intent"] == "close_apps"
    assert jarvis.last["heard_by"] == "rewritten"
    assert any(s == "heard" and "understood as" in d for s, d in jarvis.events)


def test_the_rewrite_can_never_close_everything_or_open_things(jarvis, monkeypatch):
    monkeypatch.setattr(jarvis, "_chat", lambda text: ("Quite.", None))
    monkeypatch.setattr(jarvis, "_ask_brain_to_route", lambda text: Command("chat", source="llm"))
    for rewritten in ("close everything", "open spotify", "shut down the laptop", "search cats"):
        monkeypatch.setattr(jarvis.brain, "rewrite", lambda text, r=rewritten: r)
        jarvis.handle("hide yourself please")
        assert jarvis.system.api.calls == [] and jarvis.last["intent"] == "chat", rewritten


def test_an_offline_model_just_falls_through_to_the_old_behaviour(jarvis, monkeypatch):
    from jarvis.llm import BrainOffline

    def down(text):
        raise BrainOffline("no ollama")

    monkeypatch.setattr(jarvis.brain, "rewrite", down)
    monkeypatch.setattr(jarvis, "_chat", lambda text: ("Quite.", None))
    monkeypatch.setattr(jarvis, "_ask_brain_to_route", lambda text: Command("chat", source="llm"))
    jarvis.handle("get claude out of here")
    assert jarvis.last["intent"] == "chat"


def test_plain_conversation_is_not_sent_for_rewriting(jarvis, monkeypatch):
    asked = []
    monkeypatch.setattr(jarvis.brain, "rewrite", lambda text: asked.append(text) or "")
    monkeypatch.setattr(jarvis, "_chat", lambda text: ("Quite.", None))
    jarvis.handle("what is infinity minus infinity")
    jarvis.handle("tell me a joke")
    assert asked == []


# ------------------------------------------------------------------ the pop-ups that go away by themselves
def test_the_screen_script_closes_sheets_after_speech_and_after_decisions():
    from pathlib import Path

    js = (Path(__file__).resolve().parents[1] / "jarvis" / "hud" / "static" / "hud.js").read_text(encoding="utf-8")
    assert 'const DECISION = new Set(["choices", "confirm", "loading", "wa_draft", "mail_draft"])' in js         # questions wait for the answer
    assert "function idleClose(ms)" in js and "GRACE" in js                              # everything else leaves after he has spoken
    assert 'else if (S.sheet === "choices") closeSheet();' in js                          # an answered list goes at once
    assert 'mouseleave' in js and "S.hover" in js                                       # pointing at one keeps it open
    assert 'data.type === "dismiss") closeSheet()' in js


def test_the_screen_is_told_how_long_to_wait():
    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    small, wide = getattr(j.cfg.hud, "grace_seconds"), getattr(j.cfg.hud, "grace_wide_seconds")      # (C may tune these)
    assert 0 < small <= wide


# ------------------------------------------------------------------ "now close, Claude" and friends (C's real sentences)
@pytest.mark.parametrize("said, intent", [
    ("Now close, Claude.", "close_apps"), ("Now close, Claude", "close_apps"), ("You can close it. Do it.", "close_apps"),
    ("Open downloads on file explorer.", "open_folder"), ("Open a file explorer.", "open_apps"), ("Open the Downloads folder.", "open_folder"),
    ("Dryers what's on my screen?", "screen_read"), ("Which window is up right now on my screen?", "windows"),
    ("Is my hotspot done?", "setting"), ("Hey, continue", "resume"), ("Okay lock my laptop", "screen"),
    ("Open SAM-7 folder.", "open_folder"), ("Okay, what's on the latest news?", "briefing_news"),
])
def test_her_real_sentences(said, intent):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == intent, cmd
