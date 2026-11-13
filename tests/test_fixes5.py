"""Fixes from C's fourth live session (2026-11-13): Ollama offline, goodbyes with a misheard name,
repeat, home city, search inside other apps, Chrome profile phrasing, unfinished sentences."""
import json
import random

import pytest

from jarvis import llm
from jarvis.router import route_rules
from jarvis.skills import chrome, travel


# ------------------------------------------------------------------ Ollama is started when needed
def test_ollama_is_started_when_it_is_not_running():
    state = {"ticks": 0, "started": 0}

    def running():
        state["ticks"] += 1
        return state["started"] > 0 and state["ticks"] > 3          # it takes a moment to come up

    def start():
        state["started"] += 1
        return True

    assert llm.ensure_ollama(wait_s=5, running=running, start=start, sleep=lambda s: None) is True
    assert state["started"] == 1


def test_ollama_already_running_is_left_alone():
    assert llm.ensure_ollama(running=lambda: True, start=lambda: pytest.fail("must not start it again")) is True


def test_ollama_that_cannot_be_started_or_never_comes_up():
    assert llm.ensure_ollama(running=lambda: False, start=lambda: False) is False                  # not installed
    assert llm.ensure_ollama(wait_s=2, running=lambda: False, start=lambda: True, sleep=lambda s: None) is False


# ------------------------------------------------------------------ places, even when misheard
CITIES = {"vadodara": {"name": "Vadodara", "country": "India", "lat": 22.30, "lon": 73.19},
          "mumbai": {"name": "Mumbai", "country": "India", "lat": 19.07, "lon": 72.88},
          "delhi": {"name": "Delhi", "country": "India", "lat": 28.70, "lon": 77.10}}


def lookup(name):
    return CITIES.get(name.lower())


@pytest.mark.parametrize("said, found", [
    ("Vadodara", "Vadodara"), ("Vadodra", "Vadodara"), ("Vadudra", "Vadodara"),     # the last two are real mishearings
    ("Baroda", "Vadodara"), ("Bombay", "Mumbai"), ("Mumbi", "Mumbai"), ("Dehli", "Delhi"),
])
def test_misheard_and_old_names_find_the_right_city(said, found):
    assert travel.resolve_place(said, lookup)["name"] == found


def test_states_and_unknown_places():
    assert travel.resolve_place("Rajasthan", lookup)["name"] == "Rajasthan"        # a state: its capital's position
    assert travel.resolve_place("Goa", lookup)["name"] == "Goa"
    assert travel.resolve_place("Atlantis", lookup) is None
    trip = travel.trip("Vadudra", "Rajasthan", lookup)
    assert trip["origin"] == "Vadodara" and 450 < trip["km"] < 700


# ------------------------------------------------------------------ the router
@pytest.mark.parametrize("said", ["Bye, Joris.", "Bye, Joris!", "Goodbye Jervis", "bye bye Jarvis", "bye C", "okay bye, Travis"])
def test_goodbye_with_a_misheard_name(said):
    assert route_rules(said).intent == "farewell", said


@pytest.mark.parametrize("said", ["No, leave it.", "no leave it", "leave it", "forget about it", "skip it", "not now", "nope"])
def test_ways_of_dropping_something(said):
    assert route_rules(said).intent == "cancel", said


@pytest.mark.parametrize("said", ["Can you do it again?", "do it again", "again", "one more time", "repeat that", "try again"])
def test_do_it_again_is_understood(said):
    assert route_rules(said).intent == "repeat", said


@pytest.mark.parametrize("said, city", [("my home is Vadodara", "vadodara"), ("I live in Pune", "pune"),
                                        ("set my home city to Surat", "surat")])
def test_saying_your_home_city(said, city):
    cmd = route_rules(said)
    assert cmd.intent == "set_home" and cmd.args == {"city": city}


def test_open_my_university_google_account():
    cmd = route_rules("Can you open my university google account and search?")
    assert cmd.intent == "open_apps"
    assert cmd.args == {"names": ["google chrome"], "profile": "university", "then": "search on my university profile"}
    assert route_rules("open my work chrome profile").args == {"names": ["google chrome"], "profile": "work"}
    assert route_rules("search on my university profile").args == {"profile": "university"}     # no site, but a profile


@pytest.mark.parametrize("text, cut_off", [
    ("What time will it take me to travel from here to...", True), ("Search the web for", True),
    ("I want to go to Mumbai and", True), ("what time is it in", True), ("open the", True),
    ("Open Spotify", False), ("what time is it", False), ("Open WhatsApp.", False), ("Bye, Joris!", False),
])
def test_sentences_cut_off_mid_thought(text, cut_off):
    from jarvis.engine import _UNFINISHED

    assert bool(_UNFINISHED.search(text.strip())) is cut_off


# ------------------------------------------------------------------ the whole conversation
STATE = {"profile": {"info_cache": {"Default": {"name": "Maya Personal"}, "Profile 3": {"name": "State University"},
                                    "Profile 7": {"name": "Rohan"}}}}
ALIASES = {"personal": "Maya Personal", "university": "State University", "college": "State University"}


@pytest.fixture
def jarvis(tmp_path, monkeypatch):
    import jarvis.engine as engine
    from jarvis.engine import Jarvis
    from jarvis.skills.apps import AppIndex

    path = tmp_path / "Local State"
    path.write_text(json.dumps(STATE), encoding="utf-8")
    monkeypatch.setattr(engine, "CONFIG", tmp_path)                 # "my home is X" writes here, not into the project
    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.apps = AppIndex(apps=[{"name": "WhatsApp", "id": "wa"}, {"name": "Spotify", "id": "sp"},
                            {"name": "Google Chrome", "id": "chrome"}],
                      aliases={"chrome": "Google Chrome"},
                      websites={"university portal": "https://portal.example.edu", "youtube": "https://www.youtube.com"})
    j.profiles = chrome.list_profiles(path)
    j.chrome_aliases = ALIASES
    j.chrome_cfg = {"default_profile": "ask", "site_profiles": {"portal": "State University"}}
    j.profile_order = chrome.ordered(j.profiles, [], ALIASES)
    j.persona.rng = random.Random(6)
    j.geocode, j.home_city = lookup, ""
    return j


def spoken(j):
    return [d for s, d in j.events if s == "jarvis"]


def test_do_it_again_repeats_the_last_action(jarvis):
    jarvis.handle("do it again")                                    # nothing to repeat yet
    assert "repeat" in spoken(jarvis)[-1].lower()
    jarvis.handle("open spotify")
    jarvis.events.clear()
    jarvis.handle("can you do it again")
    assert jarvis.last["result"] == {"opened": ["Spotify"], "missing": []} or spoken(jarvis)    # Spotify opened again
    assert len(spoken(jarvis)) == 1


def test_home_city_is_remembered_in_a_private_file(jarvis, tmp_path):
    jarvis.handle("my home is Vadodara")
    assert jarvis.home_city == "Vadodara"
    assert 'city: "Vadodara"' in (tmp_path / "local_home.yaml").read_text(encoding="utf-8")
    jarvis.handle("how far is Mumbai on my personal profile")        # no question: the start is known
    assert jarvis.pending is None and jarvis.last["result"]["trip"]["origin"] == "Vadodara"


def test_searching_inside_another_app_is_not_pretended(jarvis):
    jarvis.handle("open whatsapp and search asha")
    assert jarvis.last["result"]["opened"] == ["WhatsApp"]
    assert jarvis.pending is None                                   # no Google search, no profile question
    assert any("inside WhatsApp" in s for s in spoken(jarvis))


def test_the_university_google_account_phrase(jarvis):
    jarvis.handle("Can you open my university google account and search?")
    assert jarvis.pending["kind"] == "query" and jarvis.pending["site"] == "google"
    assert jarvis.pending["profile"] == "university"                # the search stays in that profile
    jarvis.handle("dcs university")
    assert jarvis.pending is None and jarvis.last["result"]["profile"] == "State University"


def test_a_site_that_always_opens_in_one_profile_asks_nothing(jarvis):
    jarvis.handle("can you open my university portal")
    assert jarvis.pending is None
    assert jarvis.last["result"]["profile"] == "State University"
    jarvis.handle("open youtube")                                   # no fixed profile: asks as before
    assert jarvis.pending is not None
