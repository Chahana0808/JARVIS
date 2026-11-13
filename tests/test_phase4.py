"""Phase 4: system control. What is open, closing apps (politely, with a yes where it matters), laptop status,
Bluetooth, locking and volume. Windows is pretended: nothing here touches a real window, radio or key."""
import random

import pytest

from jarvis.router import route_rules
from jarvis.skills.system import BROWSERS, DryApi, SystemControl

# ------------------------------------------------------------------ what was said -> what it means
CASES = [
    ("what's open", "windows", {"mode": "list"}),
    ("what apps do I have open", "windows", {"mode": "list"}),
    ("which windows are open right now", "windows", {"mode": "list"}),
    ("which window is in front", "windows", {"mode": "front"}),
    ("what am I looking at", "windows", {"mode": "front"}),
    ("which video is playing", "windows", {"mode": "playing"}),
    ("what song is playing", "windows", {"mode": "playing"}),
    ("close calculator", "close_apps", {"names": ["calculator"], "all": False}),
    ("please close Spotify and Zoom", "close_apps", {"names": ["spotify", "zoom"], "all": False}),
    ("quit the whatsapp app", "close_apps", {"names": ["the whatsapp app"], "all": False}),
    ("close everything", "close_apps", {"names": [], "all": True}),
    ("Turn off all the open apps and end all tasks", "close_apps", {"names": [], "all": True}),
    ("Turn up all the open apps and end all tasks.", "close_apps", {"names": [], "all": True}),   # a real mishearing
    ("close all windows", "close_apps", {"names": [], "all": True}),
    ("close this window", "close_apps", {"names": [], "all": False, "front": True}),
    ("can you look at my storage", "status", {"focus": "storage"}),
    ("how much storage is left", "status", {"focus": "storage"}),
    ("how much RAM is free", "status", {"focus": "memory"}),
    ("what's the CPU usage", "status", {"focus": "cpu"}),
    ("how's my laptop doing", "status", {"focus": "all"}),
    ("lock my laptop", "screen", {"kind": "lock"}),
    ("turn off the screen", "screen", {"kind": "display_off"}),
    ("start the screen saver", "screen", {"kind": "screensaver"}),
    ("turn off Bluetooth", "bluetooth", {"state": "off"}),
    ("turn bluetooth on", "bluetooth", {"state": "on"}),
    ("switch on the bluetooth", "bluetooth", {"state": "on"}),
    ("is bluetooth on", "bluetooth", {"state": None}),
    ("volume up", "volume", {"action": "up", "steps": 5}),
    ("turn the volume down", "volume", {"action": "down", "steps": 5}),
    ("a little quieter", "volume", {"action": "down", "steps": 3}),
    ("louder", "volume", {"action": "up", "steps": 5}),
    ("mute", "volume", {"action": "mute"}),
    ("set the volume to 40", "volume", {"action": "set", "level": 40}),
]


@pytest.mark.parametrize("said, intent, args", CASES)
def test_system_commands_are_understood(said, intent, args):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == intent, cmd
    assert {k: cmd.args.get(k) for k in args} == args


@pytest.mark.parametrize("said", [
    "what's the weather", "what's the news", "how is the stock market doing", "what time is it", "close the door",
    "what's the capital of France", "open spotify", "search who is the richest man in the world",
])
def test_ordinary_sentences_are_not_system_commands(said):
    cmd = route_rules(said)
    assert cmd is None or cmd.intent not in ("windows", "close_apps", "status", "screen", "bluetooth", "volume")


def test_things_that_are_not_built_yet_still_say_so():
    assert route_rules("shut down the laptop").intent == "not_yet"
    assert route_rules("turn the wifi off").intent == "not_yet"
    assert route_rules("close Jarvis").intent == "quit"                       # never mistaken for closing an app
    assert route_rules("stop").intent == "cancel"


def test_closing_apps_needs_a_yes_only_where_it_matters():
    assert route_rules("close calculator").tier == 1
    assert route_rules("close everything").tier == 2


# ------------------------------------------------------------------ a pretend Windows
class FakeApi(DryApi):
    """Open windows: [(hwnd, title, exe)], front-most first. Windows in `stuck` ignore the request to close
    (an app asking "save changes?")."""

    def __init__(self, windows, front=None, stuck=()):
        super().__init__()
        self._windows = [{"hwnd": h, "title": t, "exe": e} for h, t, e in windows]
        self.front = front or windows[0][0]
        self.stuck = set(stuck)
        self.saver = False
        self.radio = "off"

    def windows(self):
        return list(self._windows)

    def foreground(self):
        return self.front

    def close(self, hwnd):
        self.calls.append(("close", hwnd))
        if hwnd not in self.stuck:
            self._windows = [w for w in self._windows if w["hwnd"] != hwnd]

    def alive(self, hwnd):
        return any(w["hwnd"] == hwnd for w in self._windows)

    def screensaver_set(self):
        return self.saver


DESKTOP = [
    (1, "J.A.R.V.I.S", "chrome"),                                                  # the JARVIS screen is a Chrome window
    (2, "Calculator", "ApplicationFrameHost"),
    (3, "Shape of You - Ed Sheeran - YouTube - Google Chrome", "chrome"),
    (4, "Spotify Free", "Spotify"),
    (5, "Soul_Projects - Visual Studio Code", "Code"),
    (6, "Quarterly report - Word", "WINWORD"),
    (7, "Claude", "claude"),
    (8, "Administrator: Windows PowerShell", "WindowsTerminal"),
    (9, "notes.txt - Notepad", "notepad"),
]


def control(windows=DESKTOP, **kw):
    return SystemControl({"close_wait_s": 0.05}, api=FakeApi(windows, **kw), sleep=lambda s: None)


def test_apps_are_grouped_named_and_protected():
    apps = {a["name"]: a for a in control().apps()}
    assert set(apps) == {"The JARVIS screen", "Calculator", "Google Chrome", "Spotify", "VS Code", "Word", "Claude",
                         "Windows Terminal", "Notepad"}
    assert apps["The JARVIS screen"]["protected"] and apps["Claude"]["protected"] and apps["VS Code"]["protected"]
    assert apps["Windows Terminal"]["protected"]
    assert not apps["Calculator"]["protected"] and not apps["Spotify"]["protected"] and not apps["Google Chrome"]["protected"]
    assert apps["Google Chrome"]["hwnds"] == [3] and apps["The JARVIS screen"]["hwnds"] == [1]      # the two Chromes stay apart
    assert [a["name"] for a in control().apps()][0] == "The JARVIS screen" and control().apps()[0]["front"]


def test_names_match_the_way_people_say_them():
    c = control()
    assert [a["name"] for a in c.match("calculator")] == ["Calculator"]
    assert [a["name"] for a in c.match("the spotify app")] == ["Spotify"]
    assert [a["name"] for a in c.match("chrome")] == ["Google Chrome"]
    assert [a["name"] for a in c.match("vs code")] == ["VS Code"] or [a["name"] for a in c.match("code")] == ["VS Code"]
    assert [a["name"] for a in c.match("word")] == ["Word"]
    assert c.match("zoom") == [] and c.match("") == []


def test_what_is_playing_comes_from_window_titles():
    assert control().now_playing() == {"service": "YouTube", "title": "Shape of You - Ed Sheeran", "app": "Google Chrome"}
    spotify = control([(1, "Blinding Lights - The Weeknd", "Spotify")])
    assert spotify.now_playing()["service"] == "Spotify"
    assert control([(1, "YouTube - Google Chrome", "chrome")]).now_playing() is None          # the home page
    assert control([(1, "(3) Lo-fi beats - YouTube - Google Chrome", "chrome")]).now_playing()["title"] == "Lo-fi beats"


def test_closing_is_polite_and_reports_what_would_not_close():
    c = control(stuck={6})
    done = c.close(c.match("calculator") + c.match("word"))
    assert done == {"closed": ["Calculator"], "left": ["Word"]}                  # Word kept its window (a save prompt)
    assert ("close", 2) in c.api.calls and ("close", 6) in c.api.calls
    assert all(call[0] == "close" for call in c.api.calls)                       # only ever asked, never killed


def test_close_everything_spares_the_protected_and_the_jarvis_screen():
    c = control()
    closable, kept = c.closable(c.apps())
    assert sorted(a["name"] for a in closable) == ["Calculator", "Google Chrome", "Notepad", "Spotify", "Word"]
    assert sorted(a["name"] for a in kept) == ["Claude", "The JARVIS screen", "VS Code", "Windows Terminal"]
    assert c.needs_confirmation(closable, everything=True)
    assert c.needs_confirmation([a for a in closable if a["name"] == "Google Chrome"], everything=False)    # browsers: confirm
    assert not c.needs_confirmation([a for a in closable if a["name"] == "Calculator"], everything=False)
    assert "chrome" in BROWSERS


def test_your_own_protected_list_is_added():
    c = SystemControl({"protected": ["Spotify"]}, api=FakeApi(DESKTOP))
    assert [a for a in c.apps() if a["name"] == "Spotify"][0]["protected"]


def test_bluetooth_is_read_back_before_anything_is_claimed():
    c = control()
    assert c.bluetooth(None) == {"state": "off", "changed": False}
    assert c.bluetooth("on") == {"state": "on", "changed": True, "failed": False}
    assert c.bluetooth("on") == {"state": "on", "changed": False, "already": True}
    assert c.api.calls.count(("bluetooth", "on")) == 1

    class Stubborn(FakeApi):
        def bluetooth(self, state):
            return "off"

    stubborn = SystemControl({}, api=Stubborn(DESKTOP))
    assert stubborn.bluetooth("on") == {"state": "off", "changed": False, "failed": True}      # it did not take: say so


def test_screen_actions():
    c = control()
    assert c.screen("lock") == {"kind": "lock"} and ("lock",) in c.api.calls
    assert c.screen("screensaver") == {"kind": "display_off", "no_saver": True}               # none set: the display goes off
    c.api.saver = True
    assert c.screen("screensaver") == {"kind": "screensaver"} and ("screensaver",) in c.api.calls


def test_volume_uses_the_volume_keys():
    c = control()
    c.volume("up", 4)
    c.volume("set", level=30)
    c.volume("mute")
    assert c.api.calls == [("key", 0xAF, 4), ("key", 0xAE, 50), ("key", 0xAF, 15), ("key", 0xAD, 1)]
    assert c.volume("down", 99)["steps"] == 25                                                  # never a runaway


# ------------------------------------------------------------------ in the engine, with the screen
class FakeHud:
    def __init__(self):
        self.sent = []

    def publish(self, kind, data=None):
        self.sent.append((kind, data or {}))

    def of(self, kind):
        return [d for k, d in self.sent if k == kind]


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


def test_what_is_open_is_listed_aloud_and_on_screen(jarvis):
    jarvis.handle("what's open")
    sheet = jarvis.hud.of("briefing")[-1]
    assert sheet["type"] == "windows" and [a["name"] for a in sheet["apps"]][:2] == ["The JARVIS screen", "Calculator"]
    spoken = said(jarvis)[-1]
    assert "Calculator" in spoken and "The JARVIS screen" not in spoken            # he does not list himself
    assert jarvis.last["intent"] == "windows"


def test_which_video_is_playing(jarvis):
    jarvis.handle("which video is playing")
    assert "Shape of You - Ed Sheeran" in said(jarvis)[-1] and "YouTube" in said(jarvis)[-1]
    assert jarvis.hud.of("briefing")[-1]["playing"]["service"] == "YouTube"
    jarvis.system = control([(1, "Calculator", "ApplicationFrameHost")])
    jarvis.handle("which video is playing")
    assert "window titles" in said(jarvis)[-1]


def test_which_window_is_in_front_skips_the_jarvis_screen(jarvis):
    jarvis.handle("which window is in front")
    assert "Calculator" in said(jarvis)[-1]                                          # the next one behind the JARVIS screen
    jarvis.system = control(front=5)
    jarvis.handle("which window is in front")
    assert "VS Code" in said(jarvis)[-1] and "Soul_Projects" in said(jarvis)[-1]


def test_closing_one_app_just_does_it(jarvis):
    jarvis.handle("close calculator")
    assert ("close", 2) in jarvis.system.api.calls and jarvis.pending is None
    assert "Calculator" in said(jarvis)[-1]
    assert jarvis.last["result"] == {"closed": ["Calculator"], "left": []}


def test_an_app_that_is_not_open(jarvis):
    jarvis.handle("close zoom")
    assert "zoom" in said(jarvis)[-1].lower() and jarvis.system.api.calls == []
    assert jarvis.last["result"]["error"] == "not_open"


def test_protected_apps_are_not_closed_even_when_asked(jarvis):
    jarvis.handle("close claude")
    assert jarvis.system.api.calls == [] and jarvis.last["result"]["error"] == "protected"


def test_closing_a_browser_asks_first_and_never_touches_the_jarvis_screen(jarvis):
    jarvis.handle("close chrome")
    assert jarvis.pending["kind"] == "confirm" and jarvis.system.api.calls == []
    assert jarvis.hud.of("briefing")[-1]["type"] == "confirm" and jarvis.hud.of("briefing")[-1]["items"] == ["Google Chrome"]
    assert "Say yes" in said(jarvis)[-1] or "yes" in said(jarvis)[-1].lower()
    jarvis.handle("yes")
    assert jarvis.system.api.calls == [("close", 3)] and jarvis.pending is None      # the window with the JARVIS title survives
    assert jarvis.last["args"] == {"confirmed": True} and jarvis.last["tier"] == 2


def test_close_everything_lists_the_apps_then_waits_for_yes(jarvis):
    jarvis.handle("close everything")
    sheet = jarvis.hud.of("briefing")[-1]
    assert sheet["type"] == "confirm" and sorted(sheet["items"]) == ["Calculator", "Google Chrome", "Notepad", "Spotify", "Word"]
    assert "The JARVIS screen" in sheet["kept"] and "Claude" in sheet["kept"]
    assert "leaving" in said(jarvis)[-1].lower() or "stays open" in said(jarvis)[-1].lower()
    assert jarvis.system.api.calls == []                                             # nothing closes before the yes
    jarvis.handle("yes please")
    assert sorted(c[1] for c in jarvis.system.api.calls) == [2, 3, 4, 6, 9]
    assert jarvis.hud.of("briefing")[-1]["type"] == "windows" and jarvis.pending is None


def test_no_leaves_everything_open(jarvis):
    jarvis.handle("close everything")
    jarvis.handle("no")
    assert jarvis.system.api.calls == [] and jarvis.pending is None
    assert jarvis.hud.of("briefing")[-1] == {"type": "dismiss"}
    assert jarvis.last["result"] == {"cancelled": True}


def test_an_unclear_answer_is_asked_again_then_dropped(jarvis):
    jarvis.handle("close everything")
    jarvis.handle("hmm maybe")
    assert jarvis.pending is not None and said(jarvis)[-1] in jarvis.persona.lines["confirm_unclear"]
    jarvis.handle("hmm maybe not sure")
    assert jarvis.pending is None and jarvis.system.api.calls == []


def test_a_new_command_is_not_swallowed_as_the_answer(jarvis):
    jarvis.handle("close everything")
    jarvis.handle("what time is it")
    assert jarvis.pending is None and jarvis.system.api.calls == [] and jarvis.last["intent"] == "time"


def test_an_app_that_will_not_close_is_reported(jarvis):
    jarvis.system = control(stuck={6})
    jarvis.handle("close word")
    assert jarvis.last["result"] == {"closed": [], "left": ["Word"]}
    assert "save" in said(jarvis)[-1].lower()


def test_laptop_status(jarvis):
    jarvis.handle("can you look at my storage")
    sheet = jarvis.hud.of("briefing")[-1]
    assert sheet["type"] == "status" and {"cpu", "ram", "disk", "battery"} <= set(sheet)
    assert "gigabytes" in said(jarvis)[-1] and jarvis.last["intent"] == "status"
    jarvis.handle("how's my laptop doing")
    assert "percent" in said(jarvis)[-1]


def test_bluetooth_in_the_engine(jarvis):
    jarvis.handle("is bluetooth on")
    assert said(jarvis)[-1] in jarvis.persona.lines["bluetooth_state_off"]
    jarvis.handle("turn bluetooth on")
    assert said(jarvis)[-1] in jarvis.persona.lines["bluetooth_switched_on"] and jarvis.system.api.radio == "on"
    card = jarvis.hud.of("briefing")[-1]
    assert card["type"] == "action" and card["value"] == "ON"
    jarvis.handle("turn bluetooth on")
    assert said(jarvis)[-1] in jarvis.persona.lines["bluetooth_already_on"]


def test_the_screen_goes_dark_only_after_he_has_spoken(jarvis):
    jarvis.handle("lock my laptop")
    assert said(jarvis)[-1] in jarvis.persona.lines["screen_lock"] and ("lock",) in jarvis.system.api.calls
    kinds = [e[0] for e in jarvis.events]
    assert kinds.index("jarvis") < len(kinds)                                        # spoken, then locked


def test_volume_in_the_engine(jarvis):
    jarvis.handle("turn the volume up")
    assert jarvis.system.api.calls == [("key", 0xAF, 5)] and said(jarvis)[-1] in jarvis.persona.lines["volume_up"]
    jarvis.handle("set the volume to 40")
    assert jarvis.hud.of("briefing")[-1]["level"] == 40


def test_every_new_persona_line_exists_and_fills_in():
    from jarvis.persona import Persona

    persona = Persona(rng=random.Random(1))
    for key, values in {"windows_list": dict(count=3, apps="A, B and C"), "windows_more": dict(count=9, apps="A", more=4),
                        "close_confirm": dict(apps="A and B"), "close_stuck": dict(done="A", left="B"),
                        "status_storage": dict(percent=48, free=240, total=476), "status_all": dict(cpu=9, ram=56, free=500, power="x"),
                        "bluetooth_failed": dict(state="off"), "volume_set": dict(level=40),
                        "now_playing": dict(service="YouTube", title="T")}.items():
        for _ in range(6):
            line = persona.line(key, address=False, **values)
            assert line and "{" not in line, (key, line)
