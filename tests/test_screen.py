"""Phase 6, part 1: understanding the screen. The real capture and Windows' text reader are not used here: lines of text are made up
and the engine is given a pretend reader and a pretend brain."""
import random
import struct

import pytest

from jarvis.router import route_rules
from jarvis.skills import screen
from tests.test_phase4 import DESKTOP, FakeHud, control


def line(text, x, y, h=18, w=None):
    return {"t": text, "x": x, "y": y, "r": x + (w or 9 * len(text)), "h": h}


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


def test_a_blank_capture_is_recognised_so_the_screen_copy_is_used_instead():
    assert screen.picture_is_blank(b"\x00" * 100000)
    assert screen.picture_is_blank(b"\xff\x00" * 50000)
    assert not screen.picture_is_blank(bytes(range(256)) * 400)


def test_the_picture_is_deleted_even_when_reading_fails(monkeypatch):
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


# ------------------------------------------------------------------ the chat reader: who said what, from where the text sits
WIDTH, HEIGHT = 1400, 900
CHAT = [
    line("Search or start a new chat", 20, 60), line("Anita Sharma", 20, 140), line("see you at 5", 20, 165), line("JARVIS group", 20, 220),   # the list
    line("Pooja Mehta", 20, 300), line("Yesterday", 20, 330), line("Rahul", 20, 380), line("ok", 20, 410),
    line("JARVIS group", 520, 30), line("You, Anita, Rahul", 520, 58),                                     # the header of the open chat
    line("Anita", 520, 150), line("Did you finish the slides for Friday?", 520, 178), line("10:01 am", 800, 178),
    line("Almost, I am adding the last chart now", 960, 260, w=330), line("10:03 pm", 1250, 262),
    line("Great, send them when you can", 520, 330), line("But I need you to brainstorm whenever u have time", 520, 360),
    line("Type a message", 560, 850),
]


def test_a_chat_is_turned_into_who_said_what_and_the_chat_list_is_left_out():
    text = screen.chat_transcript(CHAT, (WIDTH, HEIGHT))
    assert text.startswith("Chat with: JARVIS group. You, Anita, Rahul")
    assert "them: Anita Did you finish the slides for Friday?" in text
    assert "you: Almost, I am adding the last chart now" in text and "them: Great, send them when you can But I need you" in text
    assert "Pooja" not in text and "Type a message" not in text and "10:01" not in text and "Rahul\nok" not in text


def test_a_single_pane_chat_window_has_no_chat_list_to_skip():
    narrow = [line("Anita", 20, 30), line("online", 20, 56), line("Are you coming today?", 20, 200), line("Yes, leaving now", 260, 300, w=150)]
    text = screen.chat_transcript(narrow, (480, 800))
    assert "Chat with: Anita. online" in text and "them: Are you coming today?" in text and "you: Yes, leaving now" in text


@pytest.mark.parametrize("name, exe, title, expected_kind, hint", [
    ("WhatsApp", "WhatsApp.Root", "WhatsApp", "chat", ""),
    ("Google Chrome", "chrome", "max pooling formula - Google Search - Google Chrome", "search", "max pooling formula"),
    ("Google Chrome", "chrome", "(3) Lo-fi beats - YouTube - Google Chrome", "video", ""),
    ("Google Chrome", "chrome", "Pooling layer - Wikipedia - Google Chrome", "web", ""),
    ("Word", "WINWORD", "Quarterly report - Word", "other", ""),
])
def test_what_kind_of_screen_it_is(name, exe, title, expected_kind, hint):
    info = screen.describe_input(name, exe, title, {"text": "Some words on the page.", "raw": CHAT, "size": (WIDTH, HEIGHT)})
    assert info["kind"] == expected_kind and info["hint"] == hint
    if expected_kind in ("search", "video", "web"):
        assert " - Google Chrome" not in info["title"] and "YouTube" not in info["title"]


# ------------------------------------------------------------------ phrasings
@pytest.mark.parametrize("said", [
    "what's on my screen", "what is on my screen now", "what am I looking at", "read my screen", "read this", "read this out to me",
    "what does this say", "what does my screen say now", "summarise this", "summarize this page", "summarize whatever is on my screen",
    "what is this about", "give me a summary of this page", "tldr", "explain what's on my screen", "describe my screen",
    "tell me about my screen", "Can you read what's on my screen?", "Okay, read the screen aloud please", "give me the gist",
    "what am I reading", "sum up this article", "interpret my screen", "analyse my screen", "what's happening on my screen",
])
def test_ways_of_asking_what_is_on_the_screen(said):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == "screen_read" and cmd.args["mode"] == "describe" and "app" not in cmd.args, cmd


@pytest.mark.parametrize("said, app", [
    ("what's on chrome", "chrome"), ("summarize my chrome tab", "chrome"), ("what does the browser say", "browser"),
    ("read my notepad", "notepad"), ("describe my word window", "word"),                    # (WhatsApp has its own commands: see test_whatsapp.py)
])
def test_asking_about_one_named_window(said, app):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == "screen_read" and cmd.args["app"] == app, cmd


@pytest.mark.parametrize("said", ["read it word for word", "read the article aloud", "read the whole text exactly", "read this email to me word for word"])
def test_only_these_give_the_exact_words(said):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == "screen_read" and cmd.args["mode"] == "verbatim", cmd


@pytest.mark.parametrize("said, intent", [
    ("read the news", "briefing_news"), ("which window is in front", "windows"), ("what apps are open", "windows"), ("read the rest", "resume"),
    ("summarise the news", "briefing_news"), ("which video is playing", "windows"), ("what's in front", "windows"),
])
def test_other_sentences_keep_their_meaning(said, intent):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == intent, cmd


@pytest.mark.parametrize("said", ["what does the fox say", "I read this book last year", "what's the weather on my screen saver"])
def test_ordinary_sentences_are_not_screen_commands(said):
    cmd = route_rules(said)
    assert cmd is None or cmd.intent != "screen_read", cmd


# ------------------------------------------------------------------ in the engine
WHATSAPP = (11, "WhatsApp", "WhatsApp.Root")


@pytest.fixture
def jarvis():
    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.persona.rng = random.Random(4)
    j.hud = FakeHud()
    j.system = control(DESKTOP + [WHATSAPP], front=3)               # Chrome is in front
    j.reads = []

    def fake_read(hwnd, browser=False):
        j.reads.append(hwnd)
        return {"text": "Max pooling selects the largest value in each window of a feature map and passes it on.", "words": 17,
                "lines": 6, "raw": CHAT, "size": (WIDTH, HEIGHT)}

    j.read_screen = fake_read
    j.brain.describe = lambda kind, title, text: {"summary": "You are searching for max pooling. The top answer says it keeps the largest value in each window.",
                                                  "topic": ""}
    return j


def said(j):
    return [d for s, d in j.events if s == "jarvis"]


def test_it_interprets_the_window_in_front_and_says_so_in_two_sentences(jarvis):
    jarvis.handle("what's on my screen")
    lines = said(jarvis)
    assert lines[0] in jarvis.persona.lines["screen_wait"] and lines[1].startswith("You are searching for max pooling.")
    assert jarvis.reads == [3] and jarvis.last["intent"] == "screen_read" and jarvis.last["result"]["mode"] == "describe"


def test_the_model_is_told_what_kind_of_screen_it_is(jarvis):
    given = []
    jarvis.brain.describe = lambda kind, title, text: given.append((kind, title, text)) or {"summary": "Fine.", "topic": ""}
    jarvis.system.api._windows[2]["title"] = "max pooling formula - Google Search - Google Chrome"          # the Chrome window (hwnd 3)
    jarvis.handle("read my screen")
    assert given[0][0] == "search" and given[0][1] == "max pooling formula" and "largest value" in given[0][2]


def test_a_search_offers_to_explain_it_and_yes_explains_it(jarvis, monkeypatch):
    jarvis.system.api._windows[2]["title"] = "max pooling formula - Google Search - Google Chrome"
    jarvis.handle("what's on my screen")
    assert said(jarvis)[-1] in [l.format(topic="max pooling formula") for l in jarvis.persona.lines["screen_offer"]]
    assert jarvis.pending["kind"] == "explain" and jarvis.pending["topic"] == "max pooling formula"
    asked = []
    monkeypatch.setattr(jarvis.brain, "explain", lambda topic: asked.append(topic) or {
        "definition": "Max pooling shrinks a feature map by keeping the largest value in each window.",
        "steps": ["Slide a small window over the map.", "Keep the biggest number in each window.", "Move by the stride and repeat."],
        "example": "1 3 | 2 4\n5 6 | 7 8  ->  6 8", "takeaway": "It keeps the strongest signal and halves the size."})
    jarvis.handle("yes")
    assert asked == ["max pooling formula"] and jarvis.pending is None
    sheet = jarvis.hud.of("briefing")[-1]
    assert sheet["type"] == "explain" and sheet["topic"] == "max pooling formula" and len(sheet["steps"]) == 3 and "6 8" in sheet["example"]
    spoken = " ".join(said(jarvis)[-5:])
    assert "Max pooling shrinks a feature map" in spoken and "First, slide a small window" in spoken and "strongest signal" in spoken
    assert jarvis.hud.of("loading")[-1] == {"what": None}                                  # the loader is switched off again


def test_no_to_the_offer_drops_it_and_a_new_command_is_not_swallowed(jarvis):
    jarvis.system.api._windows[2]["title"] = "max pooling formula - Google Search - Google Chrome"
    jarvis.handle("what's on my screen")
    jarvis.handle("no thanks")
    assert jarvis.pending is None and said(jarvis)[-1] in jarvis.persona.lines["explain_no"]
    jarvis.handle("what's on my screen")
    jarvis.handle("what time is it")
    assert jarvis.pending is None and jarvis.last["intent"] == "time"


def test_a_failed_explanation_is_said_plainly(jarvis, monkeypatch):
    jarvis.system.api._windows[2]["title"] = "max pooling formula - Google Search - Google Chrome"
    jarvis.handle("what's on my screen")
    monkeypatch.setattr(jarvis.brain, "explain", lambda topic: {})
    jarvis.handle("yes please")
    assert said(jarvis)[-1] in jarvis.persona.lines["explain_failed"] and jarvis.last["result"] == {"error": "no_explanation"}


def test_a_chat_in_front_is_described_and_nothing_is_offered(jarvis):
    jarvis.system = control(DESKTOP + [WHATSAPP], front=11)            # WhatsApp in front
    jarvis.handle("what's on my screen")
    assert jarvis.reads == [11] and jarvis.pending is None


def test_he_never_reads_the_jarvis_screen_or_the_terminal_he_runs_in(jarvis):
    for front in (1, 8):                                          # the JARVIS screen, then the terminal, in front
        jarvis.system = control(DESKTOP + [WHATSAPP], front=front)
        jarvis.reads.clear()
        jarvis.handle("read my screen")
        assert jarvis.reads == [2], front                         # the first usable window down the stack (Calculator)
    jarvis.reads.clear()
    jarvis.handle("what's in the terminal")
    allowed = [l.format(app="terminal").lower() for l in jarvis.persona.lines["screen_private"]]
    assert said(jarvis)[-1].lower() in allowed and jarvis.reads == []


def test_a_minimised_window_is_skipped_for_the_next_one(jarvis):
    from jarvis.skills.screen import ScreenError

    def read(hwnd, browser=False):
        jarvis.reads.append(hwnd)
        if hwnd == 3:
            raise ScreenError("no_window", "minimised")
        return {"text": "A page of words about a topic that goes on for a while.", "words": 12, "lines": 5, "raw": CHAT, "size": (WIDTH, HEIGHT)}

    jarvis.read_screen = read
    jarvis.handle("read this")
    assert jarvis.reads[:2] == [3, 2] and jarvis.last["result"]["app"] == "Calculator"


def test_a_named_app_that_is_not_open_is_said(jarvis):
    jarvis.handle("what's in excel")
    assert said(jarvis)[-1] in [l.format(app="excel") for l in jarvis.persona.lines["screen_no_app"]] and jarvis.reads == []


def test_without_the_brain_he_says_what_it_is_and_offers_the_words(jarvis):
    from jarvis.llm import BrainOffline

    def down(kind, title, text):
        raise BrainOffline("no ollama")

    jarvis.brain.describe = down
    jarvis.handle("what's on my screen")
    assert "Google Chrome" in said(jarvis)[-1] and ("words" in said(jarvis)[-1] or "word for word" in said(jarvis)[-1])
    assert jarvis.last["result"]["mode"] == "named"


def test_word_for_word_still_reads_the_text_aloud_and_offers_the_rest(jarvis):
    long = " ".join(f"Sentence number {i} has exactly seven words." for i in range(40))
    jarvis.read_screen = lambda hwnd, browser=False: {"text": long, "words": 280, "lines": 40, "raw": [], "size": (0, 0)}
    jarvis.handle("read it word for word")
    first = " ".join(said(jarvis)[1:-1])
    assert 80 <= len(first.split()) <= 115 and said(jarvis)[-1] in jarvis.persona.lines["screen_more"] and jarvis.resume is not None
    before = len(said(jarvis))
    jarvis.handle("continue")
    assert "Sentence number 39" in " ".join(said(jarvis)[before + 1:]) and jarvis.resume is None


def test_the_log_never_keeps_what_was_on_the_screen(jarvis):
    jarvis.handle("what's on my screen")
    record = str(jarvis.last)
    assert "largest value" not in record and "max pooling" not in record.lower().replace("searching for max pooling", "")
    assert jarvis.last["result"]["app"] == "Google Chrome" and jarvis.last["reply"].startswith("(described ")


def test_nothing_to_read_and_a_failed_read_are_said_plainly(jarvis):
    jarvis.read_screen = lambda hwnd, browser=False: {"text": "", "words": 0, "lines": 1, "raw": [], "size": (100, 100)}
    jarvis.handle("read this")
    assert said(jarvis)[-1] in [l.format(app="Google Chrome") for l in jarvis.persona.lines["screen_empty"]]

    def broken(hwnd, browser=False):
        raise screen.ScreenError("capture", "no")

    jarvis.read_screen = broken
    jarvis.handle("read this")
    assert said(jarvis)[-1] in jarvis.persona.lines["screen_failed"] and jarvis.last["result"] == {"error": "capture"}


def test_reading_does_not_bring_the_jarvis_screen_up(jarvis, monkeypatch):
    raised = []
    monkeypatch.setattr(jarvis, "start_hud", lambda *a, **k: raised.append(1))
    monkeypatch.setattr(jarvis, "_show_hud_for_briefing", lambda: raised.append(1))
    jarvis.handle("what's on my screen")
    assert raised == []


# ------------------------------------------------------------------ the brain's two new jobs (with a pretend Ollama)
def _brain():
    from jarvis.llm import Brain
    from jarvis.persona import Persona
    from jarvis.settings import load_settings

    brain = Brain(load_settings().llm, Persona())
    brain.ensure_server = lambda: True
    return brain


def test_describe_keeps_two_whole_sentences_and_a_short_topic(monkeypatch):
    import json

    import ollama

    sent = {}

    def fake(**kw):
        sent.update(kw)
        return {"message": {"content": json.dumps({"summary": "You are in a group chat. They want slides. Waiting on you. And a cut off one",
                                                   "topic": "Group slides."})}}

    monkeypatch.setattr(ollama, "chat", fake)
    out = _brain().describe("chat", "WhatsApp", "x" * 5000)
    assert out == {"summary": "You are in a group chat. They want slides.", "topic": "Group slides"}
    assert len(sent["messages"][1]["content"]) == 1300 and sent["options"]["num_ctx"] == 2048 and sent["format"]["required"] == ["summary", "topic"]
    assert "labelled 'them:'" in sent["messages"][0]["content"]


def test_describe_drops_a_topic_that_is_a_sentence(monkeypatch):
    import json

    import ollama

    monkeypatch.setattr(ollama, "chat", lambda **kw: {"message": {"content": json.dumps({"summary": "A page.", "topic": "this is a very long rambling topic that is really a sentence"})}})
    assert _brain().describe("web", "Title", "text")["topic"] == ""


def test_explain_gives_definition_steps_example_takeaway(monkeypatch):
    import json

    import ollama

    monkeypatch.setattr(ollama, "chat", lambda **kw: {"message": {"content": json.dumps({
        "definition": "A thing.", "steps": ["One.", " ", "Two.", "Three.", "Four.", "Five.", "Six."], "example": "1 2\n3 4", "takeaway": "It matters."})}})
    out = _brain().explain("a thing")
    assert out["definition"] == "A thing." and out["steps"] == ["One.", "Two.", "Three.", "Four.", "Five."] and out["example"] == "1 2\n3 4"
    monkeypatch.setattr(ollama, "chat", lambda **kw: {"message": {"content": "not json"}})
    assert _brain().explain("a thing") == {}
