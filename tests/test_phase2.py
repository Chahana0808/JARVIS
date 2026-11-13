"""Phase 2: searching websites, and choosing the Chrome profile."""
import json
import random

import pytest

from jarvis.router import route_rules, split_profile
from jarvis.skills import chrome, web


# ------------------------------------------------------------------ understanding a search
@pytest.mark.parametrize("said, site, query", [
    ("Search how to make a birthday card on YouTube", "youtube", "how to make a birthday card"),
    ("Open LinkedIn and search Satya Nadella", "linkedin", "satya nadella"),
    ("Hey Jarvis, open LinkedIn and search for Satya Nadella person", "linkedin", "satya nadella person"),
    ("search youtube for lo-fi music", "youtube", "lo-fi music"),
    ("Google best laptops under fifty thousand", "google", "best laptops under fifty thousand"),
    ("look up Taj Mahal on Wikipedia", "wikipedia", "taj mahal"),
    ("find pizza places near me on maps", "maps", "pizza places near me"),
    ("search for pasta recipes", "google", "pasta recipes"),
    ("search cats on you tube", "youtube", "cats"),
    ("play despacito on youtube", "youtube", "despacito"),
    ("play some jazz", "youtube", "some jazz"),
    ("Can you search flights to Goa for me?", "google", "flights to goa"),
])
def test_searches(said, site, query):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == "web_search", said
    assert cmd.args["site"] == site and cmd.args["query"] == query


def test_search_with_nothing_to_search_for():
    assert route_rules("search").intent == "search_what"
    assert route_rules("search for something").intent == "search_what"


def test_an_app_that_is_not_a_website_falls_through_to_open():
    cmd = route_rules("open spotify and search lo-fi")       # no such site entry for 'spotify and ...'
    assert cmd.intent in ("web_search", "open_apps")


@pytest.mark.parametrize("said, rest, profile", [
    ("open youtube on my personal profile", "open youtube", "personal"),
    ("search recipes on youtube in the college chrome profile", "search recipes on youtube", "college"),
    ("open gmail using my work profile", "open gmail", "work"),
    ("open youtube on personal chrome", "open youtube", "personal"),
    ("open youtube", "open youtube", None),
])
def test_the_profile_phrase_is_set_aside(said, rest, profile):
    assert split_profile(said) == (rest, profile)


def test_profile_travels_with_the_command():
    cmd = route_rules("search how to bake bread on youtube on my personal profile")
    assert cmd.args == {"site": "youtube", "query": "how to bake bread", "profile": "personal"}
    cmd = route_rules("open youtube on my college profile")
    assert cmd.intent == "open_apps" and cmd.args["profile"] == "college"


# ------------------------------------------------------------------ the web addresses
def test_search_addresses():
    assert web.search_url("youtube", "birthday card") == "https://www.youtube.com/results?search_query=birthday+card"
    assert web.search_url("google", "a&b?") == "https://www.google.com/search?q=a%26b"
    assert web.search_url("linkedin", "satya nadella").endswith("/all/?keywords=satya+nadella")
    assert web.search_url("linkedin", "satya nadella person").endswith("/people/?keywords=satya+nadella")
    assert web.search_url("instagram", "anything") == "https://www.instagram.com"     # home: it can't search
    assert web.search_url("nosuchsite", "x") is None


def test_site_names():
    assert web.find_site("you tube") == "youtube" and web.find_site("Linked In") == "linkedin"
    assert web.find_site("google maps") == "maps" and web.find_site("the wiki") == "wikipedia"
    assert web.find_site("photoshop") is None
    assert web.site_name("youtube") == "YouTube"


# ------------------------------------------------------------------ Chrome profiles
LOCAL_STATE = {"profile": {"info_cache": {
    "Profile 11": {"name": "Work"}, "Default": {"name": "Chahana"}, "Profile 3": {"name": "gsfcuniversity.ac.in"},
    "Profile 15": {"name": "Chahana"}, "Profile 7": {"name": "Rohan"}, "Profile 9": {"name": "Meera"}}}}
ALIASES = {"personal": "Default", "work": "Profile 11", "college": "Profile 3", "uni": "gsfcuniversity.ac.in"}


@pytest.fixture
def profiles(tmp_path):
    path = tmp_path / "Local State"
    path.write_text(json.dumps(LOCAL_STATE), encoding="utf-8")
    return chrome.list_profiles(path)


def test_profiles_are_read_in_order(profiles):
    assert [p.dir for p in profiles] == ["Default", "Profile 3", "Profile 7", "Profile 9", "Profile 11", "Profile 15"]
    assert chrome.list_profiles(profiles and __import__("pathlib").Path("nonexistent")) == []


@pytest.mark.parametrize("spoken, expected", [
    ("personal", ["Default"]),
    ("my work profile", ["Profile 11"]),
    ("college", ["Profile 3"]),
    ("uni", ["Profile 3"]),
    ("Rohan", ["Profile 7"]),
    ("rohon", ["Profile 7"]),              # a slight mishearing
    ("Meera", ["Profile 9"]),
    ("Profile 9", ["Profile 9"]),
    ("chahana", ["Default", "Profile 15"]),   # two profiles share this name: JARVIS must ask
    ("banana", []),
    ("", []),
])
def test_which_profile_was_meant(profiles, spoken, expected):
    assert [p.dir for p in chrome.match(spoken, profiles, ALIASES)] == expected


def test_what_jarvis_says_when_asking(profiles):
    assert chrome.spoken_options(profiles, ALIASES) == "Personal, Work or College"      # "uni" is the same profile as "college"
    assert chrome.spoken_options(profiles, {}) == "Chahana, Gsfcuniversity.ac.in, Rohan, Meera or Work"      # up to five options are listed


# ------------------------------------------------------------------ the whole conversation
@pytest.fixture
def jarvis(profiles):
    from jarvis.engine import Jarvis
    from jarvis.skills.apps import AppIndex

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.apps = AppIndex(apps=[{"name": "WhatsApp", "id": "wa"}, {"name": "Spotify", "id": "sp"}], aliases={},
                      websites={"youtube": "https://www.youtube.com", "gmail": "https://mail.google.com"})
    j.profiles, j.chrome_aliases, j.chrome_cfg = profiles, ALIASES, {"default_profile": "ask"}
    j.profile_order = chrome.ordered(profiles, [], ALIASES)
    j.persona.rng = random.Random(1)
    return j


def test_a_named_profile_needs_no_question(jarvis):
    jarvis.handle("search how to bake bread on youtube on my personal profile")
    assert jarvis.pending is None
    assert jarvis.last["result"]["profile"] == "Chahana" and jarvis.last["result"]["site"] == "youtube"


def test_without_a_profile_jarvis_asks_and_then_searches(jarvis):
    keep = jarvis.handle("search how to bake bread on youtube")
    assert keep is True and jarvis.pending is not None
    assert jarvis.last["result"]["asked"] == "profile"
    assert any(state == "profiles" for state, _ in jarvis.events)     # the numbered list was shown on screen
    jarvis.handle("college")
    assert jarvis.pending is None
    assert jarvis.last["intent"] == "profile_choice" and jarvis.last["result"]["profile"] == "gsfcuniversity.ac.in"


def test_opening_a_website_also_asks(jarvis):
    jarvis.handle("open whatsapp and youtube")
    assert jarvis.pending is not None
    assert jarvis.last["result"]["opened"] == ["WhatsApp"]     # the app opened at once; the site waits
    jarvis.handle("my work profile")
    assert jarvis.last["result"]["sites"] == ["YouTube"] and jarvis.last["result"]["profile"] == "Work"


def test_an_unclear_answer_is_asked_again_then_dropped(jarvis):
    jarvis.handle("open youtube")
    jarvis.handle("banana")
    assert jarvis.pending is not None                           # first miss: asks again
    jarvis.handle("banana")
    assert jarvis.pending is None                               # second miss: gives up politely


def test_a_name_two_profiles_share_gets_a_follow_up_question(jarvis):
    jarvis.handle("open youtube")
    jarvis.handle("chahana")
    assert jarvis.pending is not None
    jarvis.handle("personal")
    assert jarvis.pending is None


def test_any_means_the_profile_chrome_used_last(jarvis):
    jarvis.handle("open youtube")
    jarvis.handle("whichever")
    assert jarvis.pending is None and jarvis.last["result"]["profile"] is None


def test_cancelling_the_question(jarvis):
    jarvis.handle("open youtube")
    jarvis.handle("never mind")
    assert jarvis.pending is None


def test_a_default_profile_in_settings_skips_the_question(jarvis):
    jarvis.chrome_cfg = {"default_profile": "work"}
    jarvis.handle("open youtube")
    assert jarvis.pending is None and jarvis.last["result"]["profile"] == "Work"


def test_with_one_profile_there_is_nothing_to_ask(jarvis):
    jarvis.profiles = jarvis.profiles[:1]
    jarvis.handle("search cats on youtube")
    assert jarvis.pending is None and jarvis.last["result"]["site"] == "youtube"
