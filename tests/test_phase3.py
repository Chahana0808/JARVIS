"""Phase 3: weather, news and markets briefings, and the JARVIS screen's server. No internet needed."""
import json
import random
import socket
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

import pytest

from jarvis.router import route_rules
from jarvis.skills import markets, news, weather
from jarvis.skills.briefings import BriefingError, Briefings

# ------------------------------------------------------------------ made-up feeds
DATES = ["2026-11-13", "2026-11-14", "2026-11-15", "2026-11-16", "2026-11-17"]     # Friday to Tuesday


def fake_weather(url):
    return {"current": {"temperature_2m": 31.4, "apparent_temperature": 33.2, "weather_code": 0,
                        "wind_speed_10m": 11, "relative_humidity_2m": 46},
            "daily": {"time": DATES, "weather_code": [0, 1, 63, 3, 0], "temperature_2m_max": [33, 32, 29, 30, 34],
                      "temperature_2m_min": [21, 21, 20, 20, 22], "precipitation_probability_max": [0, 10, 70, 35, 5],
                      "wind_speed_10m_max": [12, 14, 22, 18, 10]}}


def fake_lookup(name):
    if name.lower() in ("nowhere", "zzzz"):
        return None
    return {"name": name.title(), "country": "IN", "lat": 22.3, "lon": 73.2}


RSS = """<?xml version="1.0"?><rss><channel>
<item><title>Chip startup raises funds - Sample Wire</title><source>Sample Wire</source>
<pubDate>Fri, 13 Nov 2026 08:00:00 GMT</pubDate><link>https://example.com/a</link></item>
<item><title>New laptop chips promise longer battery life - Sample Daily</title><source>Sample Daily</source>
<pubDate>Thu, 12 Nov 2026 09:00:00 GMT</pubDate><link>https://example.com/b</link></item>
<item><title>Chip startup raises funds - Sample Wire</title><source>Sample Wire</source>
<pubDate>Fri, 13 Nov 2026 08:05:00 GMT</pubDate><link>https://example.com/dup</link></item>
</channel></rss>"""


def chart(closes, price=None):
    return {"chart": {"result": [{"meta": {"regularMarketPrice": price or closes[-1], "chartPreviousClose": closes[0]},
                                  "indicators": {"quote": [{"close": closes}]}}]}}


def fake_markets(url):
    symbol = urllib.request.unquote(url.split("/chart/")[1].split("?")[0])
    if symbol == "BROKEN.NS":
        raise OSError("down")
    table = {"^NSEI": [24800, 24900, 25000, 25100.0], "^BSESN": [81000, 81200, 81100, 81000.0],
             "RELIANCE.NS": [1300, 1310, None, 1330.0], "TCS.NS": [3000, 3010, 3020, 2940.0]}
    return chart(table.get(symbol, [100, 101, 102, 103.0]))


CFG = {"news": {"topics": ["technology", "india"], "count": 6, "spoken": 2},
       "markets": {"indices": ["^NSEI", "^BSESN"], "watchlist": ["RELIANCE.NS", "TCS.NS"],
                   "names": {"^NSEI": "Nifty 50", "^BSESN": "Sensex", "RELIANCE.NS": "Reliance", "TCS.NS": "TCS"},
                   "aliases": {"nifty": "^NSEI", "reliance": "RELIANCE.NS", "tcs": "TCS.NS", "hdfc bank": "HDFCBANK.NS"}},
       "weather": {"days": 5, "okay_rain_pct": 30, "avoid_rain_pct": 60}}


def make_briefings(**fetchers):
    base = {"weather": fake_weather, "news": lambda url: RSS, "markets": fake_markets}
    return Briefings(CFG, geocode=fake_lookup, home_city="Vadodara", fetchers={**base, **fetchers})


# ------------------------------------------------------------------ the router
@pytest.mark.parametrize("said, intent, args", [
    ("Give me the latest news on technology", "briefing_news", {"topic": "technology"}),
    ("tech news", "briefing_news", {"topic": "technology"}),
    ("what's the news", "briefing_news", {"topic": None}),
    ("What are the headlines about sports", "briefing_news", {"topic": "sports"}),
    ("What are the updates on the stock market", "briefing_markets", {"symbols": []}),
    ("how is the market doing today", "briefing_markets", {"symbols": []}),
    ("how is Nifty doing", "briefing_markets", {"symbols": ["^NSEI"]}),
    ("what's the weather today", "briefing_weather", None),
    ("Will it rain in Goa this weekend", "briefing_weather", None),
    ("weather in Mumbai tomorrow", "briefing_weather", None),
    ("What's the weather for the next 5 days? Can I plan a trip?", "briefing_weather", None),
    ("show me your screen", "show_hud", None),
    ("open the dashboard", "show_hud", None),
])
def test_briefing_commands(said, intent, args):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == intent, said
    if args is not None:
        assert cmd.args == args


def test_weather_details_are_understood():
    a = route_rules("What's the weather for the next five days? Can I plan a trip?").args
    assert a["place"] is None and a["days"] == 5 and a["trip"] is True
    a = route_rules("Will it rain in Goa this weekend").args
    assert a["place"] == "goa" and a["when"] == "weekend" and a["rain"] is True and a["trip"] is False
    a = route_rules("weather in Mumbai tomorrow").args
    assert a["place"] == "mumbai" and a["when"] == "tomorrow"
    assert route_rules("weather for the next three days").args["days"] == 3


@pytest.mark.parametrize("said, intent", [
    ("search the web for stock market news", "web_search"),         # an explicit search stays a search
    ("search google for weather in Paris", "web_search"),
    ("search about stop my good news", "web_search"),
    ("find news about the election", "web_search"),
    ("turn on the screen saver", "not_yet"),                        # the screen saver is not the JARVIS screen
    ("how long does it take to get to Mumbai", "travel"),
    ("what time is it", "time"),
])
def test_briefing_rules_leave_other_commands_alone(said, intent):
    assert route_rules(said).intent == intent


# ------------------------------------------------------------------ weather
def day(**over):
    base = {"code": 1, "rain": 0, "max": 30, "min": 20, "wind": 10}
    return {**base, **over}


@pytest.mark.parametrize("over, expected", [
    ({}, ("good", "pleasant")),
    ({"rain": 40}, ("okay", "a chance of rain")),
    ({"rain": 80}, ("avoid", "rain likely")),
    ({"max": 38}, ("okay", "hot")),
    ({"max": 42}, ("avoid", "very hot")),
    ({"min": 8}, ("okay", "cold")),
    ({"min": 1}, ("avoid", "freezing")),
    ({"wind": 30}, ("okay", "windy")),
    ({"wind": 50}, ("avoid", "very windy")),
    ({"code": 95}, ("avoid", "thunderstorms")),
])
def test_trip_verdicts(over, expected):
    assert weather.verdict(day(**over)) == expected


def test_forecast_shape_and_spoken_summaries():
    fc = weather.forecast(22.3, 73.2, 5, fetch=fake_weather)
    assert fc["current"]["temp"] == 31 and fc["current"]["icon"] == "sun"
    assert [d["short"] for d in fc["days"]] == ["Fri", "Sat", "Sun", "Mon", "Tue"]
    assert [d["verdict"] for d in fc["days"]] == ["good", "good", "avoid", "okay", "good"]
    trip = weather.spoken(fc, "Vadodara", trip=True)
    assert "Friday, Saturday and Tuesday look good" in trip and "Avoid Sunday" in trip
    assert "Sunday" in weather.spoken(fc, "Vadodara", rain=True) and weather.spoken(fc, "Vadodara", rain=True).startswith("Yes")
    assert weather.spoken(fc, "Goa", "weekend").startswith("This weekend in Goa: Saturday 21 to 32 degrees")
    assert "Tomorrow in Vadodara" in weather.spoken(fc, "Vadodara", "tomorrow")
    assert "Today in Vadodara: clear" in weather.spoken(fc, "Vadodara", "today")
    assert weather.spoken(fc, "Vadodara").startswith("It's 31 degrees in Vadodara")


def test_all_good_days_are_said_briefly():
    fc = weather.forecast(0, 0, 5, fetch=fake_weather)
    for d in fc["days"]:
        d["verdict"] = "good"
    assert "all 5 days look good" in weather.spoken(fc, "Goa", trip=True)


# ------------------------------------------------------------------ news
def test_topics_and_feed_addresses():
    assert news.canonical_topic("tech") == "technology"
    assert news.canonical_topic("the latest cricket news") == "sports"
    assert news.canonical_topic("") is None and news.canonical_topic(None) is None
    assert "/topic/TECHNOLOGY?" in news.feed_url("technology")
    assert "/search?q=space%20travel" in news.feed_url("space travel")        # any other subject is searched
    assert news.feed_url(None).startswith("https://news.google.com/rss?")


def test_headlines_split_the_source_and_drop_repeats():
    now = datetime(2026, 11, 13, 9, 0, tzinfo=timezone.utc)
    items = news.headlines("technology", 6, fetch=lambda url: RSS, now=now)
    assert [h["title"] for h in items] == ["Chip startup raises funds", "New laptop chips promise longer battery life"]
    assert items[0]["source"] == "Sample Wire" and items[0]["age"] == "1 h ago" and items[1]["age"] == "1 d ago"
    assert news.spoken("technology", items, 2).startswith("In technology: Chip startup raises funds.")
    assert news.spoken(None, items, 1) == "Top stories: Chip startup raises funds."
    assert news.spoken("technology", []) == ""


# ------------------------------------------------------------------ markets
def test_a_quote_is_measured_against_the_previous_close_not_a_month_ago():
    q = markets.quote("^NSEI", {"^NSEI": "Nifty 50"}, fetch=fake_markets)
    assert q["name"] == "Nifty 50" and q["price"] == 25100.0
    assert q["change"] == 100.0 and q["pct"] == pytest.approx(0.4, abs=0.01) and q["up"] is True
    assert markets.quote("TCS.NS", fetch=fake_markets)["up"] is False
    assert markets.quote("RELIANCE.NS", fetch=fake_markets)["closes"] == [1300, 1310, 1330.0]     # a missing day is skipped


def test_the_board_skips_symbols_that_fail():
    got = markets.board(["^NSEI", "BROKEN.NS", "TCS.NS"], fetch=fake_markets)
    assert [q["symbol"] for q in got] == ["^NSEI", "TCS.NS"]
    assert markets.quote("BROKEN.NS", fetch=fake_markets) is None


def test_stock_names_become_symbols():
    aliases = CFG["markets"]["aliases"]
    assert markets.find_symbols("how are Reliance and TCS doing", aliases) == ["RELIANCE.NS", "TCS.NS"]
    assert markets.find_symbols("hdfc bank price", aliases) == ["HDFCBANK.NS"]
    assert markets.find_symbols("how is the weather", aliases) == []


def test_spoken_markets():
    got = markets.board(["^NSEI", "TCS.NS"], {"^NSEI": "Nifty 50"}, fake_markets)
    assert markets.spoken(got) == "Nifty 50 is up 0.4 percent at 25,100. TCS is down 2.6 percent at 2,940."
    assert markets.spoken([]) == ""


# ------------------------------------------------------------------ briefings (screen data + spoken words)
def test_weather_briefing_defaults_to_the_home_city():
    data, said = make_briefings().weather(trip=True)
    assert data["type"] == "weather" and data["place"] == "Vadodara" and len(data["days"]) == 5 and data["trip"] is True
    assert "Avoid Sunday" in said


@pytest.mark.parametrize("kwargs, kind", [
    ({"place": "nowhere"}, "unknown_place"),
])
def test_weather_problems_are_named(kwargs, kind):
    with pytest.raises(BriefingError) as err:
        make_briefings().weather(**kwargs)
    assert err.value.kind == kind


def test_no_place_and_no_home_city():
    b = make_briefings()
    b.home_city = ""
    with pytest.raises(BriefingError) as err:
        b.weather()
    assert err.value.kind == "no_place"


def test_a_dead_network_is_reported_not_raised_as_a_crash():
    def down(url):
        raise OSError("no internet")

    for call in (lambda b: b.weather(), lambda b: b.news("technology"), lambda b: b.markets()):
        with pytest.raises(BriefingError) as err:
            call(make_briefings(weather=down, news=down, markets=down))
        assert err.value.kind == "offline"


def test_an_unreadable_news_feed_is_offline_too():
    with pytest.raises(BriefingError):
        make_briefings(news=lambda url: "<html>not a feed").news("technology")


def test_news_briefing():
    data, said = make_briefings().news("tech")
    assert data["type"] == "news" and data["topic"] == "technology" and data["topics"] == ["technology", "india"]
    assert len(data["items"]) == 2 and said.startswith("In technology:")


def test_markets_briefing_overview_and_a_single_stock():
    b = make_briefings()
    data, said = b.markets()
    assert [q["name"] for q in data["indices"]] == ["Nifty 50", "Sensex"] and len(data["stocks"]) == 2
    assert said.startswith("Nifty 50 is up 0.4 percent at 25,100.") and "moved the most" in said
    data, said = b.markets(["TCS.NS"])
    assert data["asked"] is True and data["indices"] == [] and [q["name"] for q in data["stocks"]] == ["TCS"]
    assert said == "TCS is down 2.6 percent at 2,940."


def test_answers_are_cached_for_a_moment():
    calls = []
    now = [0.0]

    def counting(url):
        calls.append(url)
        return fake_weather(url)

    b = Briefings(CFG, geocode=fake_lookup, home_city="Vadodara", fetchers={"weather": counting}, clock=lambda: now[0])
    b.weather(), b.weather()
    assert len(calls) == 1
    now[0] = 500
    b.weather()
    assert len(calls) == 2


def test_the_screen_can_ask_for_data_itself():
    api = make_briefings().providers()
    assert api["weather"]()["place"] == "Vadodara" and api["news"](topic="technology")["topic"] == "technology"
    assert api["markets"]()["type"] == "markets" and api["markets"](symbols="TCS.NS")["stocks"][0]["name"] == "TCS"


# ------------------------------------------------------------------ the engine, with a pretend screen
class FakeHud:
    def __init__(self):
        self.sent, self.clients = [], []

    def publish(self, kind, data=None):
        self.sent.append((kind, data or {}))

    def kinds(self):
        return [k for k, _ in self.sent]


@pytest.fixture
def jarvis():
    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.persona.rng = random.Random(4)
    j.briefings = make_briefings()
    j.geocode, j.home_city = fake_lookup, "Vadodara"
    j.hud = FakeHud()
    return j


def said(j):
    return [d for s, d in j.events if s == "jarvis"]


def test_weather_is_shown_and_said(jarvis):
    jarvis.handle("what's the weather for the next five days, can I plan a trip")
    assert "briefing" in jarvis.hud.kinds()
    shown = dict(jarvis.hud.sent)["briefing"]
    assert shown["type"] == "weather" and shown["place"] == "Vadodara" and shown["trip"] is True
    assert "Friday, Saturday and Tuesday look good" in said(jarvis)[-1]
    assert jarvis.last["intent"] == "briefing_weather" and jarvis.last["result"]["briefing"] == "weather"


def test_rain_question_about_another_place(jarvis):
    jarvis.handle("will it rain in goa this weekend")
    assert "This weekend in Goa: Saturday 21 to 32 degrees" in said(jarvis)[-1]


def test_news_and_markets_are_said(jarvis):
    jarvis.handle("latest news on technology")
    assert "In technology: Chip startup raises funds." in said(jarvis)[-1]
    jarvis.handle("how is the stock market doing")
    assert "Nifty 50 is up 0.4 percent" in said(jarvis)[-1]
    jarvis.handle("how is TCS doing")
    assert said(jarvis)[-1].endswith("TCS is down 2.6 percent at 2,940.")
    assert [k for k in jarvis.hud.kinds() if k == "briefing"] == ["briefing"] * 3


def test_failures_are_explained_and_nothing_is_drawn(jarvis):
    def down(url):
        raise OSError("no internet")

    jarvis.briefings = make_briefings(news=down, markets=down, weather=down)
    for sentence, word in [("latest news", "news"), ("how is the stock market", "market"), ("weather today", "weather|forecast")]:
        jarvis.handle(sentence)
        assert __import__("re").search(word, said(jarvis)[-1], __import__("re").I), said(jarvis)[-1]
        assert jarvis.last["result"] == {"error": "offline"}
    assert "briefing" not in jarvis.hud.kinds()


def test_an_unknown_place_is_named(jarvis):
    jarvis.handle("weather in nowhere")
    assert "Nowhere" in said(jarvis)[-1]


def test_do_it_again_repeats_a_briefing(jarvis):
    jarvis.handle("latest news on technology")
    jarvis.handle("do it again")
    assert [k for k in jarvis.hud.kinds() if k == "briefing"] == ["briefing", "briefing"]


def test_the_screen_hears_about_state_and_choices(jarvis):
    jarvis.emit("listening")
    jarvis.emit("jarvis", "Yes?")
    assert ("state", {"orb": "listening", "detail": ""}) in jarvis.hud.sent
    assert ("state", {"orb": "speaking", "detail": "Yes?"}) in jarvis.hud.sent
    assert ("emit", {"state": "jarvis", "detail": "Yes?"}) in jarvis.hud.sent
    jarvis.hud.sent.clear()
    jarvis.pending = {"kind": "profile"}
    jarvis.pending = None                                           # answered: the list leaves the screen
    assert ("choices", {"items": []}) in jarvis.hud.sent


def test_travel_estimates_reach_the_screen(jarvis):
    jarvis.handle("how long does it take to get to Mumbai")
    sent = dict(jarvis.hud.sent)
    assert sent["travel"]["destination"] == "Mumbai" and set(sent["travel"]) >= {"km", "car", "bike", "walk"}


def test_without_a_screen_everything_still_works(jarvis):
    jarvis.hud = None
    jarvis.handle("latest news on technology")
    assert said(jarvis)[-1].count("Chip startup raises funds") == 1


def test_show_the_screen_in_a_dry_run_does_not_open_windows(jarvis):
    jarvis.handle("show me your screen")
    assert jarvis.last["intent"] == "show_hud" and said(jarvis)[-1]


# ------------------------------------------------------------------ the screen's server
@pytest.fixture
def screen():
    from jarvis.hud import Hud

    hud = Hud(port=0, providers=make_briefings().providers(), config={"home": "Vadodara", "topics": ["technology"]})
    hud.start()
    yield hud
    hud.stop()


def get(hud, path):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{hud.port}{path}", timeout=5) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as err:
        return err.code, err.headers.get("Content-Type", ""), err.read()


def test_the_page_and_its_files_are_served(screen):
    status, kind, body = get(screen, "/")
    assert status == 200 and kind.startswith("text/html") and b"J.A.R.V.I.S" in body
    assert get(screen, "/hud.css")[1].startswith("text/css")
    assert get(screen, "/hud.js")[1].startswith("application/javascript")
    assert get(screen, "/nope.txt")[0] == 404


def test_the_server_never_hands_out_files_outside_its_folder(screen):
    for path in ("/../server.py", "/..%2fserver.py", "/%2e%2e/server.py", "/..\\server.py"):
        assert get(screen, path)[0] == 404, path
    conn = socket.create_connection(("127.0.0.1", screen.port), timeout=5)       # a raw, un-normalised path
    conn.sendall(b"GET /../server.py HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
    assert b"404" in conn.recv(200)
    conn.close()


def test_the_screen_can_fetch_its_own_data(screen):
    status, kind, body = get(screen, "/api/config")
    assert status == 200 and json.loads(body)["home"] == "Vadodara" and json.loads(body)["theme"] == "arc"
    assert json.loads(get(screen, "/api/weather")[2])["place"] == "Vadodara"
    assert json.loads(get(screen, "/api/news?topic=technology")[2])["topic"] == "technology"
    assert get(screen, "/api/markets")[0] == 200
    assert get(screen, "/api/unknown")[0] == 404
    assert get(screen, "/api/weather?place=nowhere")[0] == 502            # a problem is an error reply, not a crash


def read_events(sock, count=0, timeout=5, until=None):
    """Read server-sent events from an open /events connection until there are `count` of them,
    or until `until(events)` is true, or the time runs out."""
    sock.settimeout(1)
    buffer, found, end = b"", [], time.time() + timeout
    while time.time() < end and len(found) < count or (until and not until(found) and time.time() < end):
        try:
            buffer += sock.recv(65536)
        except socket.timeout:
            continue
        found = [json.loads(line[6:]) for line in buffer.decode("utf-8").split("\n") if line.startswith("data: ")]
    return found


def open_stream(hud):
    sock = socket.create_connection(("127.0.0.1", hud.port), timeout=5)
    sock.sendall(b"GET /events HTTP/1.1\r\nHost: x\r\n\r\n")
    return sock


def test_a_new_window_is_caught_up_and_then_follows_live(screen):
    screen.publish("state", {"orb": "listening"})
    screen.publish("briefing", {"type": "news", "topic": "technology", "items": []})
    screen.publish("emit", {"state": "jarvis", "detail": "Good evening."})
    screen.publish("emit", {"state": "starting", "detail": "not replayed"})
    sock = open_stream(screen)
    try:
        caught_up = read_events(sock, until=lambda ev: {"state", "briefing", "emit"} <= {e["kind"] for e in ev})
        assert {e["kind"] for e in caught_up} >= {"state", "briefing", "emit"}
        assert not any(e["data"].get("detail") == "not replayed" for e in caught_up)
        screen.publish("state", {"orb": "thinking"})
        live = read_events(sock, until=lambda ev: any(e["data"] == {"orb": "thinking"} for e in ev))
        assert any(e["data"] == {"orb": "thinking"} for e in live)
    finally:
        sock.close()


def test_a_closed_window_is_forgotten_and_a_stuck_one_cannot_block(screen):
    sock = open_stream(screen)
    read_events(sock, until=lambda ev: bool(ev), timeout=3)         # connected and caught up
    time.sleep(0.3)
    assert len(screen.clients) == 1
    sock.close()
    for _ in range(300):                                        # more than a stuck window's queue can hold
        screen.publish("emit", {"state": "note", "detail": "x"})
    time.sleep(0.5)
    screen.publish("state", {"orb": "sleeping"})                # still fine
    assert len(screen.clients) <= 1


def test_the_system_dials_are_sampled(screen):
    sock = open_stream(screen)
    try:
        events = read_events(sock, until=lambda ev: any(e["kind"] == "system" for e in ev), timeout=8)
        system = next(e for e in events if e["kind"] == "system")["data"]
        assert 0 <= system["cpu"] <= 100 and 0 <= system["ram"] <= 100
    finally:
        sock.close()
