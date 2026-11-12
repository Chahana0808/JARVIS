"""The app finder: does a spoken name match the right Start Menu entry?"""
import pytest

from jarvis.skills.apps import AppIndex, open_apps, similarity

# A pretend Start Menu, so the test doesn't depend on what's installed.
START_MENU = [
    {"name": "WhatsApp", "id": "whatsapp-id"},
    {"name": "Spotify", "id": "spotify-id"},
    {"name": "LinkedIn", "id": "linkedin-id"},
    {"name": "Google Chrome", "id": "chrome-id"},
    {"name": "Microsoft Edge", "id": "edge-id"},
    {"name": "Word", "id": "word-id"},
    {"name": "WordPad", "id": "wordpad-id"},
    {"name": "Zoom Workplace", "id": "zoom-id"},
    {"name": "Calculator", "id": "calc-id"},
    {"name": "Telegram", "id": "telegram-id"},
    {"name": "WPS Office", "id": "wps-id"},
    {"name": "Password Manager", "id": "pw-id"},
]
ALIASES = {"what's up": "WhatsApp", "chrome": "Google Chrome", "calc": "Calculator", "code": "Visual Studio Code"}
WEBSITES = {"youtube": "https://www.youtube.com", "gmail": "https://mail.google.com"}


@pytest.fixture
def index():
    return AppIndex(apps=START_MENU, aliases=ALIASES, websites=WEBSITES)


@pytest.mark.parametrize("spoken, expected", [
    ("whatsapp", "WhatsApp"),
    ("Whatsapp", "WhatsApp"),
    ("whats app", "WhatsApp"),          # spacing
    ("what's up", "WhatsApp"),          # nickname from apps.yaml
    ("sportify", "Spotify"),            # spelling slip
    ("chrome", "Google Chrome"),
    ("edge", "Microsoft Edge"),         # one word of a longer name
    ("word", "Word"),                   # exact beats WordPad and Password Manager
    ("zoom", "Zoom Workplace"),
    ("calc", "Calculator"),
    ("telegram", "Telegram"),
])
def test_finds_apps(index, spoken, expected):
    match = index.find(spoken)
    assert match is not None and match.kind == "app" and match.name == expected


def test_websites_when_no_app_has_that_name(index):
    match = index.find("YouTube")
    assert match.kind == "web" and match.target == "https://www.youtube.com"


@pytest.mark.parametrize("spoken", ["photoshop", "xyz", "", "pa"])
def test_unknown_names_are_not_guessed(index, spoken):
    assert index.find(spoken) is None


def test_nickname_for_an_app_that_is_not_installed(index):
    assert index.find("code") is None    # Visual Studio Code isn't in the pretend Start Menu


def test_open_several_reports_what_was_missing(index):
    opened, missing = open_apps(["whatsapp", "linkedin", "photoshop", "spotify"], index, dry_run=True)
    assert opened == ["WhatsApp", "LinkedIn", "Spotify"]
    assert missing == ["photoshop"]


def test_names_run_together_without_commas(index):
    # Whisper really produced "Open WhatsApp LinkedIn and Spotify." from C's voice.
    opened, missing = open_apps(["whatsapp linkedin", "spotify"], index, dry_run=True)
    assert opened == ["WhatsApp", "LinkedIn", "Spotify"] and missing == []
    opened, missing = open_apps(["google chrome whatsapp youtube"], index, dry_run=True)
    assert opened == ["Google Chrome", "WhatsApp", "YouTube"] and missing == []
    opened, missing = open_apps(["whatsapp photoshop"], index, dry_run=True)
    assert opened == [] and missing == ["whatsapp photoshop"]     # can't be cut cleanly: nothing is guessed


def test_engine_folds_an_app_named_like_a_question_back_into_the_list():
    # "open spotify and what's up": the second half looks like a new sentence, but it's WhatsApp.
    from jarvis.skills.apps import find_all

    index = AppIndex(apps=START_MENU, aliases=ALIASES, websites=WEBSITES)
    assert [m.name for m in find_all("what's up", index)] == ["WhatsApp"]
    assert find_all("calculate 5 x 5", index) == []


def test_similarity_ordering():
    assert similarity("word", "Word") > similarity("word", "WordPad")
    assert similarity("chrome", "Google Chrome") > 80
    assert similarity("pa", "Password Manager") == 0
