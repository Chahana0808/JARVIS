"""Phase 7: opening ChatGPT / Claude the way C wants, and starting with Windows."""
import random

import pytest

from jarvis import autostart, router
from jarvis.skills import chrome


# ------------------------------------------------------------------ ChatGPT and Claude
@pytest.fixture
def jarvis(monkeypatch):
    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.persona.rng = random.Random(1)
    j.profiles = [chrome.Profile("Default", "Personal"), chrome.Profile("Profile 1", "Work")]
    j.profile_order = chrome.ordered(j.profiles, None, {})
    j.opened = []
    monkeypatch.setattr(chrome, "open_url", lambda url, profile=None, dry_run=False: j.opened.append((url, profile)) or True)
    return j


def _claude_is_installed(j):
    from jarvis.skills.apps import find_all

    return any(m.kind == "app" and m.name == "Claude" for m in find_all("claude", j.apps))


def test_claude_on_a_profile_opens_the_website_in_that_profile(jarvis):
    jarvis.handle("open claude on my work profile")
    assert jarvis.opened == [("https://claude.ai/new", "Profile 1")]


def test_claude_in_chrome_asks_the_profile_then_opens_the_website(jarvis):
    jarvis.handle("open claude in chrome")
    assert jarvis.opened == [] and jarvis.pending["kind"] == "profile"
    jarvis.handle("personal")
    assert jarvis.opened == [("https://claude.ai/new", "Default")]


def test_plain_open_claude_opens_the_app_when_it_is_installed(jarvis):
    if not _claude_is_installed(jarvis):
        pytest.skip("the Claude app is not installed on this machine")
    jarvis.handle("open claude")
    assert jarvis.opened == [] and jarvis.pending is None


@pytest.mark.parametrize("said, profile", [("open chatgpt on my personal profile", "Default"), ("open chat gpt on work profile", "Profile 1")])
def test_chatgpt_on_a_profile_opens_chatgpt_there(jarvis, said, profile):
    jarvis.handle(said)
    assert jarvis.opened == [("https://chatgpt.com", profile)]


@pytest.mark.parametrize("said", ["open chatgpt", "open chat gpt", "open gpt"])
def test_chatgpt_without_a_profile_asks_which(jarvis, said):
    jarvis.handle(said)
    assert jarvis.opened == [] and jarvis.pending["kind"] == "profile"
    jarvis.handle("work")
    assert jarvis.opened == [("https://chatgpt.com", "Profile 1")]


def test_in_chrome_is_remembered_by_the_router():
    assert router.route_rules("open claude in chrome").args.get("browser") is True
    assert "browser" not in router.route_rules("open claude").args


# ------------------------------------------------------------------ starting with Windows
@pytest.mark.parametrize("said, action", [
    ("start with windows", "on"), ("turn on auto start", "on"), ("start automatically when the laptop starts", "on"),
    ("jarvis start yourself when windows starts", "on"), ("enable autostart", "on"),
    ("don't start with windows", "off"), ("turn off auto start", "off"), ("disable autostart", "off"),
    ("stop starting with windows", "off"), ("is auto start on", "status"), ("do you start with windows", "status"),
])
def test_ways_of_asking_about_starting_with_windows(said, action):
    cmd = router.route_rules(said)
    assert cmd is not None and cmd.intent == "autostart" and cmd.args["action"] == action, said


@pytest.mark.parametrize("said", ["start chrome", "open windows settings", "start the timer", "start spotify"])
def test_starting_apps_is_not_auto_start(said):
    cmd = router.route_rules(said)
    assert cmd is None or cmd.intent != "autostart"


def test_the_startup_file_is_made_and_removed(tmp_path):
    target = autostart.turn_on(tmp_path)
    text = target.read_text(encoding="utf-8")
    assert target.name == "JARVIS.cmd" and autostart.MARK in text and "--startup" in text and "/min" in text
    assert autostart.is_on(tmp_path)
    assert autostart.turn_off(tmp_path) and not autostart.is_on(tmp_path)
    assert autostart.turn_off(tmp_path) is False


def test_someone_elses_file_of_the_same_name_is_never_deleted(tmp_path):
    (tmp_path / "JARVIS.cmd").write_text("@echo off\r\nrem not ours\r\n", encoding="utf-8")
    assert autostart.turn_off(tmp_path) is False and (tmp_path / "JARVIS.cmd").exists()


def test_a_second_copy_is_refused():
    import subprocess
    import sys

    from jarvis.__main__ import _only_copy

    if sys.platform != "win32":
        pytest.skip("Windows only")
    assert _only_copy() in (True, False)
    other = subprocess.run([sys.executable, "-c", "import jarvis.__main__ as m; print(m._only_copy())"], capture_output=True, text=True)
    assert other.stdout.strip() == "False"


# ------------------------------------------------------------------ the screen's themes
@pytest.mark.parametrize("said, name", [
    ("switch to the stark theme", "stark"), ("change the theme to mission", "mission"), ("use the classic look", "arc"),
    ("mission control theme", "mission"), ("try stark", "stark"), ("change the theme", "next"), ("next theme", "next"),
    ("show me another look", "next"), ("switch to the iron man theme", "stark"), ("switch to the christmas theme", "xmas"),
    ("christmas theme", "xmas"), ("use the holiday look", "xmas"), ("try xmas", "xmas"),
])
def test_ways_of_changing_the_theme(said, name):
    cmd = router.route_rules(said)
    assert cmd is not None and cmd.intent == "hud_theme" and cmd.args["name"] == name, said


@pytest.mark.parametrize("said", ["switch to chrome", "change the colour of the text", "use chrome", "next song"])
def test_other_sentences_are_not_a_theme_change(said):
    cmd = router.route_rules(said)
    assert cmd is None or cmd.intent != "hud_theme", said


def test_a_theme_change_reaches_the_screen(jarvis):
    sent = []
    jarvis._to_hud = lambda kind, data=None: sent.append((kind, data))
    jarvis.handle("switch to the stark theme")
    assert ("theme", {"name": "stark"}) in sent


def test_the_violet_theme_is_gone_and_the_new_ones_exist():
    from pathlib import Path

    static = Path(__file__).resolve().parent.parent / "jarvis" / "hud" / "static"
    css, themes, js = (static / "hud.css").read_text(encoding="utf-8"), (static / "themes.css").read_text(encoding="utf-8"), \
        (static / "hud.js").read_text(encoding="utf-8")
    assert 'data-theme="violet"' not in css and "violet" not in js.replace('an old saved "violet"', "")
    for name in ("stark", "mission", "xmas"):
        assert f'[data-theme="{name}"]' in themes and f"{name}:" in js
    assert '[data-theme="tron"]' not in themes and "tron:" not in js                                  # (removed at her request)
    assert 'id="theme-menu"' not in (static / "index.html").read_text(encoding="utf-8")               # (one click = next theme, no menu)
    assert '$("#theme").addEventListener("click", () => setTheme("next"))' in js
    decor = (static / "themes.js").read_text(encoding="utf-8")
    assert "const THEMES = { stark, mission, xmas };" in decor
    html = (static / "index.html").read_text(encoding="utf-8")
    assert 'href="themes.css"' in html and 'class="mark-tech"' in html


def test_the_classic_screen_before_phase_7_is_kept():
    from pathlib import Path

    saved = Path(__file__).resolve().parent.parent / "design" / "classic-2026-11-28"
    assert (saved / "hud.css").exists() and (saved / "index.html").exists() and (saved / "hud.js").exists()


def test_the_activity_log_columns_size_to_their_content():
    from pathlib import Path

    css = (Path(__file__).resolve().parent.parent / "jarvis" / "hud" / "static" / "hud.css").read_text(encoding="utf-8")
    assert "grid-template-columns: max-content minmax(44px, max-content) minmax(0, 1fr)" in css and "56px 48px 1fr" not in css



@pytest.mark.parametrize("said", ["switch to the tron theme", "try tron"])
def test_tron_is_no_longer_a_theme(said):
    cmd = router.route_rules(said)
    assert cmd is None or cmd.intent != "hud_theme" or cmd.args.get("name") != "tron"


def test_her_own_backdrop_picture_is_served_only_from_her_private_folder(tmp_path, monkeypatch):
    import http.client
    import threading

    from jarvis import settings
    from jarvis.hud.server import Hud

    (tmp_path / "data" / "backgrounds").mkdir(parents=True)
    (tmp_path / "data" / "backgrounds" / "xmas.jpg").write_bytes(b"\xff\xd8picture")
    monkeypatch.setattr(settings, "ROOT", tmp_path)
    hud = Hud(port=8791)
    hud.start()
    try:
        def get(path):
            c = http.client.HTTPConnection("127.0.0.1", 8791, timeout=5)
            c.request("GET", path)
            r = c.getresponse()
            return r.status, r.read()
        assert get("/bg/xmas") == (200, b"\xff\xd8picture")
        assert get("/bg/stark")[0] == 404                                     # no picture: the drawn scene is used
        assert get("/bg/..%2F..%2Fsecret")[0] == 404 and get("/bg/XMAS")[0] == 404
    finally:
        hud.stop()


# ------------------------------------------------------------------ her first auto-start (2026-11-29)
@pytest.mark.parametrize("heard", ["open vision studio coach", "open vision studio code", "open visual studio coach", "open visual studio"])
def test_misheard_visual_studio_code_still_opens_it(jarvis, heard):
    jarvis.handle(heard)
    said = " ".join(d for s, d in jarvis.events if s == "jarvis")
    assert "Visual Studio Code" in said and "couldn't find" not in said


def test_after_a_failed_open_the_bare_app_name_opens_it(jarvis):
    jarvis.handle("open blorptastic app")
    jarvis.events.clear()
    jarvis.handle("Visual Studio Code.", follow_up=True)
    assert ("understood", "open_apps {'names': ['visual studio code']} (via rules)") in jarvis.events


def test_a_bare_app_name_out_of_the_blue_is_not_opened(jarvis):
    jarvis.brain.chat = lambda text, name=None, now="": iter(["Quite."])
    jarvis.handle("notepad")
    assert not any(s == "understood" and d.startswith("open_apps") for s, d in jarvis.events)


def test_the_online_brain_is_told_it_cannot_do_things():
    from jarvis.llm import _CLOUD_RULE

    assert "never say you are opening" in _CLOUD_RULE


# ------------------------------------------------------------------ themes that do not exist (yet): a witty no
@pytest.mark.parametrize("said, asked", [
    ("switch to the new year theme", "new year"), ("jarvis switch to the new year theme", "new year"), ("use the halloween theme", "halloween"),
    ("diwali theme", "diwali"), ("change the theme to ocean", "ocean"), ("put on the batman theme", "batman"),
])
def test_an_unknown_theme_is_named_back(said, asked):
    cmd = router.route_rules(said)
    assert cmd.intent == "hud_theme" and cmd.args == {"name": "unknown", "asked": asked}


@pytest.mark.parametrize("said, name", [("jarvis switch to the christmas theme", "xmas"), ("change the theme to stark", "stark"),
                                        ("what themes do you have", "list"), ("list your themes", "list")])
def test_known_themes_and_the_list(said, name):
    assert router.route_rules(said).args["name"] == name


@pytest.mark.parametrize("said", ["switch to chrome", "switch to dark mode", "what is a theme park", "open the music app"])
def test_not_theme_requests(said):
    cmd = router.route_rules(said)
    assert cmd is None or cmd.intent != "hud_theme"


def test_the_witty_no_names_the_theme_and_the_real_ones_and_changes_nothing(jarvis):
    sent = []
    jarvis._to_hud = lambda kind, data=None: sent.append(kind)
    jarvis.handle("switch to the new year theme")
    said = " ".join(d for s, d in jarvis.events if s == "jarvis")
    assert "New Year" in said and "Classic, Stark, Mission and Christmas" in said and "theme" not in sent
