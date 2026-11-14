"""Phase 6, part 1: reading the screen. The real capture and Windows' text reader are not used here: lines are made up,
and the engine is given a pretend reader."""
import random
import struct

import pytest

from jarvis.router import route_rules
from jarvis.skills import screen
from tests.test_phase4 import FakeHud, control


def line(text, x, y, h=18):
    return {"t": text, "x": x, "y": y, "r": x + 9 * len(text), "h": h}


PAGE = [
    line("Inbox - Mail - Google Chrome", 20, 8),
    line("Quarterly plan Budget review Learning & Educati... Team offsite", 10, 40),          # browser tabs, cut off
    line("File Edit View Insert Format Tools Help", 12, 110),                                   # a menu bar (in the top strip)
    line("The meeting has been moved to Thursday at ten in the", 200, 300),
    line("main conference room. Please bring the quarterly", 200, 324),
    line("figures.", 200, 348),
    line("Lunch will be provided for everyone who attends, and", 200, 420),
    line("there is parking behind the building.", 200, 444),
    line("Reply", 200, 600), line("Forward", 300, 600),                                         # buttons
    line("12:41 PM 14-11-2026", 1700, 1100),                                                    # the clock
]


def test_only_the_prose_is_kept_and_joined_into_paragraphs():
    text = screen.main_text(PAGE, height=1140, top=0.12)
    assert text.split("\n") == [
        "The meeting has been moved to Thursday at ten in the main conference room. Please bring the quarterly figures.",
        "Lunch will be provided for everyone who attends, and there is parking behind the building.",
    ]


def test_without_a_top_strip_the_cut_off_tab_titles_still_go():
    text = screen.main_text(PAGE)
    assert "Educati" not in text and "Reply" not in text and "12:41" not in text


def test_passages_are_a_few_sentences_each():
    text = " ".join(f"Sentence number {i} has exactly seven words." for i in range(20))
    pieces = screen.passages(text, words_each=30)
    assert all(len(p.split()) <= 30 for p in pieces) and " ".join(pieces) == text and len(pieces) == 5


def test_the_picture_is_a_valid_bmp():
    data = screen.bmp_bytes(b"\x00" * (4 * 3 * 2), 3, 2)
    assert data[:2] == b"BM" and struct.unpack("<I", data[2:6])[0] == len(data) == 54 + 24
    assert struct.unpack("<ii", data[18:26]) == (3, 2) and struct.unpack("<H", data[28:30])[0] == 32


def test_the_picture_is_deleted_even_when_reading_fails(monkeypatch, tmp_path):
    made = []

    def fake_capture(hwnd, path):
        made.append(path)
        open(path, "wb").write(b"x")
        return 100, 100

    def fake_ocr(path):
        raise screen.ScreenError("ocr", "broken")

    monkeypatch.setattr(screen, "capture", fake_capture)
    monkeypatch.setattr(screen, "ocr", fake_ocr)
    with pytest.raises(screen.ScreenError):
        screen.read_window(1)
    import os

    assert made and not os.path.exists(made[0])


@pytest.mark.parametrize("said, mode", [
    ("read my screen", "read"), ("read this", "read"), ("read this out to me", "read"), ("what does this say", "read"),
    ("what does it say here", "read"), ("what's written here", "read"), ("read this page", "read"), ("read it to me", "read"),
    ("Can you read what's on my screen?", "read"), ("Okay, read the screen aloud please", "read"), ("read this email", "read"),
    ("summarise this", "summary"), ("summarize this page", "summary"), ("what is this about", "summary"),
    ("give me a summary of this page", "summary"), ("tldr", "summary"), ("explain this page", "summary"),
    ("what am I reading", "summary"), ("sum up this article", "summary"), ("Jarvis, give me the gist", "summary"),
])
def test_ways_of_asking_him_to_read_or_summarise(said, mode):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == "screen_read" and cmd.args["mode"] == mode, cmd


@pytest.mark.parametrize("said, intent", [
    ("read the news", "briefing_news"), ("what's on my screen", "windows"), ("read the rest", "resume"),
    ("summarise the news", "briefing_news"), ("what does the fox say", None), ("I read this book last year", None),
])
def test_other_sentences_keep_their_meaning(said, intent):
    cmd = route_rules(said)
    assert (cmd.intent if cmd else None) == intent or (intent is None and (cmd is None or cmd.intent != "screen_read"))


# ------------------------------------------------------------------ in the engine
@pytest.fixture
def jarvis():
    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.persona.rng = random.Random(4)
    j.hud = FakeHud()
    j.system = control(front=3)                       # Chrome is in front
    return j


def said(j):
    return [d for s, d in j.events if s == "jarvis"]


LONG = " ".join(f"Sentence number {i} has exactly seven words." for i in range(40))      # 280 words


def test_reading_says_where_it_is_reading_from_and_the_text(jarvis):
    seen = []
    jarvis.read_screen = lambda hwnd, browser=False: seen.append((hwnd, browser)) or screen.dry_read(hwnd)
    jarvis.handle("read this")
    lines = said(jarvis)
    assert lines[0] in [l.format(app="Google Chrome") for l in jarvis.persona.lines["screen_intro"]]
    assert "The meeting is moved to Thursday at ten." in " ".join(lines) and seen == [(3, True)]     # Chrome: skip its top strip
    assert jarvis.last["intent"] == "screen_read"


def test_the_log_never_keeps_what_was_on_the_screen(jarvis):
    jarvis.handle("read my screen")
    record = str(jarvis.last)
    assert "meeting" not in record and "Thursday" not in record
    assert jarvis.last["result"]["app"] == "Google Chrome" and jarvis.last["result"]["words"] > 10
    assert jarvis.last["reply"].startswith("(read ")


def test_a_long_page_stops_after_about_a_hundred_words_and_continue_reads_on(jarvis):
    jarvis.read_screen = lambda hwnd, browser=False: {"text": LONG, "words": 280, "lines": 40}
    jarvis.handle("read this page")
    first = " ".join(said(jarvis)[1:-1])
    assert 80 <= len(first.split()) <= 115 and said(jarvis)[-1] in jarvis.persona.lines["screen_more"]
    assert jarvis.resume is not None
    before = len(said(jarvis))
    jarvis.handle("continue")
    rest = " ".join(said(jarvis)[before + 1:])
    assert "Sentence number 39" in rest and jarvis.resume is None
    assert first.split()[-1] != rest.split()[0] and "Sentence number 0 " not in rest          # it went on, it did not start again


def test_summarise_uses_the_model_and_says_two_sentences(jarvis, monkeypatch):
    given = []
    monkeypatch.setattr(jarvis.brain, "summarise", lambda text: given.append(text) or "It moves the meeting to Thursday. Lunch is provided.")
    jarvis.handle("summarise this page")
    lines = said(jarvis)
    assert lines[0] in jarvis.persona.lines["screen_wait"] and lines[-1] == "It moves the meeting to Thursday. Lunch is provided."
    assert "quarterly figures" in given[0] and jarvis.last["result"]["mode"] == "summary"
    assert "Thursday" not in str(jarvis.last["reply"])


def test_with_the_model_offline_the_start_is_read_instead(jarvis, monkeypatch):
    from jarvis.llm import BrainOffline

    def down(text):
        raise BrainOffline("no ollama")

    monkeypatch.setattr(jarvis.brain, "summarise", down)
    jarvis.handle("what is this about")
    assert "The meeting is moved to Thursday at ten." in " ".join(said(jarvis)) and jarvis.last["result"]["mode"] == "read"


def test_nothing_to_read_and_a_failed_read_are_said_plainly(jarvis):
    jarvis.read_screen = lambda hwnd, browser=False: {"text": "", "words": 0, "lines": 3}
    jarvis.handle("read this")
    assert said(jarvis)[-1] in [l.format(app="Google Chrome") for l in jarvis.persona.lines["screen_empty"]]

    def broken(hwnd, browser=False):
        raise screen.ScreenError("capture", "no")

    jarvis.read_screen = broken
    jarvis.handle("read this")
    assert said(jarvis)[-1] in jarvis.persona.lines["screen_failed"] and jarvis.last["result"] == {"error": "capture"}


def test_the_jarvis_screen_itself_is_never_the_thing_read(jarvis):
    jarvis.system = control(front=1)                  # the JARVIS screen is in front
    seen = []
    jarvis.read_screen = lambda hwnd, browser=False: seen.append(hwnd) or screen.dry_read(hwnd)
    jarvis.handle("read my screen")
    assert seen == [2]                                # the window behind it (Calculator in the pretend desktop)


def test_reading_does_not_bring_the_jarvis_screen_up(jarvis, monkeypatch):
    raised = []
    monkeypatch.setattr(jarvis, "start_hud", lambda *a, **k: raised.append(1))
    monkeypatch.setattr(jarvis, "_show_hud_for_briefing", lambda: raised.append(1))
    jarvis.handle("read this")
    assert raised == []


def test_a_summary_is_cut_to_two_whole_sentences(monkeypatch):
    import ollama

    from jarvis.llm import Brain
    from jarvis.persona import Persona
    from jarvis.settings import load_settings

    sent = {}

    def fake(**kw):
        sent.update(kw)
        return {"message": {"content": "One thing. Another thing. A third thing. And a fourth that is cut"}}

    monkeypatch.setattr(ollama, "chat", fake)
    brain = Brain(load_settings().llm, Persona())
    brain.ensure_server = lambda: True
    assert brain.summarise("x" * 5000) == "One thing. Another thing."
    assert len(sent["messages"][1]["content"]) == 1200 and sent["options"]["num_ctx"] == 2048       # same context size: no reload
