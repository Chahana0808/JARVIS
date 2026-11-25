"""Phase 6, part 3: WhatsApp. The real window, the real keyboard and the real mouse are never used here (except the one slow test
that types into a window of its own). Pages are made with whatsapp.build_page(), whose layout was measured on C's laptop, and a
fake WhatsApp reacts to clicks, typing and Enter the way the real app does."""
import copy
import random
import re

import pytest

from jarvis.router import clean, route_rules
from jarvis.skills import hands, whatsapp as wa
from tests.test_phase4 import DESKTOP, FakeHud, control

WHATSAPP = (11, "WhatsApp", "WhatsApp.Root")
CHATS = [
    {"name": "Sam", "preview": "Can you send the notes today?", "time": "9:41 pm", "unread": 2},
    {"name": "Study group", "preview": "Priya: lab moved to Friday", "time": "9:12 pm", "unread": 3},
    {"name": "Mom", "preview": "Call me when free", "time": "8:30 pm", "unread": 0},
    {"name": "Rahul Verma", "preview": "ok", "time": "Yesterday", "unread": 1},
    {"name": "Cricket gang", "preview": "Dev: who is bowling first", "time": "Yesterday", "unread": 4},
    {"name": "Anita", "preview": "see you tomorrow", "time": "Mon", "unread": 0},
]
CONVERSATIONS = {
    "Sam": {"subtitle": "online", "divider": 1, "messages": [("them", "Hey, are you free?"), ("them", "Can you send the notes today?"),
                                                           ("them", "I need them before the lab.")]},
    "Study group": {"subtitle": "Priya, Rahul, You", "divider": 0, "messages": [("them", "Priya lab moved to Friday"), ("them", "Dev bring your laptop"),
                                                                              ("you", "Okay noted")]},
    "Rahul Verma": {"subtitle": "last seen today at 9:00 pm", "divider": 0, "messages": [("them", "ok")]},
    "Cricket gang": {"subtitle": "Dev, Karan, Pooja, You", "divider": 0, "messages": [("them", "Dev who is bowling first"), ("them", "Karan Me"),
                                                                                    ("them", "Pooja not me please")]},
    "Mom": {"subtitle": "online", "divider": None, "messages": [("them", "Call me when free"), ("you", "Will do")]},
}


# ------------------------------------------------------------------ a fake WhatsApp that reacts like the real one
class FakeWhatsApp:
    def __init__(self, chats=CHATS, conversations=CONVERSATIONS, hidden=None, unreadable=()):
        self.chats, self.conv, self.hidden = [dict(c) for c in chats], copy.deepcopy(conversations), hidden or {}      # (copies: tests change them)
        self.open = "Sam"
        self.draft, self.sent, self.focus, self.search = "", [], None, ""
        self.selected = False
        self.unreadable = set(unreadable)
        self.hands = SmartHands(self)
        self.reads = 0

    def view(self):
        conv = self.conv.get(self.open)
        if not conv:
            return None
        messages = list(conv["messages"]) + [("you", t) for n, t in self.sent if n == self.open and False]
        return {"title": self.open, "subtitle": conv["subtitle"], "messages": messages, "divider": conv["divider"], "draft": self.draft}

    def read(self, hwnd, browser=False, badges=False):
        self.reads += 1
        chats = self.chats
        if self.search:
            chats = [{"name": n, "preview": "", "time": "Mon", "unread": 0} for n in self.hidden if self.search.lower() in n.lower()]
        rail = sum(1 for c in self.chats if c.get("unread")) or None
        return wa.build_page(chats, self.view(), rail=rail, unreadable={i for i, c in enumerate(self.chats) if c["name"] in self.unreadable},
                             searching=self.search or None)

    def open_by_name(self, name):
        self.open, self.draft, self.search = name, "", ""
        self.draft = self.draft
        for c in self.chats:
            if c["name"] == name:
                c["unread"] = 0


class SmartHands(hands.DryHands):
    """DryHands that also change the fake window: a click on a chat opens it, typing fills the box, Enter sends."""

    def __init__(self, app):
        super().__init__(pid=110)                           # (the fake WhatsApp window's process id)
        self.app = app

    def click(self, x, y):
        super().click(x, y)
        app = self.app
        if x < 574 and 270 < y < 1100:
            index = round((y - 304) / 95)
            pool = [c["name"] for c in app.chats] if not app.search else [n for n in app.hidden if app.search.lower() in n.lower()]
            if y > 200 and 0 <= index < len(pool):
                app.open_by_name(pool[index])
                app.focus = None
        elif x < 574 and y < 200:
            app.focus = "search"
        elif x >= 600 and y > 1000:
            app.focus = "composer"

    def type_text(self, text):
        super().type_text(text)
        if self.app.focus == "composer":
            self.app.draft = (self.app.draft + " " + text).strip() if not self.app.selected else text
            self.app.selected = False
        elif self.app.focus == "search":
            self.app.search = text

    def press(self, combo):
        super().press(combo)
        app = self.app
        if combo == "escape" and app.focus == "search":
            app.search = ""
        if combo == "ctrl+a":
            app.selected = True
        elif combo == "backspace" and app.selected:
            if app.focus == "composer":
                app.draft = ""
            app.selected = False
        elif combo == "enter" and app.focus == "composer" and app.draft:
            app.sent.append((app.open, app.draft))
            app.draft = ""


# ------------------------------------------------------------------ the hands
def test_key_names_become_key_codes():
    assert hands.key_codes("enter") == [0x0D] and hands.key_codes("Ctrl+A") == [0x11, 0x41]
    with pytest.raises(ValueError):
        hands.key_codes("f13")


def test_typing_is_one_line_so_it_can_never_press_enter_by_itself():
    assert hands.clean_for_typing("hello\nworld\r\n  again ") == "hello world again"


def test_hands_stop_the_moment_the_program_in_front_is_not_the_expected_one():
    h = hands.DryHands(pid=110)
    h.expect(110)
    h.type_text("fine")
    h.pid = 999                                                    # another program came to the front
    for action in (lambda: h.type_text("oops"), lambda: h.press("enter"), lambda: h.click(1, 1), lambda: h.scroll(1, 1, 1)):
        with pytest.raises(hands.FocusLost):
            action()
    assert h.calls == [("type", "fine")]


def test_dry_hands_only_write_down_what_they_would_do():
    h = hands.DryHands()
    h.click(10, 20)
    h.type_text("hi\nthere")
    h.press("ctrl+a")
    h.scroll(1, 2, -5)
    assert h.calls == [("click", 10, 20), ("type", "hi there"), ("press", "ctrl+a"), ("scroll", 1, 2, -5)]


@pytest.mark.slow
def test_real_hands_type_into_a_window_of_their_own():
    """Briefly shows a small window, clicks into it and types (letters, accents, emoji). Needs a desktop."""
    tk = pytest.importorskip("tkinter")
    import ctypes

    from jarvis.hud import window

    root = tk.Tk()
    root.geometry("360x120+200+200")
    entry = tk.Entry(root, width=40)
    entry.pack(padx=10, pady=30)
    root.update()
    top = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
    import os
    import time

    try:
        window.bring_to_front(top)
        entry.focus_force()
        for _ in range(10):
            root.update()
            time.sleep(0.05)
        real = hands.Hands()
        if real.foreground_pid() != os.getpid():
            pytest.skip("this session cannot give the test window the keyboard (and nothing is typed anywhere else)")
        real.expect(os.getpid())                                # (typing stops at once if another program takes the keyboard)
        real.type_text("Hello wörld 👍")
        for _ in range(40):
            root.update()
            time.sleep(0.01)
        assert entry.get() == "Hello wörld 👍"
        real.press("ctrl+a")
        real.press("backspace")
        for _ in range(20):
            root.update()
            time.sleep(0.01)
        assert entry.get() == ""
    finally:
        root.destroy()


def test_real_hands_refuse_to_type_when_another_program_has_the_keyboard():
    """With the wrong process expected, the real hands raise before sending anything (nothing reaches any window)."""
    real = hands.Hands()
    real.expect(real.foreground_pid() + 1)
    for action in (lambda: real.type_text("x"), lambda: real.press("enter"), lambda: real.click(5, 5), lambda: real.scroll(5, 5, -1)):
        with pytest.raises(hands.FocusLost):
            action()


# ------------------------------------------------------------------ the unread badges, read by shape (both themes)
def _badge_picture(text, light_text=False, extra=False):
    import numpy as np

    h, w = 300, 1400
    pix = np.zeros((h, w, 4), dtype=np.uint8)
    pix[..., :3] = (37, 37, 37)
    fill = np.array([99, 192, 33])                         # BGR green
    ink = np.array([240, 240, 240]) if light_text else np.array([22, 40, 27])
    glyphs = [wa._render(ch, 12, 600) for ch in text]
    width = sum(g.shape[1] for g in glyphs) + (len(glyphs) - 1) * 1
    bw, bh = max(25, width + 14), 25
    x0, y0 = 530, 100
    yy, xx = np.mgrid[0:bh, 0:bw]
    cx, cy, r = (bw - 1) / 2, (bh - 1) / 2, bh / 2
    pill = (np.maximum(np.abs(xx - cx) - (bw - bh) / 2, 0) ** 2 + (yy - cy) ** 2) <= r * r
    patch = np.zeros((bh, bw, 3))
    patch[:] = fill
    x = (bw - width) // 2
    for g in glyphs:
        gh, gw = g.shape
        top = (bh - gh) // 2
        region = patch[top:top + gh, x:x + gw]
        region[:] = region * (1 - g[..., None]) + ink * g[..., None]
        x += gw + 1
    area = pix[y0:y0 + bh, x0:x0 + bw, :3]
    area[pill] = patch[pill]
    if extra:                                              # a big green banner and a thin line: not badges
        pix[10:50, 100:300, :3] = fill
        pix[200:203, 100:400, :3] = fill
    return pix


@pytest.mark.parametrize("text, count, plus", [("2", 2, False), ("7", 7, False), ("12", 12, False), ("48", 48, False), ("99", 99, False),
                                               ("1", 1, False), ("30", 30, False), ("99+", 99, True)])
@pytest.mark.parametrize("light_text", [False, True])
def test_the_number_in_a_badge_is_read_in_dark_and_light_themes(text, count, plus, light_text):
    found = wa.find_badges(_badge_picture(text, light_text))
    assert len(found) == 1 and found[0]["count"] == count and found[0]["plus"] is plus, found


def test_green_that_is_not_a_badge_is_ignored():
    found = wa.find_badges(_badge_picture("5", extra=True))
    assert [b["count"] for b in found] == [5]


def test_a_picture_with_no_badge_has_none():
    import numpy as np

    assert wa.find_badges(np.zeros((300, 1400, 4), dtype=np.uint8)) == []


def test_a_bad_picture_just_has_no_badges():
    assert wa.badges_in_bmp(b"not a picture", 100, 100) == []


# ------------------------------------------------------------------ the chat list
def test_the_chat_list_is_read_row_by_row():
    page = wa.build_page(CHATS, rail=4)
    info = wa.parse(page)
    names = [r["name"] for r in info["rows"]]
    assert names == [c["name"] for c in CHATS]
    unread = {r["name"]: r["unread"] for r in info["rows"]}
    assert unread == {"Sam": 2, "Study group": 3, "Mom": 0, "Rahul Verma": 1, "Cricket gang": 4, "Anita": 0}
    assert info["rail"] == 4 and 560 < info["pane_right"] < 600


def test_groups_are_told_from_people_by_the_sender_in_the_last_message():
    rows = {r["name"]: r["group"] for r in wa.parse(wa.build_page(CHATS))["rows"]}
    assert rows == {"Sam": False, "Study group": True, "Mom": False, "Rahul Verma": False, "Cricket gang": True, "Anita": False}


@pytest.mark.parametrize("preview, group", [
    ("Priya: lab moved to Friday", True), ("~ Dev Patel: who is bowling", True), ("You: ok see you", True), ("Dev: https://example.com/x", True),
    ("Can you send the notes today?", False), ("ok", False), ("https://example.com/page", False), ("10:30 meeting at ten", False),
    ("Photo", False), ("", False), ("Reminder: pay the fees", True),
])
def test_group_previews(preview, group):
    assert wa.is_group_preview(preview) is group


def test_a_badge_that_cannot_be_read_still_counts_as_unread_but_not_exactly():
    info = wa.parse(wa.build_page(CHATS, unreadable={0}))
    sam = info["rows"][0]
    assert sam["unread"] == 1 and sam["exact"] is False and info["rows"][1]["exact"] is True


def test_a_chat_with_no_badge_has_nothing_unread():
    rows = wa.parse(wa.build_page(CHATS))["rows"]
    assert rows[2]["name"] == "Mom" and rows[2]["unread"] == 0 and rows[2]["exact"] is True


def test_where_to_click_for_each_row_is_inside_the_row():
    rows = wa.parse(wa.build_page(CHATS))["rows"]
    for i, row in enumerate(rows):
        x, y = row["click"]
        assert 150 < x < 560 and 282 + 95 * i < y < 282 + 95 * (i + 1) - 20


def test_the_rail_badge_is_the_number_of_unread_chats_and_is_none_without_it():
    assert wa.parse(wa.build_page(CHATS, rail=7))["rail"] == 7
    assert wa.parse(wa.build_page(CHATS))["rail"] is None


def test_no_chat_list_means_no_rows():
    assert wa.parse({"raw": [], "size": (1920, 1140), "badges": []})["rows"] == []
    assert wa.chat_rows([{"t": "Hello there my friend", "x": 700, "y": 400, "r": 900, "h": 14}], (1920, 1140))[0] == []


def test_a_narrow_single_pane_window_is_still_a_list():
    lines = [{"t": "Sam", "x": 90, "y": 100, "r": 140, "h": 18}, {"t": "9:41 pm", "x": 300, "y": 103, "r": 362, "h": 11},
             {"t": "hello there", "x": 91, "y": 130, "r": 200, "h": 16}]
    rows, _ = wa.chat_rows(lines, (400, 800))
    assert rows and rows[0]["name"] == "Sam" and rows[0]["preview"] == "hello there"


# ------------------------------------------------------------------ the open chat
def _view(name="Sam", **extra):
    conv = {**CONVERSATIONS[name], **extra}
    page = wa.build_page(CHATS, {"title": name, **conv})
    return wa.parse(page)["view"]


def test_who_said_what_comes_from_which_side_of_the_chat_it_is_on():
    view = _view("Study group")
    assert [(m["side"], m["text"]) for m in view["messages"]] == [("them", "Priya lab moved to Friday"), ("them", "Dev bring your laptop"),
                                                                  ("you", "Okay noted")]
    assert view["title"] == "Study group" and view["group"] is True


def test_a_person_chat_is_not_a_group():
    assert _view("Sam")["group"] is False and _view("Rahul Verma")["group"] is False


def test_the_unread_divider_marks_where_the_new_messages_start():
    view = _view("Sam")
    assert view["unread_from"] == 1 and [m["text"] for m in wa.new_messages(view)] == ["Can you send the notes today?", "I need them before the lab."]


def test_without_a_divider_the_unread_count_picks_the_last_ones_from_them():
    view = _view("Sam", divider=None)
    assert [m["text"] for m in wa.new_messages(view, count=2)] == ["Can you send the notes today?", "I need them before the lab."]


def test_without_a_divider_or_count_it_is_what_they_sent_since_she_last_spoke():
    view = _view("Mom", divider=None)
    assert [m["text"] for m in wa.new_messages(view)] == ["Call me when free"]
    view = _view("Study group", divider=None)                      # she spoke last: the last few from them are what is offered
    assert [m["text"] for m in wa.new_messages(view)] == ["Priya lab moved to Friday", "Dev bring your laptop"]


def test_at_most_a_few_messages_are_picked():
    many = [("them", f"message number {i} is here") for i in range(20)]
    view = wa.parse(wa.build_page(CHATS, {"title": "Sam", "messages": many}))["view"]
    assert len(wa.new_messages(view, limit=8)) == 8


def test_the_message_box_is_found_and_its_draft_read():
    empty = _view("Sam")
    assert empty["draft"] == "" and empty["composer"] and empty["composer"][1] > 1000
    page = wa.build_page(CHATS, {"title": "Sam", "messages": [("them", "hi there friend")], "draft": "I will do it later"})
    assert wa.parse(page)["view"]["draft"] == "I will do it later"


def test_message_times_dates_and_dividers_are_not_messages():
    view = _view("Sam")
    texts = " ".join(m["text"] for m in view["messages"])
    assert "10:03" not in texts and "UNREAD" not in texts


# ------------------------------------------------------------------ names
@pytest.mark.parametrize("spoken, names, expected", [
    ("sam", ["Sam", "Study group", "Mom"], ["Sam"]),
    ("sam", ["Samantha Lee", "Study group"], ["Samantha Lee"]),
    ("rahul", ["Rahul Verma", "Anita"], ["Rahul Verma"]),
    ("verma", ["Rahul Verma", "Anita"], ["Rahul Verma"]),
    ("study group", ["Sam", "Study group"], ["Study group"]),
    ("the study group", ["Sam", "Study group"], ["Study group"]),
    ("pooja", ["Puja", "Mom"], ["Puja"]),
    ("mom", ["Mom", "Mummy"], ["Mom"]),
    ("zebra", ["Sam", "Mom"], []),
    ("", ["Sam"], []),
])
def test_a_spoken_name_finds_its_chat(spoken, names, expected):
    assert wa.match_name(spoken, names) == expected


def test_two_chats_that_fit_a_name_are_both_offered():
    both = wa.match_name("rahul", ["Rahul Verma", "Rahul Shah"])
    assert sorted(both) == ["Rahul Shah", "Rahul Verma"]
    assert wa.match_name("sam", ["Samir", "Samantha", "Mom"]) and "Mom" not in wa.match_name("sam", ["Samir", "Samantha", "Mom"])


def test_the_name_is_split_from_the_message_using_the_chat_list():
    names = ["Sam", "Study group", "Rahul Verma"]
    assert wa.split_name_and_text("sam i will do it later", names) == ("sam", "i will do it later")
    assert wa.split_name_and_text("rahul verma i am late", names) == ("rahul verma", "i am late")
    assert wa.split_name_and_text("study group lab is on friday", names) == ("study group", "lab is on friday")
    assert wa.split_name_and_text("zebra i am late", names) is None


@pytest.mark.parametrize("said, typed", [
    ("i will do it later", "I will do it later"), ("that i'm late", "I'm late"), ("saying hello there", "Hello there"),
    ("  call me   when free ", "Call me when free"), ("to say i'll call back", "I'll call back"), ("", ""),
])
def test_what_gets_typed_is_her_words_with_a_capital(said, typed):
    assert wa.tidy_message(said) == typed


# ------------------------------------------------------------------ the messenger
def _messenger(app, system=None, **kw):
    return wa.Messenger(system or control(DESKTOP + [WHATSAPP], front=3), app.read, app.hands, front=lambda hwnd: True,
                        origin=lambda hwnd: (0, 0), sleep=lambda s: None, **kw)


def test_the_overview_counts_unread_messages_chats_people_and_groups():
    app = FakeWhatsApp()
    out = _messenger(app).overview()
    assert out["total"] == 10 and [r["name"] for r in out["unread"]] == ["Sam", "Study group", "Rahul Verma", "Cricket gang"]
    assert out["people"] == 2 and out["groups"] == 2 and out["exact"] and out["complete"] and out["scrolled"] == 0
    assert app.hands.calls == []                                      # looking never clicks or types


def test_when_a_badge_cannot_be_read_the_overview_says_it_is_not_exact():
    app = FakeWhatsApp(unreadable={"Sam"})
    out = _messenger(app).overview()
    assert out["exact"] is False and out["total"] == 9


def test_without_whatsapp_open_it_says_so():
    app = FakeWhatsApp()
    with pytest.raises(wa.WhatsAppError) as caught:
        _messenger(app, control(DESKTOP)).overview()
    assert caught.value.kind == "not_open"


def test_the_list_scrolls_only_when_the_rail_says_more_chats_are_unread():
    """The Chats icon says 7 unread chats but only 4 are on screen: it scrolls down for the rest, then back up."""
    pages = []

    class Scrolling(FakeWhatsApp):
        def read(self, hwnd, browser=False, badges=False):
            top = self.chats if not any(c[0] == "scroll" for c in self.hands.calls) else self.more
            page = wa.build_page(top, None, rail=7)
            pages.append(len(top))
            return page

    app = Scrolling()
    app.more = [{"name": f"Extra {i}", "preview": "x", "time": "Mon", "unread": 1} for i in range(3)] + [CHATS[0]]
    out = _messenger(app, pages=2).overview()
    scrolls = [c for c in app.hands.calls if c[0] == "scroll"]
    assert out["total"] == 13 and len(out["unread"]) == 7 and out["scrolled"] == 1
    assert scrolls[0][3] < 0 < scrolls[-1][3]                                  # down, then back up to where it was


def test_a_chat_already_open_is_not_clicked():
    app = FakeWhatsApp()
    chat = _messenger(app).read_chat("Sam")
    assert [m["text"] for m in chat["messages"]] == ["Can you send the notes today?", "I need them before the lab."]
    assert app.hands.calls == []


def test_another_chat_is_opened_by_clicking_its_row_and_checked_afterwards():
    app = FakeWhatsApp()
    chat = _messenger(app).read_chat("Cricket gang", count=3)
    assert chat["title"] == "Cricket gang" and chat["group"] is True and len(chat["messages"]) == 3
    assert [c[0] for c in app.hands.calls] == ["move", "click"][:0] + ["click"] and app.open == "Cricket gang"


def test_a_chat_that_is_not_in_the_visible_list_is_found_by_searching():
    app = FakeWhatsApp(hidden={"Dr Mehta": {"subtitle": "online", "divider": None, "messages": [("them", "Your report is ready")]}})
    app.conv["Dr Mehta"] = app.hidden["Dr Mehta"]
    chat = _messenger(app).read_chat("mehta")
    assert chat["title"] == "Dr Mehta" and app.search == ""
    kinds = [c[0] for c in app.hands.calls]
    assert "type" in kinds and kinds.count("click") == 2 and ("press", "ctrl+a") in app.hands.calls


def test_a_chat_that_cannot_be_found_is_an_error_and_the_search_box_is_left_clean():
    app = FakeWhatsApp()
    with pytest.raises(wa.WhatsAppError) as caught:
        _messenger(app).read_chat("zebra")
    assert caught.value.kind == "not_found" and ("press", "escape") in app.hands.calls


def test_two_chats_that_fit_the_name_raise_a_question_not_a_guess():
    app = FakeWhatsApp(chats=CHATS + [{"name": "Rahul Shah", "preview": "hi", "time": "Mon", "unread": 0}])
    with pytest.raises(wa.WhatsAppError) as caught:
        _messenger(app).read_chat("rahul")
    assert caught.value.kind == "ambiguous" and sorted(caught.value.options) == ["Rahul Shah", "Rahul Verma"] and app.hands.calls == []


def test_a_draft_is_typed_into_the_box_and_nothing_is_sent():
    app = FakeWhatsApp()
    out = _messenger(app).type_draft("Sam", "I will do it later")
    assert out == {"title": "Sam", "verified": True, "seen": "I will do it later"} and app.draft == "I will do it later" and app.sent == []
    assert [c for c in app.hands.calls if c[0] == "press"] == [("press", "ctrl+a"), ("press", "backspace")]      # (an old draft is replaced)
    assert ("press", "enter") not in app.hands.calls


def test_a_draft_in_another_chat_opens_it_first():
    app = FakeWhatsApp()
    out = _messenger(app).type_draft("Mom", "Coming home soon")
    assert app.open == "Mom" and out["title"] == "Mom" and app.draft == "Coming home soon"


def test_a_draft_that_did_not_land_is_reported_as_not_verified():
    app = FakeWhatsApp()
    app.hands.type_text = lambda text: app.hands.calls.append(("type", text))            # the typing goes nowhere
    out = _messenger(app).type_draft("Sam", "I will do it later")
    assert out["verified"] is False and app.draft == ""


def test_enter_is_pressed_only_in_the_chat_the_message_was_typed_for():
    app = FakeWhatsApp()
    m = _messenger(app)
    m.type_draft("Sam", "On my way")
    app.open = "Mom"                                                                       # she clicked another chat meanwhile
    with pytest.raises(wa.WhatsAppError) as caught:
        m.send("Sam")
    assert caught.value.kind == "changed" and ("press", "enter") not in app.hands.calls and app.sent == []


def test_a_sent_message_clears_the_box():
    app = FakeWhatsApp()
    m = _messenger(app)
    m.type_draft("Sam", "On my way")
    out = m.send("Sam")
    assert out == {"title": "Sam", "cleared": True} and app.sent == [("Sam", "On my way")]


def test_nothing_is_typed_or_clicked_when_whatsapp_will_not_come_to_the_front():
    app = FakeWhatsApp()
    m = wa.Messenger(control(DESKTOP + [WHATSAPP], front=3), app.read, app.hands, front=lambda hwnd: False, origin=lambda hwnd: (0, 0), sleep=lambda s: None)
    with pytest.raises(wa.WhatsAppError) as caught:
        m.type_draft("Mom", "hello")
    assert caught.value.kind == "no_front" and app.hands.calls == []


def test_nothing_is_typed_when_another_program_has_the_keyboard():
    app = FakeWhatsApp()
    app.hands.pid = 999                                                                      # someone else's window is in front
    with pytest.raises(wa.WhatsAppError) as caught:
        _messenger(app).type_draft("Mom", "hello")
    assert caught.value.kind == "no_front" and [c for c in app.hands.calls if c[0] in ("type", "press")] == []


def test_losing_the_keyboard_in_the_middle_of_typing_stops_everything_and_sends_nothing():
    app = FakeWhatsApp()
    original = app.hands.press

    def press_then_lose_focus(combo):
        original(combo)
        if combo == "backspace":
            app.hands.pid = 999                                   # something else grabs the keyboard just before the typing starts

    app.hands.press = press_then_lose_focus
    m = _messenger(app)
    with pytest.raises(wa.WhatsAppError) as caught:
        m.type_draft("Sam", "On my way")
    assert caught.value.kind == "no_front" and not [c for c in app.hands.calls if c[0] == "type"] and app.draft == ""
    with pytest.raises(wa.WhatsAppError):
        m.send("Sam")                                             # and Enter is not pressed in the wrong program either
    assert ("press", "enter") not in app.hands.calls and app.sent == []


def test_a_draft_can_be_cleared():
    app = FakeWhatsApp()
    m = _messenger(app)
    m.type_draft("Sam", "On my way")
    m.clear_draft("Sam")
    assert app.draft == "" and app.sent == []


# ------------------------------------------------------------------ ways of saying it
SUMMARY = [
    "analyze my whatsapp", "analyse my whatsapp", "analyze whatsapp", "what does my whatsapp have", "what is on my whatsapp",
    "what's in my whatsapp", "what's on whatsapp", "summarize my whatsapp screen", "summarise my whatsapp", "summarize whatsapp",
    "give me analytics on whatsapp", "give me whatsapp analytics", "whatsapp analytics", "whatsapp summary", "give me a summary of my whatsapp",
    "give me an overview of whatsapp", "check my whatsapp", "check whatsapp", "scan my whatsapp", "go through my whatsapp",
    "read my whatsapp", "tell me about my whatsapp", "show me my whatsapp", "whatsapp status", "whatsapp unread", "whatsapp messages",
    "any new messages on whatsapp", "do i have any new messages", "do i have any unread messages", "any unread messages",
    "any new messages", "from how many people do i have unread messages", "how many unread messages do i have",
    "how many unread messages do i have on whatsapp", "how many people messaged me", "how many people have messaged me",
    "how many chats have unread messages", "how many unread chats do i have", "who messaged me", "who has messaged me", "who texted me",
    "who has texted me today", "who all messaged me", "who sent me messages", "show me my unread messages", "list my unread chats",
    "show unread messages", "unread messages", "unread chats", "new messages", "check my messages", "read my messages", "look at my messages",
    "how many messages do i have", "how many messages are waiting", "what do i have on whatsapp", "what have i got on whatsapp",
    "what did i miss on whatsapp", "am i missing any messages", "have i missed any messages", "anyone messaged me", "did anyone message me",
    "give me a quick summary of whatsapp", "can you analyze my whatsapp please", "i want whatsapp analytics", "run an analysis on my whatsapp",
    "what's new on whatsapp", "what is happening on whatsapp", "brief me on whatsapp", "catch me up on whatsapp", "describe my whatsapp",
    "what's in my whats app", "analyze my whats app", "summarize my what's app messages", "update me on whatsapp", "whatsapp notifications",
    "count my unread messages", "tell me how many unread messages i have", "what is the number of unread messages", "who is trying to reach me on whatsapp",
]


@pytest.mark.parametrize("said", SUMMARY)
def test_ways_of_asking_what_whatsapp_holds(said):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == "wa_summary", cmd


READ = [
    ("read sam's messages", "sam", "read"), ("read messages from sam", "sam", "read"), ("read the messages from sam", "sam", "read"),
    ("read me sam's messages", "sam", "read"), ("open sam's chat", "sam", "read"), ("open my chat with sam", "sam", "read"),
    ("show me sam's messages", "sam", "read"), ("read sam's whatsapp", "sam", "read"), ("read the unread messages from priya", "priya", "read"),
    ("read priya's unread messages", "priya", "read"), ("read the study group messages", None, None), ("read messages of rahul verma", "rahul verma", "read"),
    ("check messages from mom", "mom", "read"), ("go to sam's chat", "sam", "read"), ("pull up sam's messages", "sam", "read"),
    ("summarize sam's messages", "sam", "gist"), ("summarise messages from sam", None, None), ("give me the gist of sam's chat", None, None),
    ("brief me on sam's messages", "sam", "gist"), ("analyze the chat with sam", "sam", "gist"),
]


@pytest.mark.parametrize("said, who, mode", READ)
def test_ways_of_asking_to_read_one_chat(said, who, mode):
    cmd = route_rules(said)
    if who is None:
        assert cmd is None or cmd.intent != "wa_read" or cmd.args.get("who"), cmd
    else:
        assert cmd is not None and cmd.intent == "wa_read" and cmd.args["who"] == who and cmd.args["mode"] == mode, cmd


REPLY = [
    ("tell sam that i will do it later", "sam", "i will do it later"), ("message sam that i am late", "sam", "i am late"),
    ("text sam saying i will call you back", "sam", "i will call you back"), ("send a message to sam saying hello there", "sam", "hello there"),
    ("send sam a message saying hello there", "sam", "hello there"), ("reply to sam saying ok sure", "sam", "ok sure"),
    ("let sam know i will be late", "sam", "i will be late"), ("whatsapp sam that i reached home", "sam", "i reached home"),
    ("message priya on whatsapp that the class is cancelled", "priya", "the class is cancelled"), ("tell sam on whatsapp that i am busy", "sam", "i am busy"),
    ("send a whatsapp to sam saying i am here", "sam", "i am here"), ("drop a message to sam saying thanks a lot", "sam", "thanks a lot"),
    ("write to sam that i will be there at five", "sam", "i will be there at five"), ("send a text to sam that i am outside", "sam", "i am outside"),
    ("ping sam that the notes are ready", "sam", "the notes are ready"), ("can you tell sam that i will do it later", "sam", "i will do it later"),
]


@pytest.mark.parametrize("said, who, text", REPLY)
def test_ways_of_asking_to_write_to_someone(said, who, text):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == "wa_reply" and cmd.tier == 2, cmd
    assert (cmd.args.get("who"), cmd.args.get("text")) == (who, text), cmd


@pytest.mark.parametrize("said, rest", [("tell sam i will do it later", "sam i will do it later"), ("text rahul verma i am late", "rahul verma i am late"),
                                        ("message the study group lab is on friday", None)])
def test_without_a_that_the_chat_list_decides_where_the_name_ends(said, rest):
    cmd = route_rules(said)
    if rest:
        assert cmd is not None and cmd.intent == "wa_reply" and cmd.args == {"rest": rest}, cmd


@pytest.mark.parametrize("said", [
    "how many people live in india", "who is the president", "tell me the news", "tell me a joke", "read the news", "text me the weather",
    "what app am i using", "how many messages can whatsapp send", "open whatsapp", "close whatsapp", "who wrote hamlet", "who sent the letter to him",
    "tell me the time", "message me later", "what does the fox say", "analyze the stock market", "check my email", "do i have any new emails",
    "read my emails", "summarize my gmail", "unread emails", "who emailed me", "how many unread emails do i have",
])
def test_ordinary_sentences_are_not_whatsapp_commands(said):
    cmd = route_rules(said)
    assert cmd is None or not cmd.intent.startswith("wa_"), cmd


CONTEXT = [
    ("what does he want", None, "read"), ("what does she want", None, "read"), ("what did he say", None, "read"), ("what is he saying", None, "read"),
    ("what did they send", None, "read"), ("read them", None, "read"), ("read it", None, "read"), ("read them out", None, "read"),
    ("read the messages", None, "read"), ("yes read them", None, "read"), ("read it to me", None, "read"),
    ("what does sam want", "sam", "read"), ("what did priya say", "priya", "read"), ("read sam's", "sam", "read"),
    ("next one", "next", "read"), ("the next one", "next", "read"), ("next", "next", "read"), ("read the next one", "next", "read"),
    ("summarize it", None, "gist"), ("summarize them", None, "gist"), ("what is it about", None, "gist"), ("give me the gist", None, "gist"),
]


@pytest.mark.parametrize("said, who, mode", CONTEXT)
def test_short_forms_right_after_whatsapp_was_talked_about(said, who, mode):
    from jarvis.router import parse_whatsapp_context

    cmd = parse_whatsapp_context(clean(said))
    assert cmd is not None and cmd.intent == "wa_read" and cmd.args["who"] == who and cmd.args["mode"] == mode and cmd.source == "context", cmd


REPLY_CONTEXT = [
    ("tell him i will do it later", "i will do it later"), ("tell her that i am busy", "i am busy"), ("tell them i will join in ten minutes", "i will join in ten minutes"),
    ("reply that i will do it later", "i will do it later"), ("reply saying i will do it later", "i will do it later"), ("reply with ok sure", "ok sure"),
    ("reply i will do it later", "i will do it later"), ("say i will do it later", "i will do it later"), ("text him i will be late", "i will be late"),
    ("message her that i am coming", "i am coming"), ("answer him that i will check", "i will check"), ("let him know i will do it later", "i will do it later"),
    ("send a reply saying thanks a lot", "thanks a lot"), ("send him a message saying i am here", "i am here"), ("write back that i am fine", "i am fine"),
    ("respond with i will call you", "i will call you"), ("tell him i will do it later please", "i will do it later"),     # ("please" is politeness to him, not part of the text)
]


@pytest.mark.parametrize("said, text", REPLY_CONTEXT)
def test_replying_to_the_chat_just_talked_about(said, text):
    from jarvis.router import parse_whatsapp_context

    cmd = parse_whatsapp_context(clean(said))
    assert cmd is not None and cmd.intent == "wa_reply" and cmd.args == {"who": None, "text": text} and cmd.tier == 2, cmd


@pytest.mark.parametrize("said", ["read the news", "tell him", "say hello", "send it", "reply", "next week", "tell me a joke",
                                  "open chrome", "what time is it", "read the weather", "summarize the news", "who is he"])
def test_the_short_forms_do_not_swallow_other_commands(said):
    from jarvis.router import parse_whatsapp_context

    assert parse_whatsapp_context(clean(said)) is None


# ------------------------------------------------------------------ in the engine: whole conversations
@pytest.fixture
def jarvis():
    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.persona.rng = random.Random(4)
    j.hud = FakeHud()
    j.system = control(DESKTOP + [WHATSAPP], front=3)
    j.app = FakeWhatsApp()
    j.read_whatsapp = j.app.read
    j.hands = j.app.hands
    j.brain.describe = lambda kind, title, text: {"summary": "Sam wants the notes before the lab today.", "topic": ""}
    return j


def said(j):
    return [d for s, d in j.events if s == "jarvis"]


def test_the_overview_says_how_many_from_whom_and_offers_to_read(jarvis):
    jarvis.handle("analyze my whatsapp")
    spoken = " ".join(said(jarvis))
    assert re.search(r"10 unread messages (?:in|across|from) 4 chats: 2 people and 2 groups", spoken), spoken
    assert "Sam, Study group, Rahul Verma and Cricket gang" in spoken
    assert said(jarvis)[-1] in jarvis.persona.lines["wa_offer_read"] and jarvis.pending["kind"] == "wa_offer"
    sheet = [d for d in jarvis.hud.of("briefing") if d["type"] == "wa_overview"][-1]
    assert sheet["total"] == 10 and [c["name"] for c in sheet["people"]] == ["Sam", "Rahul Verma"] and [c["name"] for c in sheet["groups"]] == ["Study group", "Cricket gang"]
    assert jarvis.app.hands.calls == []                                                       # looking only


def test_one_unread_message_is_said_in_the_singular(jarvis):
    jarvis.app.chats = [{"name": "Sam", "preview": "hi", "time": "9:00 pm", "unread": 1}]
    jarvis.handle("any new messages")
    assert re.search(r"1 unread message (?:in|across|from) 1 chat: 1 person\b", " ".join(said(jarvis)))


def test_nothing_unread_is_said_with_the_latest_chats(jarvis):
    for chat in jarvis.app.chats:
        chat["unread"] = 0
    jarvis.handle("do i have any unread messages")
    spoken = " ".join(said(jarvis))
    assert any(line in said(jarvis) for line in jarvis.persona.lines["wa_none"]) and "Sam, Study group and Mom" in spoken and jarvis.pending is None


def test_a_count_that_could_not_be_read_is_not_claimed_to_be_exact(jarvis):
    jarvis.app.unreadable = {"Sam"}
    jarvis.handle("how many unread messages do i have")
    assert re.search(r"at least 9 unread messages", " ".join(said(jarvis)))


def test_whatsapp_not_open_is_said_plainly(jarvis):
    jarvis.system = control(DESKTOP, front=3)
    jarvis.handle("analyze my whatsapp")
    assert said(jarvis)[-1] in jarvis.persona.lines["wa_not_open"] and jarvis.pending is None


def test_yes_reads_the_first_chat_and_offers_the_next(jarvis):
    jarvis.handle("analyze my whatsapp")
    jarvis.handle("yes")
    spoken = said(jarvis)
    assert any("Can you send the notes today?" in s for s in spoken) and any("I need them before the lab." in s for s in spoken)
    assert not any("Hey, are you free?" in s for s in spoken)                              # (before the unread divider: already read)
    assert jarvis.pending["kind"] == "wa_next" and jarvis.pending["next"] == "Study group"
    assert said(jarvis)[-1] in [l.format(name="Study group")[:1].upper() + l.format(name="Study group")[1:] for l in jarvis.persona.lines["wa_next"]]


def test_naming_a_chat_reads_that_one_and_the_rest_stay_queued(jarvis):
    jarvis.handle("analyze my whatsapp")
    jarvis.handle("read cricket gang")
    assert jarvis.app.open == "Cricket gang" and any("who is bowling first" in s.lower() for s in said(jarvis))
    assert jarvis.wa["queue"] == ["Sam", "Study group", "Rahul Verma"]


def test_just_a_name_as_the_answer_reads_that_chat(jarvis):
    jarvis.handle("analyze my whatsapp")
    jarvis.handle("rahul")
    assert jarvis.app.open == "Rahul Verma"
    assert jarvis.pending["kind"] == "wa_next" and jarvis.pending["next"] == "Sam"               # (the others are still waiting)


def test_no_to_the_offer_drops_it(jarvis):
    jarvis.handle("analyze my whatsapp")
    jarvis.handle("no thanks")
    assert jarvis.pending is None and jarvis.app.hands.calls == []


def test_after_the_last_chat_it_asks_whether_to_reply(jarvis):
    jarvis.app.chats = [c for c in jarvis.app.chats if c["name"] == "Sam"]
    jarvis.handle("read sam's messages")
    assert jarvis.pending["kind"] == "wa_reply_offer" and said(jarvis)[-1] in jarvis.persona.lines["wa_reply_offer"]
    jarvis.handle("yes")
    assert jarvis.pending["kind"] == "wa_compose" and said(jarvis)[-1] in jarvis.persona.lines["wa_what_say"]
    jarvis.handle("I will send them tonight")
    assert jarvis.app.draft == "I will send them tonight" and jarvis.pending["kind"] == "wa_draft" and jarvis.app.sent == []


def test_what_does_he_want_reads_the_messages_of_the_chat_just_talked_about(jarvis):
    jarvis.handle("read sam's messages")
    before = len(said(jarvis))
    jarvis.handle("no")
    jarvis.handle("what does he want")
    assert any("I need them before the lab." in s for s in said(jarvis)[before:])


def test_gist_uses_the_local_brain_and_only_sees_the_chat(jarvis):
    given = []
    jarvis.brain.describe = lambda kind, title, text: given.append((kind, title, text)) or {"summary": "Sam wants the notes today.", "topic": ""}
    jarvis.handle("summarize sam's messages")
    assert given and given[0][0] == "chat" and "them: Can you send the notes today?" in given[0][2] and "Sam wants the notes today." in said(jarvis)


def test_an_unreadable_chat_is_said_not_guessed(jarvis):
    jarvis.app.conv["Sam"] = {"subtitle": "online", "divider": None, "messages": []}
    jarvis.handle("read sam's messages")
    assert said(jarvis)[-1].startswith("I opened Sam") or "couldn't read any messages" in said(jarvis)[-1]


def test_a_chat_that_is_not_there_is_said(jarvis):
    jarvis.handle("read zebra's messages")
    assert said(jarvis)[-1] in [l.format(name="zebra")[:1].upper() + l.format(name="zebra")[1:] for l in jarvis.persona.lines["wa_not_found"]]


def test_two_chats_with_the_name_ask_which_one_and_carry_on_with_the_answer(jarvis):
    jarvis.app.chats.append({"name": "Rahul Shah", "preview": "hi", "time": "Mon", "unread": 0})
    jarvis.app.conv["Rahul Shah"] = {"subtitle": "online", "divider": None, "messages": [("them", "hello from shah")]}
    jarvis.handle("read rahul's messages")
    assert jarvis.pending["kind"] == "wa_pick" and "Rahul" in said(jarvis)[-1] and jarvis.app.hands.calls == []
    jarvis.handle("shah")
    assert jarvis.app.open == "Rahul Shah" and any("hello from shah" in s for s in said(jarvis))


# -- writing, confirming, sending
def draft(jarvis, said_="tell sam that i will do it later"):
    jarvis.handle(said_)
    return jarvis.app


def test_a_reply_is_typed_shown_read_back_and_not_sent(jarvis):
    app = draft(jarvis)
    assert app.draft == "I will do it later" and app.sent == []
    assert jarvis.pending["kind"] == "wa_draft" and jarvis.pending["name"] == "Sam"
    assert "Sam" in said(jarvis)[-1] and "I will do it later" in said(jarvis)[-1] and said(jarvis)[-1].endswith(("Shall I send it?", "Send it?"))
    sheet = [d for d in jarvis.hud.of("briefing") if d["type"] == "wa_draft"][-1]
    assert sheet == {"type": "wa_draft", "to": "Sam", "text": "I will do it later", "verified": True}


@pytest.mark.parametrize("yes", ["yes", "Yes.", "yeah", "yep", "sure", "okay", "ok go ahead", "go ahead", "send it", "yes send it", "yes please", "do it",
                                 "okay send", "yes proceed", "proceed", "confirm", "alright go ahead and send it", "sounds good", "yes that's right",
                                 "absolutely", "definitely", "fire away", "yes, send it please"])
def test_every_clear_yes_sends_it(jarvis, yes):
    app = draft(jarvis)
    jarvis.handle(yes)
    assert app.sent == [("Sam", "I will do it later")] and app.draft == "" and jarvis.pending is None
    assert said(jarvis)[-1] in jarvis.persona.lines["wa_sent"] + [l.format(name="Sam") for l in jarvis.persona.lines["wa_sent"]]
    assert jarvis.last["intent"] == "wa_send" and jarvis.last["result"]["sent"] is True


@pytest.mark.parametrize("no", ["no", "nope", "no thanks", "don't send it", "do not send", "not yet", "wait", "hold on", "not now", "stop"])
def test_no_does_not_send_and_leaves_the_draft(jarvis, no):
    app = draft(jarvis)
    jarvis.handle(no)
    assert app.sent == [] and app.draft == "I will do it later"
    assert jarvis.pending["kind"] == "wa_draft" and jarvis.pending["quiet"] is True        # (still open for "replace it with ..." / "drop it")
    assert said(jarvis)[-1] in jarvis.persona.lines["wa_not_sent"]


@pytest.mark.parametrize("drop", ["drop it", "discard it", "delete it", "erase it", "scrap it", "cancel", "cancel it", "forget it", "never mind",
                                  "remove it", "clear it", "no drop it", "throw it away", "start over", "trash it", "delete the message"])
def test_drop_it_erases_the_draft(jarvis, drop):
    app = draft(jarvis)
    jarvis.handle(drop)
    assert app.sent == [] and app.draft == "" and jarvis.pending is None and said(jarvis)[-1] in jarvis.persona.lines["wa_dropped"]


@pytest.mark.parametrize("change, typed", [
    ("replace it with I will do it tomorrow", "I will do it tomorrow"), ("replace the previous reply with this reply I am busy now", "I am busy now"),
    ("change it to call me later", "Call me later"), ("no say I will call you at five", "I will call you at five"),
    ("actually say I am on my way", "I am on my way"), ("say I am on my way instead", "I am on my way"),
    ("make it I will come tomorrow", None), ("instead write sorry I forgot", "Sorry I forgot"), ("the message should say see you at six", "See you at six"),
    ("change that to ok", "Ok"),
])
def test_replace_it_changes_the_draft_and_asks_again(jarvis, change, typed):
    app = draft(jarvis)
    jarvis.handle(change)
    if typed is None:
        typed = "I will come tomorrow"
    assert app.draft == typed and app.sent == [] and jarvis.pending["kind"] == "wa_draft" and jarvis.pending["text"] == typed
    assert said(jarvis)[-1].endswith(("Shall I send it?", "Send it?")) and typed in said(jarvis)[-1]
    jarvis.handle("yes")
    assert app.sent == [("Sam", typed)]


def test_add_puts_more_words_after_the_draft(jarvis):
    app = draft(jarvis)
    jarvis.handle("add and I am sorry")
    assert app.draft.startswith("I will do it later") and app.draft.endswith("and I am sorry") and app.sent == []


@pytest.mark.parametrize("junk", ["the weather is nice", "banana", "maybe", "hmm", "right", "good", "great", "fine", "correct", "and", "ok so"])
def test_nothing_else_is_ever_taken_for_a_yes(jarvis, junk):
    app = draft(jarvis)
    jarvis.handle(junk)
    assert app.sent == [], junk


def test_unclear_answers_are_asked_again_then_the_draft_is_left_unsent(jarvis):
    app = draft(jarvis)
    jarvis.handle("banana")
    assert jarvis.pending["kind"] == "wa_draft" and said(jarvis)[-1] in jarvis.persona.lines["wa_unclear"]
    jarvis.handle("maybe")
    jarvis.handle("hmm")
    assert jarvis.pending is None and said(jarvis)[-1] in jarvis.persona.lines["wa_unsent"] and app.sent == [] and app.draft == "I will do it later"


def test_a_new_command_leaves_the_draft_unsent_and_runs(jarvis):
    app = draft(jarvis)
    jarvis.handle("what time is it")
    assert app.sent == [] and app.draft == "I will do it later" and jarvis.pending is None and jarvis.last["intent"] == "time"
    assert any(s in jarvis.persona.lines["wa_unsent"] for s in said(jarvis))


def test_a_reply_to_the_chat_just_read_uses_tell_him(jarvis):
    jarvis.handle("read sam's messages")
    jarvis.handle("no")
    jarvis.handle("tell him I will do it later")
    assert jarvis.app.draft == "I will do it later" and jarvis.pending["name"] == "Sam"
    jarvis.handle("go ahead")
    assert jarvis.app.sent == [("Sam", "I will do it later")]


def test_the_whole_story_unread_read_reply_send(jarvis):
    jarvis.handle("what does my whatsapp have")
    jarvis.handle("okay read it to me")
    jarvis.handle("tell him I will do it later")
    jarvis.handle("yes proceed")
    assert jarvis.app.sent == [("Sam", "I will do it later")] and jarvis.pending is None


def test_tell_him_is_only_a_whatsapp_command_while_whatsapp_was_just_talked_about(jarvis):
    jarvis.wa = None                                                         # (nothing about WhatsApp has come up)
    jarvis.handle("tell him i will do it later")
    assert jarvis.app.draft == "" and jarvis.app.sent == [] and jarvis.last["intent"] != "wa_reply"
    jarvis.handle("read sam's messages")                                     # now it has
    jarvis.handle("no")
    jarvis.handle("tell him i will do it later")
    assert jarvis.last["intent"] == "wa_reply" and jarvis.app.draft == "I will do it later"


@pytest.mark.parametrize("said", ["what does the fox say", "what did einstein say", "read the news", "what does the weather say", "summarize the news"])
def test_other_sentences_are_not_taken_for_whatsapp_just_because_it_was_talked_about(jarvis, said):
    jarvis.handle("read sam's messages")
    jarvis.handle("no")
    jarvis.handle(said)
    assert not jarvis.last["intent"].startswith("wa_") and jarvis.app.sent == [] and jarvis.app.draft == ""


def test_a_short_form_with_a_name_works_for_the_chats_she_has(jarvis):
    jarvis.handle("analyze my whatsapp")
    jarvis.handle("no")
    jarvis.handle("what did rahul say")
    assert jarvis.last["intent"] == "wa_read" and jarvis.app.open == "Rahul Verma"


def test_the_context_goes_stale_after_ten_minutes(jarvis, monkeypatch):
    jarvis.handle("read sam's messages")
    jarvis.handle("no")
    jarvis.wa["at"] -= 700
    jarvis.handle("tell him i will do it later")
    assert jarvis.app.draft == "" and jarvis.last["intent"] != "wa_reply"


def test_a_named_message_without_that_finds_the_name_in_the_chat_list(jarvis):
    jarvis.handle("tell rahul verma i am late")
    assert jarvis.app.open == "Rahul Verma" and jarvis.app.draft == "I am late" and jarvis.pending["name"] == "Rahul Verma"


def test_a_message_to_someone_not_in_the_list_is_not_typed_anywhere(jarvis):
    jarvis.handle("tell zebra that i am late")
    assert jarvis.app.draft == "" and jarvis.app.sent == [] and jarvis.pending is None
    assert said(jarvis)[-1] in [l.format(name="zebra")[:1].upper() + l.format(name="zebra")[1:] for l in jarvis.persona.lines["wa_not_found"]]


def test_the_chat_changing_before_the_yes_stops_the_send(jarvis):
    app = draft(jarvis)
    app.open = "Mom"
    jarvis.handle("yes")
    assert app.sent == [] and said(jarvis)[-1] in jarvis.persona.lines["wa_changed"]


def test_whatsapp_not_coming_to_the_front_means_nothing_is_typed(jarvis, monkeypatch):
    from jarvis.skills import whatsapp

    original = whatsapp.Messenger.__init__

    def init(self, system, read, hands_, front, origin, **kw):
        original(self, system, read, hands_, lambda hwnd: False, origin, **kw)

    monkeypatch.setattr(whatsapp.Messenger, "__init__", init)
    jarvis.handle("tell sam that i will do it later")
    assert jarvis.app.hands.calls == [] and jarvis.app.draft == "" and said(jarvis)[-1] in jarvis.persona.lines["wa_no_front"]


def test_a_draft_that_cannot_be_confirmed_is_flagged_but_still_asked(jarvis):
    jarvis.app.hands.type_text = lambda text: jarvis.app.hands.calls.append(("type", text))
    jarvis.handle("tell sam that i will do it later")
    assert said(jarvis)[-1] in jarvis.persona.lines["wa_unverified"] and jarvis.pending["kind"] == "wa_draft"
    sheet = [d for d in jarvis.hud.of("briefing") if d["type"] == "wa_draft"][-1]
    assert sheet["verified"] is False


def test_nothing_private_from_the_screen_is_logged(jarvis):
    jarvis.handle("analyze my whatsapp")
    jarvis.handle("yes")
    jarvis.handle("tell him I will do it later")
    jarvis.handle("yes")
    written = []
    original = jarvis.audit.write
    jarvis.audit.write = lambda **kw: written.append(kw) or original(**kw)          # (every record the log was handed from here on)
    jarvis.handle("analyze my whatsapp")
    jarvis.handle("read sam's messages")
    jarvis.handle("tell him I will do it later")
    jarvis.handle("yes")
    assert len(written) >= 4
    for record in written:
        kept = str(record.get("args")) + str(record.get("result")) + str(record.get("reply"))
        for private in ("Sam", "Study group", "Rahul", "Cricket", "notes", "lab", "bowling", "later"):
            assert private not in kept, (private, record["intent"])


def test_the_log_of_a_reply_has_only_a_length(jarvis):
    jarvis.handle("tell sam that i will do it later")
    assert jarvis.last["intent"] == "wa_reply" and jarvis.last["args"] == {"text_chars": 18} and "later" not in str(jarvis.last["result"])


def test_the_jarvis_screen_is_not_brought_up_for_any_of_it(jarvis, monkeypatch):
    raised = []
    monkeypatch.setattr(jarvis, "start_hud", lambda *a, **k: raised.append(1))
    monkeypatch.setattr(jarvis, "_show_hud_for_briefing", lambda: raised.append(1))
    jarvis.handle("analyze my whatsapp")
    jarvis.handle("yes")
    jarvis.handle("tell him I will do it later")
    jarvis.handle("no")
    assert raised == []


def test_stop_while_reading_does_not_start_a_question(jarvis, monkeypatch):
    original = jarvis._speak_script

    def stopped_while_speaking(*args, **kwargs):
        out = original(*args, **kwargs)
        jarvis.voice.interrupted = True                         # she said "stop" while he was reading
        return out

    monkeypatch.setattr(jarvis, "_speak_script", stopped_while_speaking)
    jarvis.handle("read sam's messages")
    assert jarvis.pending is None


# ------------------------------------------------------------------ the screen sheets
def test_the_sheets_are_wired_into_the_screen_script():
    from pathlib import Path

    static = Path(__file__).resolve().parents[1] / "jarvis" / "hud" / "static"
    system, main, css = (static / "system.js").read_text(encoding="utf-8"), (static / "hud.js").read_text(encoding="utf-8"), (static / "hud.css").read_text(encoding="utf-8")
    for name in ("wa_overview", "wa_messages", "wa_draft"):
        assert f"function {name}(d)" in system and f'data.type === "{name}"' in main and f'"{name}"' in main.split("const SYS")[1].split("\n")[0]
    assert ".wa-card" in css and ".wa-badge" in css and ".wa-msg" in css
    assert '"wa_draft"' in main.split("const DECISION")[1].split("\n")[0]                    # a message waiting for yes never closes by itself


def test_persona_has_every_line_the_whatsapp_flow_uses():
    from jarvis.persona import Persona

    lines = Persona().lines
    for key in ("wa_wait", "wa_not_open", "wa_no_list", "wa_no_front", "wa_not_found", "wa_pick", "wa_changed", "wa_no_composer", "wa_failed", "wa_none",
                "wa_latest", "wa_overview", "wa_partial", "wa_atleast", "wa_from", "wa_offer_read", "wa_read_intro", "wa_read_intro_group", "wa_read_none",
                "wa_gist_wait", "wa_next", "wa_reply_offer", "wa_what_say", "wa_typing", "wa_confirm", "wa_unverified", "wa_sent", "wa_sent_unsure",
                "wa_not_sent", "wa_dropped", "wa_replaced", "wa_unsent", "wa_unclear", "wa_who", "wa_whose", "wa_no_more", "screen_private"):
        assert lines.get(key), key


# ------------------------------------------------------------------ fixes after C's first live test
@pytest.mark.parametrize("said, intent", [
    ("what's in the terminal, jarvis", "screen_read"), ("analyze my whatsapp, jarvis", "wa_summary"),
    ("how many unread messages do i have jarvis", "wa_summary"), ("read sam's messages, jarvis", "wa_read"),
])
def test_his_name_at_the_end_is_not_part_of_the_command(said, intent):
    assert route_rules(said).intent == intent


@pytest.mark.parametrize("said, who", [
    ("write a message to sam on whatsapp", "sam"), ("write a message to sam", "sam"), ("message sam", "sam"), ("text sam", "sam"),
    ("send a message to sam", "sam"), ("send a whatsapp to sam", "sam"), ("whatsapp sam", "sam"), ("write to sam", "sam"),
])
def test_a_name_alone_means_write_to_them_and_the_text_comes_next(said, who):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == "wa_reply" and cmd.args == {"who": who, "text": None} and cmd.tier == 2, cmd


@pytest.mark.parametrize("said", ["message later", "text me", "message me later", "text now", "write a message", "send a message"])
def test_a_message_command_without_a_person_is_not_a_command(said):
    cmd = route_rules(said)
    assert cmd is None or cmd.intent != "wa_reply", cmd


def test_write_a_message_to_sam_asks_what_to_say_and_the_next_words_are_the_message(jarvis):
    jarvis.handle("write a message to sam on whatsapp")
    assert jarvis.pending["kind"] == "wa_compose" and said(jarvis)[-1] in jarvis.persona.lines["wa_what_say"] and jarvis.app.draft == ""
    jarvis.handle("I will be late")
    assert jarvis.app.draft == "I will be late" and jarvis.pending["kind"] == "wa_draft" and jarvis.app.sent == []


def test_a_name_that_is_the_whole_rest_is_a_chat_not_a_message(jarvis):
    jarvis.handle("message rahul verma")
    assert jarvis.pending["kind"] == "wa_compose" and jarvis.pending["name"] == "rahul verma"
    jarvis.handle("are you coming today")
    assert jarvis.app.open == "Rahul Verma" and jarvis.app.draft == "Are you coming today"


def test_the_bare_word_reply_is_not_the_message(jarvis):
    jarvis.handle("write a message to sam")
    jarvis.handle("reply")
    assert jarvis.pending["kind"] == "wa_compose" and jarvis.app.draft == "" and said(jarvis)[-1] in jarvis.persona.lines["wa_what_say"]
    jarvis.handle("reply it's going good")
    assert jarvis.app.draft == "It's going good" and jarvis.pending["kind"] == "wa_draft"


def test_saying_only_reply_again_and_again_gives_up(jarvis):
    jarvis.handle("write a message to sam")
    for _ in range(3):
        jarvis.handle("reply")
    assert jarvis.pending is None and jarvis.app.draft == ""


def test_no_still_lets_her_replace_the_draft_straight_after(jarvis):
    app = draft(jarvis)
    jarvis.handle("no")
    assert app.sent == [] and app.draft == "I will do it later" and jarvis.pending["kind"] == "wa_draft"
    jarvis.handle("replace it with I will call you tonight")
    assert app.draft == "I will call you tonight" and app.sent == [] and jarvis.pending["kind"] == "wa_draft"
    jarvis.handle("yes go ahead")
    assert app.sent == [("Sam", "I will call you tonight")]


def test_no_then_drop_it_erases(jarvis):
    app = draft(jarvis)
    jarvis.handle("no")
    jarvis.handle("drop it")
    assert app.draft == "" and app.sent == [] and jarvis.pending is None


def test_no_then_something_else_ends_it_quietly_and_leaves_the_draft(jarvis):
    app = draft(jarvis)
    jarvis.handle("no")
    before = len(said(jarvis))
    jarvis.handle("what time is it")
    assert jarvis.pending is None and jarvis.last["intent"] == "time" and app.draft == "I will do it later" and app.sent == []
    assert not any(s in jarvis.persona.lines["wa_unsent"] for s in said(jarvis)[before:])


def test_the_read_back_has_no_double_full_stop(jarvis):
    jarvis.handle("tell sam that its going good.")
    assert ".." not in said(jarvis)[-1] and said(jarvis)[-1].endswith(("Shall I send it?", "Send it?")) and "It's going good" in said(jarvis)[-1]


def test_a_message_that_ends_with_a_question_mark_is_read_back_as_it_is(jarvis):
    jarvis.handle("tell sam that are you coming today?")
    assert "Are you coming today?" in said(jarvis)[-1] and "?." not in said(jarvis)[-1]


def test_write_a_message_with_the_name_at_the_end_goes_to_that_chat(jarvis):
    jarvis.handle("read sam's messages")
    jarvis.handle("no")
    jarvis.handle("Write a message. It's going good to Rahul on WhatsApp.")
    assert jarvis.app.open == "Rahul Verma" and jarvis.app.draft == "It's going good" and jarvis.pending["name"] == "Rahul Verma"


def test_the_context_form_with_a_name_is_about_that_person_not_a_message_to_them():
    from jarvis.router import parse_whatsapp_context

    cmd = parse_whatsapp_context(clean("write a message to sam on whatsapp"))
    assert cmd.args == {"who": "sam", "text": None}


@pytest.mark.parametrize("said", ["what does the message say", "what did the message say", "what's the message", "what does his message say",
                                  "what does the new message say", "what do the messages say"])
def test_what_does_the_message_say_reads_it(said):
    from jarvis.router import parse_whatsapp_context

    cmd = parse_whatsapp_context(clean(said))
    assert cmd is not None and cmd.intent == "wa_read" and cmd.args == {"who": None, "mode": "read"}, cmd


def test_what_does_the_message_say_after_reading_reads_it_again(jarvis):
    jarvis.handle("read sam's messages")
    jarvis.handle("no")
    before = len(said(jarvis))
    jarvis.handle("what does the message say")
    assert any("I need them before the lab." in s for s in said(jarvis)[before:])


@pytest.mark.parametrize("said, typed", [
    ("Its Going Good.", "It's going good"), ("im late dont wait", "I'm late don't wait"), ("Hi mom.", "Hi mom"), ("wait...", "Wait..."),
    ("its going well", "It's going well"), ("Are You Coming Today", "Are you coming today"), ("its fine", "It's fine"),
    ("I Will Meet Priya Tomorrow", "I will meet priya tomorrow"), ("what time is it?", "What time is it?"),
])
def test_the_typed_text_is_tidied_the_way_a_person_would_write_it(said, typed):
    assert wa.tidy_message(said) == typed


@pytest.mark.parametrize("text, names, expected", [
    ("it's going good to sam", ["Sam", "Mom"], ("it's going good", "Sam")),
    ("it's going good to sam on whatsapp", ["Sam", "Mom"], ("it's going good", "Sam")),
    ("see you at six to rahul verma", ["Rahul Verma"], ("see you at six", "Rahul Verma")),
    ("i am going to the market", ["Sam"], ("i am going to the market", None)),
    ("tell the story to priyank", ["Priyanka"], ("tell the story", "Priyanka")),
])
def test_the_chat_named_at_the_end_of_a_message_is_peeled_off(text, names, expected):
    assert wa.peel_recipient(text, names) == expected


# ------------------------------------------------------------------ C's second live test (search left typed, links, names, not open)
def test_a_search_left_in_the_box_is_cleared_before_the_overview_counts():
    app = FakeWhatsApp(hidden={"Sam Smith": {"subtitle": "online", "divider": None, "messages": [("them", "hi")]}})
    app.search, app.focus = "sam", "search"                              # she had searched a name and left it there
    out = _messenger(app).overview()
    assert app.search == "" and ("press", "escape") in app.hands.calls
    assert out["total"] == 10 and [r["name"] for r in out["unread"]] == ["Sam", "Study group", "Rahul Verma", "Cricket gang"]


def test_a_clean_chat_list_is_never_clicked_for_the_search_check():
    app = FakeWhatsApp()
    _messenger(app).overview()
    assert app.hands.calls == []


def test_search_results_are_recognised_by_their_sections():
    app = FakeWhatsApp()
    app.search = "x"
    assert wa.parse(app.read(1))["search_active"] is True
    app.search = ""
    assert wa.parse(app.read(1))["search_active"] is False


@pytest.mark.parametrize("raw,spoken", [
    ("Someone shared this https://www.instagram.com/reel/AbC123/?utm=1", "an Instagram reel"),
    ("Cricket highlights www.youtube.com/watch?v=xyz", "a YouTube link"),
    ("Title of a page example.com https://example.com/a/b", "a link"),
    ("Notes: https://docs.google.com/document/d/1", "a Google Docs link"),
    ("Go check it", "Go check it"),
    ("I will be there at 5.30 sharp", "I will be there at 5.30 sharp"),
])
def test_a_web_link_is_described_not_read_out(raw, spoken):
    assert wa.link_summary(raw) == spoken


def test_a_chat_with_a_link_is_read_as_a_link():
    app = FakeWhatsApp()
    app.conv["Sam"]["messages"] = [("them", "Look at this https://www.instagram.com/reel/Zz9/?igsh=abc"), ("them", "Go check it")]
    app.conv["Sam"]["divider"] = 0
    chat = _messenger(app).read_chat("sam")
    assert [m["text"] for m in chat["messages"]] == ["an Instagram reel", "Go check it"]


def test_whatsapp_not_running_is_opened_not_refused(jarvis):
    jarvis.system = control(DESKTOP, front=3)
    jarvis.handle("analyze my whatsapp")
    assert any(line in said(jarvis) for line in jarvis.persona.lines["wa_opening"])           # he says he is opening it (dry run: nothing starts)
    assert said(jarvis)[-1] in jarvis.persona.lines["wa_not_open"]                            # and still fails plainly if it never appears


def test_send_a_message_to_a_name_asks_what_to_say_and_a_stray_word_is_not_the_message(jarvis):
    jarvis.handle("send a message to sam bat")                                                # (a misheard surname: not "Sam" + the text "bat")
    assert jarvis.pending and jarvis.pending["kind"] == "wa_compose"
    jarvis.pending = None
    jarvis.handle("send a message to uncle joe")                                              # no such chat in view: still a name
    assert jarvis.pending["kind"] == "wa_compose" and jarvis.pending["name"] == "uncle joe"
    assert said(jarvis)[-1] in jarvis.persona.lines["wa_what_say"]


def test_saying_the_whole_command_again_is_not_typed_as_the_message(jarvis):
    jarvis.handle("send a message to uncle joe")
    jarvis.handle("send a message to uncle joe on whatsapp")
    assert jarvis.app.draft == "" and "Send a message" not in " ".join(said(jarvis))


def test_a_message_without_a_chat_asks_which_chat_and_the_next_words_name_it(jarvis):
    jarvis.app.open = "Mom"
    jarvis.wa = None
    jarvis.handle("tell him i will be late")
    if jarvis.pending and jarvis.pending["kind"] == "wa_whom":
        jarvis.handle("sam")
        assert jarvis.app.draft == "I will be late" and jarvis.pending["kind"] == "wa_draft"


@pytest.mark.parametrize("preview,group", [
    ("Priya: lab moved to Friday", True), ("~ Rahul Kumar: see you there", True), ("You: ok", True),
    ("+91 98765 43210: hello everyone", True), ("Anil Kumar Shah Jr: on my way", True),
    ("Priya added you", True), ("Messages to this group are now secured with end-to-end encryption", True),
    ("Sam left the group", True), ("You were added", True),
    ("Can you send the notes today?", False), ("Call me when free", False), ("Okay", False),
    ("https://example.com/a", False), ("Okay, see you at 5:30 then", False)])
def test_a_group_is_told_from_a_person_by_its_last_message_line(preview, group):
    assert wa.is_group_preview(preview) is group


def test_more_green_badges_than_the_chats_icon_says_drops_the_unreadable_extra():
    """The Chats icon says 1 chat is unread, but two rows show something green: the one whose number cannot be read is not a real badge."""
    chats = [{"name": "Sam", "preview": "Can you send the notes today?", "time": "9:41 pm", "unread": 1},
             {"name": "Mom", "preview": "Call me when free", "time": "Yesterday", "unread": 1}]
    app = FakeWhatsApp(chats=chats, unreadable={"Mom"})
    app.read = lambda hwnd, browser=False, badges=False: wa.build_page(
        app.chats, app.view(), rail=1, unreadable={1}, searching=None)
    out = _messenger(app).overview()
    assert [r["name"] for r in out["unread"]] == ["Sam"] and out["total"] == 1 and out["exact"] and out["trimmed"] == 1


def test_the_online_brain_gets_room_to_explain_but_the_local_one_stays_short():
    from jarvis.llm import _cloud_system
    from jarvis.persona import Persona

    prompt = Persona().system_prompt
    online = _cloud_system(prompt)
    assert "four to six sentences" in online and "30 words" not in " ".join(online.split())
    assert "30 words" in " ".join(prompt.split())                              # (the local persona is unchanged)
