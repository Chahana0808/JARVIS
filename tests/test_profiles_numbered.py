"""Choosing a Chrome profile by number, and the shorter question (from C's live test, 2026-11-13)."""
import json
import random

import pytest

from jarvis.skills import chrome
from jarvis.skills.chrome import ordinal

# Made-up profiles. C's real profile names are private and never appear in the repository.
STATE = {"profile": {"info_cache": {
    "Default": {"name": "Maya Personal"}, "Profile 15": {"name": "Maya Fun"}, "Profile 22": {"name": "Fun"},
    "Profile 11": {"name": "Extra"}, "Profile 3": {"name": "State University"}, "Profile 7": {"name": "Rohan"},
    "Profile 9": {"name": "Meera"}, "Profile 27": {"name": "Anna.pk"}}}}
ORDER = ["Maya Personal", "Maya Fun", "Fun", "Extra", "State University"]      # the "most used five"
ALIASES = {"personal": "Maya Personal", "college": "State University", "university": "State University"}


@pytest.fixture
def profiles(tmp_path):
    path = tmp_path / "Local State"
    path.write_text(json.dumps(STATE), encoding="utf-8")
    return chrome.list_profiles(path)


@pytest.mark.parametrize("said, number", [
    ("first", 1), ("the first one", 1), ("number one", 1), ("one", 1), ("1", 1), ("1st", 1),
    ("second", 2), ("second one", 2), ("2nd profile", 2), ("number two", 2),
    ("third", 3), ("the third profile", 3),
    ("fifth one", 5), ("the fifth one", 5), ("number 5", 5), ("5th", 5), ("five", 5),
    ("sixth one", 6), ("six", 6), ("tenth", 10), ("number ten", 10), ("profile 9", 9),
    ("Number one, please.", 1),
])
def test_numbers_in_every_form(said, number):
    assert ordinal(said) == number


@pytest.mark.parametrize("said", ["rohan", "Maya Fun", "personal", "the extra one", "banana", "", "anna 2010"])
def test_a_name_is_never_mistaken_for_a_number(said):
    assert ordinal(said) is None


def test_the_order_list_sets_the_numbering(profiles):
    numbered = chrome.ordered(profiles, ORDER, ALIASES)
    assert [p.name for p in numbered[:5]] == ORDER                # your five come first, in your order
    assert [p.name for p in numbered[5:]] == ["Rohan", "Meera", "Anna.pk"]   # the rest, in Chrome's own order
    assert len(numbered) == len(profiles) == 8 and len({p.dir for p in numbered}) == 8   # nobody lost or doubled
    # An empty order falls back to Chrome's own order.
    assert [p.dir for p in chrome.ordered(profiles, [], ALIASES)] == [p.dir for p in profiles]


def test_picking_by_position(profiles):
    numbered = chrome.ordered(profiles, ORDER, ALIASES)
    pick = lambda said: [p.name for p in chrome.match(said, profiles, ALIASES, numbered)]  # noqa: E731
    assert pick("first") == ["Maya Personal"]
    assert pick("the second one") == ["Maya Fun"]
    assert pick("number five") == ["State University"]
    assert pick("sixth one") == [numbered[5].name]
    assert pick("12") == [] and pick("tenth") == []              # past the end of the list: unknown
    assert pick("Fun") == ["Fun"]                                # a name still works while numbers are on
    assert pick("college") == ["State University"]


def test_a_near_miss_of_a_nickname(profiles):
    # C's microphone heard "Person" for "personal".
    assert [p.name for p in chrome.match("person", profiles, ALIASES)] == ["Maya Personal"]
    assert chrome.match("banana", profiles, ALIASES) == []


# ------------------------------------------------------------------ the conversation
@pytest.fixture
def jarvis(profiles):
    from jarvis.engine import Jarvis
    from jarvis.skills.apps import AppIndex

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.apps = AppIndex(apps=[{"name": "Google Chrome", "id": "chrome"}, {"name": "Spotify", "id": "sp"}],
                      aliases={"chrome": "Google Chrome"}, websites={"youtube": "https://www.youtube.com"})
    j.profiles, j.chrome_aliases, j.chrome_cfg = profiles, ALIASES, {"default_profile": "ask"}
    j.profile_order = chrome.ordered(profiles, ORDER, ALIASES)
    j.persona.rng = random.Random(3)
    return j


def spoken(jarvis):
    return [detail for state, detail in jarvis.events if state == "jarvis"]


def shown(jarvis):
    return [detail for state, detail in jarvis.events if state == "profiles"]


def test_he_asks_a_short_question_and_prints_the_numbered_list(jarvis):
    jarvis.handle("search ironman on youtube")
    question = spoken(jarvis)[-1]
    assert "Maya" not in question and "Extra" not in question and "," not in question   # no names spoken
    assert "profile" in question.lower()
    listing = shown(jarvis)[-1]
    assert "1. Maya Personal" in listing and "5. State University" in listing and "8. " in listing


@pytest.mark.parametrize("answer, profile", [
    ("first", "Maya Personal"), ("the third one", "Fun"), ("number five", "State University"),
    ("fourth", "Extra"), ("sixth one", "Rohan"), ("seven", "Meera"),
])
def test_answering_with_a_number(jarvis, answer, profile):
    jarvis.handle("search ironman on youtube")
    jarvis.handle(answer)
    assert jarvis.pending is None and jarvis.last["result"]["profile"] == profile


def test_an_unclear_answer_shows_the_list_again(jarvis):
    jarvis.handle("open youtube")
    jarvis.events.clear()
    jarvis.handle("we're smooth")                       # what the microphone made of a real answer
    assert jarvis.pending is not None
    assert shown(jarvis) and "number" in spoken(jarvis)[-1].lower()


def test_a_misheard_answer_gets_a_second_opinion(jarvis):
    import numpy as np

    asked = []
    jarvis.stt.careful = lambda audio: asked.append(1) or "The second one."
    jarvis.handle("search ironman on youtube")
    jarvis.handle("we're smooth", audio=np.zeros(16000, np.float32))      # what the fast model heard
    assert asked and jarvis.pending is None and jarvis.last["result"]["profile"] == "Maya Fun"


def test_no_second_opinion_when_the_first_answer_was_clear(jarvis):
    import numpy as np

    jarvis.stt.careful = lambda audio: pytest.fail("the careful model should not have been used")
    jarvis.handle("open youtube")
    jarvis.handle("third", audio=np.zeros(16000, np.float32))
    assert jarvis.pending is None and jarvis.last["result"]["profile"] == "Fun"


@pytest.mark.parametrize("answer", ["just take in one", "any", "whichever", "just pick one", "doesn't matter"])
def test_any_profile_will_do(jarvis, answer):
    jarvis.handle("open youtube")
    jarvis.handle(answer)
    assert jarvis.pending is None and jarvis.last["result"]["profile"] is None


def test_opening_chrome_itself_asks_for_a_profile(jarvis):
    jarvis.handle("open chrome")
    assert jarvis.pending is not None and shown(jarvis)
    jarvis.handle("second")
    assert jarvis.last["result"]["sites"] == ["Google Chrome"] and jarvis.last["result"]["profile"] == "Maya Fun"


def test_opening_chrome_on_a_named_profile_needs_no_question(jarvis):
    jarvis.handle("open google chrome on extra account")
    assert jarvis.pending is None and jarvis.last["result"]["profile"] == "Extra"
    jarvis.handle("open chrome on the fifth profile")
    assert jarvis.pending is None and jarvis.last["result"]["profile"] == "State University"


def test_a_site_name_keeps_its_capitals_when_a_name_is_added():
    from jarvis.persona import Persona

    persona = Persona({"user_name": "C", "nicknames": [], "lines": {"s": ["{site}, searching for {query}."]}})
    for _ in range(20):          # the name goes at the start or the end; YouTube keeps its capitals either way
        assert persona.line("s", site="YouTube", query="cats", address=True) in {
            "C, YouTube, searching for cats.", "YouTube, searching for cats, C."}
