"""Phase 4: system control. What is open, closing apps (politely, with a yes where it matters and a second yes for
anything that looks busy), laptop status, read-only settings, Bluetooth, volume, locking and folders. Windows is
pretended: nothing here touches a real window, radio, key or file."""
import random
import subprocess

import pytest

from jarvis.router import route_rules
from jarvis.skills import folders
from jarvis.skills.system import BROWSERS, DryApi, SystemControl, WinApi

# ------------------------------------------------------------------ what was said -> what it means
CASES = [
    ("what's open", "windows", {"mode": "list"}),
    ("what apps do I have open", "windows", {"mode": "list"}),
    ("which windows are open right now", "windows", {"mode": "list"}),
    ("which window is in front", "windows", {"mode": "front"}),
    ("which window is up right now on my screen", "windows", {"mode": "front"}),       # a real phrasing
    ("which video is playing", "windows", {"mode": "playing"}),
    ("what song is playing", "windows", {"mode": "playing"}),
    ("close calculator", "close_apps", {"names": ["calculator"], "all": False}),
    ("close file explorer", "close_apps", {"names": ["file explorer"], "all": False}),
    ("please close Spotify and Zoom", "close_apps", {"names": ["spotify", "zoom"], "all": False}),
    ("Now, can you close the calculator and WhatsApp?", "close_apps", {"names": ["calculator", "whatsapp"], "all": False}),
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
    ("turn off the screen", "not_allowed", {"what": "screen"}),                          # C: only lock, nothing else
    ("start the screen saver", "not_allowed", {"what": "screen"}),
    ("turn off Bluetooth", "bluetooth", {"state": "off"}),
    ("turn bluetooth on", "bluetooth", {"state": "on"}),
    ("is bluetooth on", "bluetooth", {"state": None}),
    ("is my internet on", "setting", {"name": "internet"}),
    ("is my internet connected", "setting", {"name": "internet"}),
    ("which wifi am I connected to", "setting", {"name": "wifi"}),
    ("which internet is connected", "setting", {"name": "wifi"}),
    ("is my wifi on", "setting", {"name": "wifi"}),
    ("is my energy saver on", "setting", {"name": "energy_saver"}),
    ("is battery saver on", "setting", {"name": "energy_saver"}),
    ("is my hotspot on", "setting", {"name": "hotspot"}),
    ("is night light on", "setting", {"name": "night_light"}),
    ("is airplane mode on", "setting", {"name": "airplane"}),
    ("turn on night light", "not_allowed", {"what": "night_light"}),                     # read, never change
    ("switch off the hotspot", "not_allowed", {"what": "hotspot"}),
    ("volume up", "volume", {"action": "up", "steps": 5}),
    ("turn the volume down", "volume", {"action": "down", "steps": 5}),
    ("a little quieter", "volume", {"action": "down", "steps": 3}),
    ("louder", "volume", {"action": "up", "steps": 5}),
    ("mute", "volume", {"action": "mute"}),
    ("unmute", "volume", {"action": "unmute"}),
    ("set the volume to 40", "volume", {"action": "set", "level": 40}),
    ("open the pictures folder", "open_folder", {"name": "pictures"}),
    ("Okay, open file explorer and open pictures folder in it.".lower().replace(",", "").replace(".", ""), "open_folder", {"name": "pictures"}),
    ("open my downloads", "open_folder", {"name": "downloads"}),
    ("go to the documents folder", "open_folder", {"name": "documents"}),
    ("open c drive", "open_folder", {"name": "c drive"}),
]


@pytest.mark.parametrize("said, intent, args", CASES)
def test_system_commands_are_understood(said, intent, args):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == intent, cmd
    assert {k: cmd.args.get(k) for k in args} == args


@pytest.mark.parametrize("said", [
    "what's the weather", "what's the news", "how is the stock market doing", "what time is it", "close the door",
    "what's the capital of France", "open spotify", "search who is the richest man in the world",
    "search how to turn on night light", "what's the news on the internet", "open file explorer", "open the app store",
])
def test_ordinary_sentences_are_not_system_commands(said):
    cmd = route_rules(said)
    assert cmd is None or cmd.intent not in ("windows", "close_apps", "status", "screen", "bluetooth", "volume", "setting",
                                             "open_folder", "not_allowed")


def test_the_latest_news_is_not_a_topic_called_on():
    cmd = route_rules("Okay, what's on the latest news?")
    assert cmd.intent == "briefing_news" and cmd.args["topic"] is None


def test_things_that_are_not_built_yet_still_say_so():
    assert route_rules("shut down the laptop").intent == "not_yet"
    assert route_rules("restart the laptop").intent == "not_yet"
    assert route_rules("close Jarvis").intent == "quit"                       # never mistaken for closing an app
    assert route_rules("stop").intent == "cancel"


def test_closing_apps_needs_a_yes_only_where_it_matters():
    assert route_rules("close calculator").tier == 1
    assert route_rules("close everything").tier == 2


# ------------------------------------------------------------------ a pretend Windows
class FakeApi(DryApi):
    """Open windows: [(hwnd, title, exe)], front-most first (a window's process id is hwnd * 10). Windows in `stuck`
    ignore the request to close (an app asking "save changes?"). `load` says how busy a process is."""

    def __init__(self, windows, front=None, stuck=(), load=None):
        super().__init__()
        self._windows = [{"hwnd": h, "title": t, "exe": e, "pid": h * 10} for h, t, e in windows]
        self.front = front or windows[0][0]
        self.stuck = set(stuck)
        self.load = load or {}                                                    # pid -> {"cpu": n, "tasks": [..]}
        self.hung_windows = set()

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

    def hung(self, hwnd):
        return hwnd in self.hung_windows

    def probe(self, pids, seconds=0.6, descend=True):
        cpu, tasks = 0, []
        for pid in pids:
            seen = self.load.get(pid, {})
            cpu += seen.get("cpu", 0)
            tasks += seen.get("tasks", [])
        return {"cpu": cpu, "tasks": tasks}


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
    (10, "Pictures - File Explorer", "explorer"),
]


def control(windows=DESKTOP, **kw):
    return SystemControl({"close_wait_s": 0.05}, api=FakeApi(windows, **kw), sleep=lambda s: None)


def test_apps_are_grouped_named_and_only_the_terminal_and_jarvis_are_protected():
    apps = {a["name"]: a for a in control().apps()}
    assert set(apps) == {"The JARVIS screen", "Calculator", "Google Chrome", "Spotify", "VS Code", "Word", "Claude",
                         "Windows Terminal", "Notepad", "File Explorer"}
    assert [name for name, a in apps.items() if a["protected"]] == ["The JARVIS screen", "Windows Terminal"]
    assert apps["Google Chrome"]["hwnds"] == [3] and apps["The JARVIS screen"]["hwnds"] == [1]      # the two Chromes stay apart
    assert apps["Claude"]["pids"] == [70]
    assert control().apps()[0]["name"] == "The JARVIS screen" and control().apps()[0]["front"]


def test_names_match_the_way_people_say_them():
    c = control()
    assert [a["name"] for a in c.match("calculator")] == ["Calculator"]
    assert [a["name"] for a in c.match("the spotify app")] == ["Spotify"]
    assert [a["name"] for a in c.match("chrome")] == ["Google Chrome"]
    assert [a["name"] for a in c.match("file explorer")] == ["File Explorer"]
    assert [a["name"] for a in c.match("word")] == ["Word"]
    assert c.match("zoom") == [] and c.match("") == []


def test_what_is_playing_comes_from_window_titles():
    assert control().now_playing() == {"service": "YouTube", "title": "Shape of You - Ed Sheeran", "app": "Google Chrome"}
    assert control([(1, "Blinding Lights - The Weeknd", "Spotify")]).now_playing()["service"] == "Spotify"
    assert control([(1, "YouTube - Google Chrome", "chrome")]).now_playing() is None          # the home page
    assert control([(1, "(3) Lo-fi beats - YouTube - Google Chrome", "chrome")]).now_playing()["title"] == "Lo-fi beats"


def test_closing_is_polite_and_reports_what_would_not_close():
    c = control(stuck={6})
    done = c.close(c.match("calculator") + c.match("word"))
    assert done == {"closed": ["Calculator"], "left": ["Word"]}                  # Word kept its window (a save prompt)
    assert all(call[0] == "close" for call in c.api.calls)                       # only ever asked, never killed


def test_close_everything_spares_only_the_terminal_and_the_jarvis_screen():
    c = control()
    closable, kept = c.closable(c.apps())
    assert sorted(a["name"] for a in closable) == ["Calculator", "Claude", "File Explorer", "Google Chrome", "Notepad",
                                                    "Spotify", "VS Code", "Word"]
    assert sorted(a["name"] for a in kept) == ["The JARVIS screen", "Windows Terminal"]
    assert c.needs_confirmation(closable, everything=True)
    assert c.needs_confirmation([a for a in closable if a["name"] == "Google Chrome"], everything=False)
    assert not c.needs_confirmation([a for a in closable if a["name"] == "Calculator"], everything=False)
    assert "chrome" in BROWSERS


def test_your_own_protected_list_is_added():
    c = SystemControl({"protected": ["Spotify"]}, api=FakeApi(DESKTOP))
    assert [a for a in c.apps() if a["name"] == "Spotify"][0]["protected"]


def test_an_app_that_looks_busy_is_noticed_and_says_why():
    c = control(load={70: {"cpu": 0, "tasks": ["bash", "powershell"]}, 20: {"cpu": 2, "tasks": []}, 40: {"cpu": 45, "tasks": []}})
    apps = [a for a in c.apps() if not a["protected"]]
    assert c.busy(apps) == {"Claude": "is running bash, powershell",
                            "Spotify": "is working hard (using 45 percent of a processor core)"}
    c.api.hung_windows.add(9)
    assert c.busy(apps)["Notepad"] == "is not responding"
    assert "Calculator" not in c.busy(apps)


def test_bluetooth_is_read_back_before_anything_is_claimed():
    c = control()
    assert c.bluetooth(None) == {"state": "off", "changed": False}
    assert c.bluetooth("on") == {"state": "on", "changed": True, "failed": False}
    assert c.bluetooth("on") == {"state": "on", "changed": False, "already": True}
    assert c.api.calls.count(("bluetooth", "on")) == 1

    class Stubborn(FakeApi):
        def bluetooth(self, state):
            return "off"

    assert SystemControl({}, api=Stubborn(DESKTOP)).bluetooth("on") == {"state": "off", "changed": False, "failed": True}


def test_settings_are_only_ever_read():
    c = control()
    assert c.setting("internet") == {"name": "internet", "known": True, "on": True, "detail": "HomeNet", "signal": 80}
    assert c.setting("wifi")["detail"] == "HomeNet" and c.setting("network")["name"] == "wifi"
    assert c.setting("energy_saver")["on"] is False and c.setting("hotspot")["on"] is False
    assert c.setting("night_light")["known"] and c.setting("airplane")["on"] is False
    assert c.setting("brightness")["known"] is False
    assert not any(call[0] in ("bluetooth", "lock", "close") for call in c.api.calls)          # nothing was touched

    class Unreadable(FakeApi):
        def night_light(self):
            return None

        def wifi(self):
            return {"ssid": None, "signal": None, "present": False}

    odd = SystemControl({}, api=Unreadable(DESKTOP))
    assert odd.setting("night_light") == {"name": "night_light", "known": False, "on": None, "detail": None}
    assert odd.setting("wifi")["absent"] is True


def test_the_screen_can_only_be_locked():
    c = control()
    assert c.screen("lock") == {"kind": "lock"} and ("lock",) in c.api.calls
    assert c.screen("display_off") == {"kind": "lock"}                          # whatever is asked, only a lock can happen
    assert not hasattr(WinApi, "display_off") and not hasattr(WinApi, "screensaver")


def test_volume_is_read_from_windows_and_reported_as_it_really_is():
    c = control()
    assert c.volume("up", 5) == {"action": "up", "steps": 5, "level": 40, "muted": False}
    assert c.volume("down", 99)["level"] == 0                                    # 25 steps at most, never below zero
    assert c.volume("set", level=55)["level"] == 55
    assert c.volume("set", level=200)["level"] == 100
    assert c.volume("mute")["muted"] is True and c.volume("unmute")["muted"] is False


def test_volume_falls_back_to_the_keys_when_windows_will_not_say():
    class NoAudio(FakeApi):
        def volume(self, action, level=None):
            raise OSError("no audio service")

    c = SystemControl({}, api=NoAudio(DESKTOP))
    assert c.volume("up", 4) == {"action": "up", "steps": 4, "level": None, "muted": None, "keys": True}
    c.volume("set", level=30)
    c.volume("mute")
    assert c.api.calls == [("key", 0xAF, 4), ("key", 0xAE, 50), ("key", 0xAF, 15), ("key", 0xAD, 1)]


# ------------------------------------------------------------------ folders
def test_folders_are_found_by_the_names_people_use(tmp_path):
    (tmp_path / "Soul_Projects").mkdir()
    (tmp_path / "Documents" / "Lecture Notes").mkdir(parents=True)
    assert folders.find("the pictures folder".replace(" folder", ""), home=tmp_path) == ("shell:My Pictures", "pictures")
    assert folders.find("downloads", home=tmp_path)[0] == "shell:Downloads"
    assert folders.find("soul projects", home=tmp_path) == (str(tmp_path / "Soul_Projects"), "Soul_Projects")
    assert folders.find("lecture notes", home=tmp_path)[1] == "Lecture Notes"
    assert folders.find("nonsense folder", home=tmp_path) is None
    mine = {"thesis": str(tmp_path / "Soul_Projects")}
    assert folders.find("my thesis", mine, tmp_path) == (str(tmp_path / "Soul_Projects"), "thesis")


def test_opening_a_folder_is_pretended_in_a_dry_run():
    assert folders.open_folder("shell:Downloads", dry_run=True) is True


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
    assert "Calculator" in said(jarvis)[-1] and "The JARVIS screen" not in said(jarvis)[-1]
    assert jarvis.last["intent"] == "windows"


def test_which_video_is_playing(jarvis):
    jarvis.handle("which video is playing")
    assert "Shape of You - Ed Sheeran" in said(jarvis)[-1] and "YouTube" in said(jarvis)[-1]
    jarvis.system = control([(1, "Calculator", "ApplicationFrameHost")])
    jarvis.handle("which video is playing")
    assert "window titles" in said(jarvis)[-1]


def test_which_window_is_in_front_skips_the_jarvis_screen(jarvis):
    jarvis.handle("which window is in front")
    assert "Calculator" in said(jarvis)[-1]
    jarvis.system = control(front=5)
    jarvis.handle("which window is in front")
    assert "VS Code" in said(jarvis)[-1] and "Soul_Projects" in said(jarvis)[-1]


def test_closing_one_calm_app_just_does_it(jarvis):
    jarvis.handle("close calculator")
    assert ("close", 2) in jarvis.system.api.calls and jarvis.pending is None
    assert jarvis.last["result"] == {"closed": ["Calculator"], "left": []}


def test_file_explorer_and_claude_can_now_be_closed(jarvis):
    jarvis.handle("close file explorer")
    assert ("close", 10) in jarvis.system.api.calls and "File Explorer" in said(jarvis)[-1]
    jarvis.handle("close claude")
    assert ("close", 7) in jarvis.system.api.calls                                  # idle, so no question
    assert jarvis.last["result"]["closed"] == ["Claude"]


def test_an_app_that_is_not_open(jarvis):
    jarvis.handle("close zoom")
    assert "zoom" in said(jarvis)[-1].lower() and jarvis.system.api.calls == []
    assert jarvis.last["result"]["error"] == "not_open"


def test_the_terminal_is_never_closed_even_when_asked(jarvis):
    jarvis.handle("close windows terminal")
    assert jarvis.system.api.calls == [] and jarvis.last["result"]["error"] == "protected"


def test_a_busy_app_is_mentioned_first_and_closed_only_after_a_second_yes(jarvis):
    jarvis.system = control(load={70: {"cpu": 0, "tasks": ["bash", "powershell"]}})
    jarvis.handle("close claude")
    assert jarvis.pending["kind"] == "confirm" and jarvis.system.api.calls == []           # nothing closed yet
    assert "Claude is running bash, powershell" in said(jarvis)[-1] and "still want" in said(jarvis)[-1].lower()
    sheet = jarvis.hud.of("briefing")[-1]
    assert sheet["type"] == "confirm" and sheet["items"] == ["Claude"] and "running bash" in sheet["note"]
    jarvis.handle("yes")
    assert jarvis.system.api.calls == [("close", 7)] and jarvis.pending is None


def test_no_to_the_busy_question_leaves_it_running(jarvis):
    jarvis.system = control(load={70: {"cpu": 90, "tasks": []}})
    jarvis.handle("close claude")
    jarvis.handle("no")
    assert jarvis.system.api.calls == [] and jarvis.pending is None
    assert said(jarvis)[-1] in jarvis.persona.lines["busy_no"]


def test_close_everything_asks_once_for_all_and_again_for_the_busy_ones(jarvis):
    jarvis.system = control(load={70: {"cpu": 0, "tasks": ["node"]}})
    jarvis.handle("close everything")
    sheet = jarvis.hud.of("briefing")[-1]
    assert sheet["type"] == "confirm" and "Claude" in sheet["items"] and "Windows Terminal" in sheet["kept"]
    assert jarvis.system.api.calls == []                                                   # nothing closes before the first yes
    jarvis.handle("yes please")
    closed = sorted(c[1] for c in jarvis.system.api.calls)
    assert closed == [2, 3, 4, 5, 6, 9, 10] and 7 not in closed                             # everything but Claude
    assert jarvis.pending is not None and "Claude is running node" in said(jarvis)[-1]
    jarvis.handle("yes")
    assert ("close", 7) in jarvis.system.api.calls and jarvis.pending is None
    assert jarvis.last["args"] == {"confirmed": True}


def test_close_everything_then_no_to_the_busy_one_keeps_only_that_one(jarvis):
    jarvis.system = control(load={70: {"cpu": 0, "tasks": ["node"]}})
    jarvis.handle("close everything")
    jarvis.handle("yes")
    jarvis.handle("no")
    assert ("close", 7) not in jarvis.system.api.calls and ("close", 2) in jarvis.system.api.calls


def test_closing_a_browser_asks_first_and_never_touches_the_jarvis_screen(jarvis):
    jarvis.handle("close chrome")
    assert jarvis.pending["kind"] == "confirm" and jarvis.system.api.calls == []
    assert jarvis.hud.of("briefing")[-1]["items"] == ["Google Chrome"]
    jarvis.handle("yes")
    assert jarvis.system.api.calls == [("close", 3)] and jarvis.pending is None


def test_no_leaves_everything_open(jarvis):
    jarvis.handle("close everything")
    jarvis.handle("no")
    assert jarvis.system.api.calls == [] and jarvis.pending is None
    assert jarvis.hud.of("briefing")[-1] == {"type": "dismiss"} and jarvis.last["result"] == {"cancelled": True}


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
    assert jarvis.last["result"] == {"closed": [], "left": ["Word"]} and "save" in said(jarvis)[-1].lower()


def test_laptop_status(jarvis):
    jarvis.handle("can you look at my storage")
    sheet = jarvis.hud.of("briefing")[-1]
    assert sheet["type"] == "status" and {"cpu", "ram", "disk", "battery"} <= set(sheet) and "gigabytes" in said(jarvis)[-1]
    jarvis.handle("how's my laptop doing")
    assert "percent" in said(jarvis)[-1]


def test_bluetooth_in_the_engine(jarvis):
    jarvis.handle("is bluetooth on")
    assert said(jarvis)[-1] in jarvis.persona.lines["bluetooth_state_off"]
    jarvis.handle("turn bluetooth on")
    assert said(jarvis)[-1] in jarvis.persona.lines["bluetooth_switched_on"] and jarvis.system.api.radio == "on"
    assert jarvis.hud.of("briefing")[-1]["value"] == "ON"
    jarvis.handle("turn bluetooth on")
    assert said(jarvis)[-1] in jarvis.persona.lines["bluetooth_already_on"]


def test_settings_questions_are_answered_and_changes_are_declined(jarvis):
    jarvis.handle("is my internet on")
    assert "HomeNet" in said(jarvis)[-1] and jarvis.hud.of("briefing")[-1]["value"] == "ONLINE"
    jarvis.handle("which wifi am I connected to")
    assert "HomeNet" in said(jarvis)[-1] and "80" in said(jarvis)[-1]
    jarvis.handle("is my energy saver on")
    assert said(jarvis)[-1] in [l.format(label="Energy saver") for l in jarvis.persona.lines["setting_off"]]
    jarvis.handle("is night light on")
    assert "Night light" in said(jarvis)[-1]
    jarvis.handle("is my hotspot on")
    assert "hotspot" in said(jarvis)[-1].lower() and jarvis.hud.of("briefing")[-1]["value"] == "OFF"
    jarvis.handle("turn on night light")
    assert jarvis.last["result"] == {"declined": "night_light"} and "Night light" in said(jarvis)[-1]
    assert not any(c[0] in ("bluetooth", "lock") for c in jarvis.system.api.calls)


def test_a_setting_windows_cannot_show_is_said_plainly(jarvis):
    jarvis.system.api.night_light = lambda: None
    jarvis.handle("is night light on")
    assert "can't read" in said(jarvis)[-1] or "won't tell" in said(jarvis)[-1]


def test_the_display_and_the_screen_saver_are_declined(jarvis):
    for sentence in ("turn off the screen", "start the screen saver"):
        jarvis.handle(sentence)
        assert said(jarvis)[-1] in jarvis.persona.lines["not_allowed_screen"]
    assert jarvis.system.api.calls == []


def test_the_screen_is_locked_after_he_has_spoken(jarvis):
    jarvis.handle("lock my laptop")
    assert said(jarvis)[-1] in jarvis.persona.lines["screen_lock"] and jarvis.system.api.calls == [("lock",)]


def test_volume_in_the_engine(jarvis):
    jarvis.handle("turn the volume up")
    assert "40 percent" in said(jarvis)[-1] and jarvis.hud.of("briefing")[-1]["level"] == 40
    jarvis.handle("mute")
    assert said(jarvis)[-1] in jarvis.persona.lines["volume_muted"]
    jarvis.handle("unmute")
    assert said(jarvis)[-1] in jarvis.persona.lines["volume_unmuted"]
    jarvis.handle("set the volume to 200")                                     # never a blast: asked to say it again
    assert said(jarvis)[-1] in jarvis.persona.lines["volume_range"]


def test_asking_the_volume_reads_it_and_never_sets_it(jarvis):
    jarvis.handle("what's my volume")
    assert jarvis.last["intent"] == "volume" and "percent" in said(jarvis)[-1]
    assert not [c for c in jarvis.system.api.calls if c[0] == "volume" and c[1] == "set"]


def test_asking_the_volume_when_windows_will_not_say_does_not_press_keys():
    class NoAudio(FakeApi):
        def volume(self, action, level=None):
            raise OSError("no audio service")

    c = SystemControl({}, api=NoAudio(DESKTOP))
    assert c.volume("get") == {"action": "get", "level": None, "muted": None, "unreadable": True}
    assert c.api.calls == []                                                    # not a single volume key


def test_a_rewrite_never_sets_a_volume_nobody_asked_for(jarvis):
    jarvis.brain.rewrite = lambda text: "set the volume to 50"
    assert jarvis._rewritten("how much is my loudness") is None
    assert jarvis._rewritten("put the loudness to 50") is not None


def test_powershell_errors_are_shown_without_the_xml_wrapper():
    from jarvis.skills.system import _clean_error
    wrapped = ('#< CLIXML\n<Objs><Obj S="progress"><TN><T>System.Management.Automation.PSCustomObject</T></TN></Obj>'
               '<S S="Error">Add-Type : Cannot add type._x000D__x000A_</S></Objs>')
    assert _clean_error(wrapped) == "Add-Type : Cannot add type."


def test_a_folder_is_opened_by_name(jarvis):
    jarvis.handle("open file explorer and open pictures folder in it")
    assert jarvis.last["intent"] == "open_folder" and jarvis.last["result"] == {"folder": "pictures"}
    assert "pictures" in said(jarvis)[-1].lower() and jarvis.hud.of("briefing")[-1]["icon"] == "▤"
    jarvis.handle("open the zzzz folder")
    assert said(jarvis)[-1] in [l.format(name="zzzz") for l in jarvis.persona.lines["folder_missing"]]


def test_every_new_persona_line_exists_and_fills_in():
    from jarvis.persona import Persona

    persona = Persona(rng=random.Random(1))
    values = {"windows_list": dict(count=3, apps="A, B and C"), "windows_more": dict(count=9, apps="A", more=4),
              "close_confirm": dict(apps="A and B"), "close_stuck": dict(done="A", left="B"),
              "status_storage": dict(percent=48, free=240, total=476), "status_all": dict(cpu=9, ram=56, free=500, power="x"),
              "bluetooth_failed": dict(state="off"), "volume_set": dict(level=40), "volume_level": dict(level=40),
              "now_playing": dict(service="YouTube", title="T"), "folder_opened": dict(folder="pictures"),
              "folder_missing": dict(name="x"), "internet_up": dict(detail="Net"), "wifi_connected": dict(ssid="N", signal=70),
              "setting_on": dict(label="Night light"), "setting_unknown": dict(label="night light"),
              "not_allowed_setting": dict(label="Night light"), "busy_confirm": dict(app="Claude", why="is running bash"),
              "busy_confirm_many": dict(apps="A and B"), "not_allowed_screen": {}, "busy_no": {}, "resume_go": {}, "resume_nothing": {}}
    for key, fill in values.items():
        for _ in range(6):
            line = persona.line(key, address=False, **fill)
            assert line and "{" not in line, (key, line)


# ------------------------------------------------------------------ C's second live test
def test_how_many_chrome_profiles_are_open(jarvis):
    jarvis.system = control(DESKTOP + [(20, "Maps - Google Chrome - Work", "chrome"), (21, "Inbox - Google Chrome - Work", "chrome")], front=3)
    jarvis.handle("how many chrome profiles are open")
    assert jarvis.last["intent"] == "windows" and jarvis.last["result"]["profiles"] == 2
    assert "Work" in said(jarvis)[-1] and "3 windows" in said(jarvis)[-1]


def test_one_chrome_profile_and_none(jarvis):
    jarvis.system = control(DESKTOP, front=3)
    jarvis.handle("which chrome profiles are open")
    assert said(jarvis)[-1] in [l.format(windows="1 window") for l in jarvis.persona.lines["chrome_profiles_one"]]
    jarvis.system = control([(5, "Soul_Projects - Visual Studio Code", "Code")], front=5)
    jarvis.handle("how many chrome windows are open")
    assert said(jarvis)[-1] in jarvis.persona.lines["chrome_none"]


@pytest.mark.parametrize("spoken,names,new_chat", [
    ("open claude and start a new chat", ["claude"], True), ("open claude for a new chat", ["claude"], True),
    ("open cloud and start a new chat", ["cloud"], True), ("open chat gpt on chrome", ["chat gpt"], False),
    ("open chatgpt", ["chatgpt"], False)])
def test_open_an_app_with_a_new_chat_or_on_chrome(spoken, names, new_chat):
    from jarvis.router import route_rules
    c = route_rules(spoken)
    assert c.intent == "open_apps" and c.args["names"] == names and bool(c.args.get("new_chat")) == new_chat


def test_asking_to_stop_while_he_waits_for_a_profile_cancels_the_question(jarvis):
    jarvis.pending = {"kind": "profile", "tries": 0, "finish": lambda profile: ("never", {})}
    for word in ("stop", "that's enough", "never mind", "enough"):
        jarvis.pending = {"kind": "profile", "tries": 0, "finish": lambda profile: ("never", {})}
        jarvis.handle(word)
        assert jarvis.pending is None and said(jarvis)[-1] in jarvis.persona.lines["cancel"]


def test_close_all_chrome_profiles_means_chrome():
    c = control()
    assert [a["name"] for a in c.match("all chrome profiles")] == ["Google Chrome"]
    assert [a["name"] for a in c.match("every chrome window")] == ["Google Chrome"]


def test_an_open_settings_window_is_listed_and_can_be_closed():
    c = control(DESKTOP + [(30, "Settings", "ApplicationFrameHost")])
    assert [a["name"] for a in c.match("settings")] == ["Settings"]


def test_when_windows_audio_class_is_missing_the_keys_are_used_without_trying_again():
    calls = []

    class NoClass(FakeApi):
        def volume(self, action, level=None):
            calls.append(action)
            raise OSError('Retrieving the COM class factory failed: 80040154 Class not registered')

    c = SystemControl({}, api=NoClass(DESKTOP))
    assert c.volume("set", level=30)["keys"] is True and len(calls) == 1
    assert c.volume("up", 2)["keys"] is True and c.volume("get")["unreadable"] is True
    assert len(calls) == 1                                                       # PowerShell is not tried a second time


def test_hey_jee_wakes_him():
    from jarvis.router import spoken_wake
    assert spoken_wake("Hey Jee!") == ("weak", "")
