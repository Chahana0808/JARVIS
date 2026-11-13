"""Fixes from C's third live test: queries, 'time' vs journeys, time elsewhere, travel,
search inside an app, questions that must not swallow commands."""
import json
import random
from datetime import datetime, timezone

import pytest

from jarvis import router
from jarvis.router import parse_travel, route_rules
from jarvis.skills import basics, chrome, timezones, travel, web


# ------------------------------------------------------------------ search wording
@pytest.mark.parametrize("said, query", [
    ("Search the web for stock market news", "stock market news"),
    ("search about stop my good news", "stop my good news"),
    ("search for the best laptops online", "the best laptops online"),
    ("google the internet for cheap flights", "cheap flights"),
    ("Search Riya Sharma on LinkedIn", "riya sharma"),
    ("open spotify and search billie eilish on it", "billie eilish"),
    ("search minecraft on the web", "minecraft"),
])
def test_search_words_are_cleaned(said, query):
    assert route_rules(said).args["query"] == query


def test_open_a_site_and_search_without_saying_what():
    cmd = route_rules("Open LinkedIn and search.")
    assert cmd.intent == "search_what" and cmd.args == {"site": "linkedin"}
    assert route_rules("search on youtube").args == {"site": "youtube"}
    assert route_rules("open spotify and search").args == {"site": "spotify"}
    assert route_rules("search").args == {}                       # no site: plain "search for what?"


# ------------------------------------------------------------------ time is not always the clock
@pytest.mark.parametrize("said, dest, origin, mode", [
    ("What time will it take me to go from here to Mumbai", "mumbai", None, None),
    ("how long does it take to get to Delhi by car", "delhi", None, "driving"),
    ("how much time to travel from Vadodara to Goa", "goa", "vadodara", None),
    ("how far is Goa from Delhi", "goa", "delhi", None),
    ("directions to Mumbai", "mumbai", None, None),
    ("how long will it take to fly to London", "london", None, "flight"),
    ("how long does it take to walk to the station", "station", None, "walking"),
    ("navigate to Pune by bike", "pune", None, "bicycling"),
])
def test_journeys(said, dest, origin, mode):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == "travel", said
    assert {k: cmd.args[k] for k in ("origin", "destination", "mode")} == {"origin": origin, "destination": dest, "mode": mode}


@pytest.mark.parametrize("said", [
    "how much time will it take to learn guitar",
    "how long does it take to finish this project",
    "what time is it",
    "how long is the movie",
])
def test_not_every_how_long_is_a_trip(said):
    assert parse_travel(said) is None
    assert route_rules(said) is None or route_rules(said).intent != "travel"


@pytest.mark.parametrize("said, place", [
    ("What time is it in the US?", "us"),
    ("what's the time in London", "london"),
    ("what time is it in Tokyo right now", "tokyo"),
    ("tell me the time in New York", "new york"),
])
def test_time_in_another_place(said, place):
    cmd = route_rules(said)
    assert cmd.intent == "time" and cmd.args == {"place": place}


def test_the_clock_must_say_something_about_time():
    assert route_rules("Why does the clock shoot?") is None       # a real mishearing
    assert route_rules("what is the clock showing").intent == "time"
    assert route_rules("what time will it take to reach home") is None or route_rules("what time will it take to reach home").intent != "time"


@pytest.mark.parametrize("heard, call", [
    ("Okay, no worries.", False), ("Okay.", False), ("Alright then", False),
    ("Hey, Joe is", True), ("Hello", True), ("Travis", True), ("Hey Jarvis", True),
])
def test_what_counts_as_calling_him_in_the_follow_up_window(heard, call):
    assert router.is_wake_like(heard) is call


# ------------------------------------------------------------------ the time, said differently each time
def test_every_natural_way_of_saying_the_time():
    forms = [phrase for phrase, _ in basics.time_forms(datetime(2026, 11, 13, 13, 7))]
    assert forms[0] == "7 minutes past one"                       # the classic form comes first
    assert {"seven past one", "one oh seven", "just after one"} <= set(forms)
    forms = [p for p, _ in basics.time_forms(datetime(2026, 11, 13, 22, 24))]
    assert {"24 minutes past ten", "twenty-four past ten", "ten twenty-four", "nearly half past ten"} <= set(forms)
    forms = [p for p, _ in basics.time_forms(datetime(2026, 11, 13, 22, 47))]
    assert "thirteen to eleven" in forms and "ten forty-seven" in forms
    assert all("oh" not in p for p, _ in basics.time_forms(datetime(2026, 11, 13, 12, 5)))     # noon has no "noon oh five"


def test_the_wording_really_varies():
    rng = random.Random(5)
    said = {basics.time_values(datetime(2026, 11, 13, 13, 7), rng)["time_words"] for _ in range(60)}
    assert len(said) >= 4
    assert basics.time_values(datetime(2026, 11, 13, 13, 7))["time_words"] == "7 minutes past one"   # no rng: classic
    values = basics.time_values(datetime(2026, 11, 13, 13, 47), random.Random(1))
    assert values["time_words_ampm"].endswith("PM") or "midnight" in values["time_words_ampm"]
    assert "AM" not in basics.time_values(datetime(2026, 11, 13, 11, 58), random.Random(2))["time_words_ampm"].replace("noon", "")


# ------------------------------------------------------------------ time zones
def utc(y, m, d, h=0, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=timezone.utc)


def clock(place, when):
    return {name: t.strftime("%H:%M") for name, t in timezones.place_times(place, when)}


def test_time_zones_in_northern_winter():
    t = utc(2026, 11, 13, 7, 0)
    assert clock("new york", t) == {"New York": "02:00"}          # US summer time ended 1 November
    assert clock("london", t) == {"London": "07:00"}
    assert clock("paris", t) == {"Paris": "08:00"}
    assert clock("Tokyo", t) == {"Tokyo": "16:00"}
    assert clock("mumbai", t) == {"Mumbai": "12:30"}
    assert clock("sydney", t) == {"Sydney": "18:00"}              # southern summer time has begun
    assert clock("auckland", t) == {"Auckland": "20:00"}
    assert clock("kathmandu", t) == {"Kathmandu": "12:45"}


def test_time_zones_in_northern_summer():
    t = utc(2026, 7, 1, 12, 0)
    assert clock("new york", t) == {"New York": "08:00"}
    assert clock("los angeles", t) == {"Los Angeles": "05:00"}
    assert clock("london", t) == {"London": "13:00"}
    assert clock("paris", t) == {"Paris": "14:00"}
    assert clock("sydney", t) == {"Sydney": "22:00"}              # no summer time in July
    assert clock("mumbai", t) == {"Mumbai": "17:30"}              # India has none at all


def test_the_moment_the_clocks_change():
    assert clock("new york", utc(2026, 3, 8, 6, 59)) == {"New York": "01:59"}       # US: 2nd Sunday of March
    assert clock("new york", utc(2026, 3, 8, 7, 0)) == {"New York": "03:00"}
    assert clock("london", utc(2026, 3, 29, 0, 59)) == {"London": "00:59"}          # EU: last Sunday of March
    assert clock("london", utc(2026, 3, 29, 1, 0)) == {"London": "02:00"}
    assert clock("new york", utc(2026, 11, 1, 5, 59)) == {"New York": "01:59"}      # US ends 1 November, 2 AM
    assert clock("new york", utc(2026, 11, 1, 6, 59)) == {"New York": "01:59"}
    assert clock("new york", utc(2026, 11, 1, 7, 0)) == {"New York": "02:00"}


def test_the_us_has_several_times_and_unknown_places_are_none():
    many = clock("the US", utc(2026, 11, 13, 7, 0))
    assert many == {"New York": "02:00", "Chicago": "01:00", "Los Angeles": "23:00"}
    assert clock("U.S.A.", utc(2026, 11, 13, 7, 0)) == many
    assert timezones.place_times("narnia") is None


# ------------------------------------------------------------------ travel
CITIES = {"vadodara": {"name": "Vadodara", "country": "India", "lat": 22.30, "lon": 73.19},
          "mumbai": {"name": "Mumbai", "country": "India", "lat": 19.07, "lon": 72.88},
          "pune": {"name": "Pune", "country": "India", "lat": 18.52, "lon": 73.86}}


def fake_lookup(name):
    return CITIES.get(name.lower())


def test_distance_and_estimates():
    km = travel.straight_line_km(CITIES["vadodara"], CITIES["mumbai"])
    assert 340 < km < 375
    est = travel.estimate(CITIES["vadodara"], CITIES["mumbai"])
    assert 7 < est["car"] < 9 and 0.9 < est["flight"] < 1.2 and est["walk"] > est["bike"] > est["car"]
    near = travel.estimate({"lat": 22.30, "lon": 73.19}, {"lat": 22.35, "lon": 73.25})
    assert near["flight"] is None                                  # too close to fly


@pytest.mark.parametrize("hours, said", [
    (0.4, "24 minutes"), (0.95, "57 minutes"), (1.0, "1 hour"), (1.33, "1 hour 20 minutes"), (2.5, "2 hours 30 minutes"),
    (7.2, "7 hours"), (30, "30 hours"), (52, "2 days 4 hours"), (72, "3 days"),
])
def test_hours_in_words(hours, said):
    assert travel.hours_phrase(hours) == said


def test_trip_and_description():
    trip = travel.trip("Vadodara", "Mumbai", lookup=fake_lookup)
    assert trip["origin"] == "Vadodara" and trip["destination"] == "Mumbai" and 340 < trip["km"] < 375
    spoken = travel.describe(trip)
    assert spoken.startswith("8 hours by car, ") and " by plane, " in spoken and spoken.endswith(" on foot")
    assert " or " in spoken and "about" not in spoken
    assert travel.trip("Vadodara", "Atlantis", lookup=fake_lookup) is None


def test_map_addresses():
    url = travel.maps_url("Vadodara", "Mumbai", "bicycling")
    assert url.startswith("https://www.google.com/maps/dir/?") and "destination=Mumbai" in url
    assert "origin=Vadodara" in url and "travelmode=bicycling" in url
    assert "origin" not in travel.maps_url(None, "Mumbai")        # Maps then starts from where you are
    assert "travelmode=driving" in travel.maps_url(None, "Mumbai")
    assert travel.flights_url("Vadodara", "Mumbai") == "https://www.google.com/travel/flights?q=Flights%20to%20Mumbai%20from%20Vadodara"


# ------------------------------------------------------------------ the whole conversation
STATE = {"profile": {"info_cache": {"Default": {"name": "Maya Personal"}, "Profile 3": {"name": "State University"},
                                    "Profile 7": {"name": "Rohan"}}}}


@pytest.fixture
def jarvis(tmp_path):
    from jarvis.engine import Jarvis
    from jarvis.skills.apps import AppIndex

    path = tmp_path / "Local State"
    path.write_text(json.dumps(STATE), encoding="utf-8")
    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.apps = AppIndex(apps=[{"name": "Spotify", "id": "sp"}, {"name": "WhatsApp", "id": "wa"}], aliases={},
                      websites={"youtube": "https://www.youtube.com"})
    j.profiles = chrome.list_profiles(path)
    j.chrome_aliases, j.chrome_cfg = {"personal": "Maya Personal"}, {"default_profile": "ask"}
    j.profile_order = chrome.ordered(j.profiles, [], j.chrome_aliases)
    j.persona.rng = random.Random(4)
    j.geocode, j.home_city = fake_lookup, "Vadodara"
    return j


def spoken(j):
    return [d for s, d in j.events if s == "jarvis"]


def test_spotify_is_searched_inside_the_app_with_no_profile_question(jarvis):
    jarvis.handle("open spotify and search Billie Eilish on it")
    assert jarvis.pending is None
    assert jarvis.last["result"] == {"site": "spotify", "query": "billie eilish", "app": "Spotify"}
    assert web.app_search_uri("spotify", "Billie Eilish") == "spotify:search:Billie%20Eilish"


def test_without_the_spotify_app_it_falls_back_to_the_website(jarvis):
    from jarvis.skills.apps import AppIndex

    jarvis.apps = AppIndex(apps=[{"name": "WhatsApp", "id": "wa"}], aliases={}, websites={})
    jarvis.handle("search billie eilish on spotify")
    assert jarvis.pending is not None and jarvis.last["result"]["asked"] == "profile"


def test_open_linkedin_and_search_asks_what_then_searches_there(jarvis):
    jarvis.handle("Open LinkedIn and search.")
    assert jarvis.pending["kind"] == "query" and "LinkedIn" in spoken(jarvis)[-1]
    jarvis.handle("Jeff Bezos")                                    # the words
    assert jarvis.pending["kind"] == "profile" and jarvis.last["result"]["site"] == "linkedin"
    jarvis.handle("second")
    assert jarvis.last["result"]["url"].endswith("/all/?keywords=jeff+bezos")
    assert jarvis.last["result"]["profile"] == "State University"


def test_a_new_command_is_never_swallowed_by_a_question(jarvis):
    jarvis.handle("search riya sharma on linkedin")               # asks which profile
    assert jarvis.pending is not None
    jarvis.handle("open youtube and search minecraft on personal profile")
    assert jarvis.pending is None
    assert jarvis.last["result"]["site"] == "youtube" and jarvis.last["result"]["profile"] == "Maya Personal"
    jarvis.handle("open linkedin and search")                      # a "what to search" question...
    jarvis.handle("what time is it")                               # ...is dropped by a real command
    assert jarvis.pending is None and jarvis.last["intent"] == "time"


def test_answers_with_extra_words_are_understood(jarvis):
    jarvis.handle("search cats on youtube")
    jarvis.handle("open the personal profile")
    assert jarvis.pending is None and jarvis.last["result"]["profile"] == "Maya Personal"
    jarvis.handle("search cats on youtube")
    jarvis.handle("use the second one please")
    assert jarvis.last["result"]["profile"] == "State University"


def test_time_in_another_place(jarvis):
    jarvis.handle("what time is it in Tokyo")
    assert jarvis.last["result"] == {"place": "tokyo"} and "Tokyo" in jarvis.last["reply"]
    jarvis.handle("what's the time in the US")
    assert "New York" in jarvis.last["reply"] and "Los Angeles" in jarvis.last["reply"]
    jarvis.handle("what time is it in Narnia")                     # no time zone on file: a web search instead
    assert jarvis.last["result"]["query"] == "time in narnia"


def test_the_local_time_changes_wording(jarvis):
    replies = set()
    for _ in range(12):
        jarvis.handle("what time is it")
        replies.add(jarvis.last["reply"])
    assert len(replies) >= 6


def test_a_journey_says_the_times_first_then_opens_maps(jarvis):
    jarvis.handle("what time will it take me to go from here to Mumbai")
    said = spoken(jarvis)
    assert any("kilometres" in s and "by car" in s and "by plane" in s for s in said)   # the times are SAID
    assert jarvis.pending is not None                                                 # then the profile question
    assert any(s == "travel" and "Car" in d for s, d in jarvis.events)                # and shown on screen
    jarvis.handle("first")
    result = jarvis.last["result"]
    assert result["trip"]["destination"] == "Mumbai" and "dir/?api=1" in result["url"]


def test_without_a_home_city_he_asks_where_the_trip_starts(jarvis):
    jarvis.home_city = ""
    jarvis.handle("how long does it take to get to Mumbai by bike on my personal profile")
    assert jarvis.pending["kind"] == "origin" and "starting" in spoken(jarvis)[-1].lower()
    jarvis.handle("Vadodara")                                      # the answer completes the trip
    result = jarvis.last["result"]
    assert jarvis.pending is None and result["trip"]["origin"] == "Vadodara" and "travelmode=bicycling" in result["url"]
    assert any("my home is" in s.lower() for s in spoken(jarvis))   # and a hint on how to make it permanent


def test_just_directions_need_no_starting_point(jarvis):
    jarvis.home_city = ""
    jarvis.handle("directions to Mumbai on my personal profile")
    assert jarvis.pending is None and jarvis.last["result"]["trip"] is None
    assert "origin" not in jarvis.last["result"]["url"]            # Maps starts from where you are


def test_a_flight_question_opens_google_flights(jarvis):
    jarvis.handle("how long does it take to fly to Pune")
    jarvis.handle("any")
    assert "google.com/travel/flights" in jarvis.last["result"]["url"]


def test_a_place_the_lookup_cannot_find_still_opens_maps(jarvis):
    jarvis.handle("directions to Atlantis on my personal profile")
    assert jarvis.last["result"]["trip"] is None and "destination=atlantis" in jarvis.last["result"]["url"]
    jarvis.handle("how long does it take to get to Atlantis on my personal profile")
    assert any("couldn't work out the times" in s or "No time estimate" in s for s in spoken(jarvis))


def test_a_state_counts_as_its_capital(jarvis):
    jarvis.handle("how far is Goa on my personal profile")        # no city "Goa" exists in the lookup
    trip = jarvis.last["result"]["trip"]
    assert trip["destination"] == "Goa" and 650 < trip["km"] < 850
