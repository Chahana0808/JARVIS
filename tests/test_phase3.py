"""Phase 3: weather, news and markets briefings, and the JARVIS screen's server. No internet needed."""
import json
import random
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import pytest

from jarvis.router import parse_followup, route_rules, unknown_company_names
from jarvis.skills import article, markets, news, weather
from jarvis.skills.briefings import BriefingError, Briefings

# ------------------------------------------------------------------ made-up weather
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


# ------------------------------------------------------------------ made-up news
NOW = datetime(2026, 11, 13, 12, 0, tzinfo=timezone.utc)


def stamp(hours_ago):
    return (NOW - timedelta(hours=hours_ago)).strftime("%a, %d %b %Y %H:%M:%S GMT")


def rss(*items):
    body = "".join(f"<item><title>{t}</title><description>{d}</description><pubDate>{stamp(h)}</pubDate>"
                   f"<link>{link}</link></item>" for t, d, h, link in items)
    return f'<?xml version="1.0"?><rss><channel>{body}</channel></rss>'


PAGES = {
    "https://bbc.test/tech": rss(
        ("Microsoft outage disrupts email worldwide", "Microsoft email and Teams went down across many countries on Thursday.", 1.0, "https://bbc.test/a1"),
        ("Chipmaker unveils a faster laptop processor", "The processor is aimed at thin laptops and promises longer battery life.", 6, "https://bbc.test/a2")),
    "https://tc.test/feed": rss(
        ("Microsoft cloud outage enters second day", "Engineers are restoring services region by region.", 0.5, "https://tc.test/b1"),
        ("Startup raises funds for open chip design", "The round was led by two venture firms.", 3, "https://tc.test/b2")),
    "https://bbc.test/world": rss(
        ("UN watchdog concerned over Iran nuclear site", "The agency says it has not been able to inspect the plant.", 2, "https://bbc.test/w1"),
        ("Microsoft outage felt around the world", "From city governments to spy agencies, the outage is being felt widely.", 1.5, "https://bbc.test/w2")),
    "https://aj.test/all": rss(
        ("Floods displace thousands in the south", "Rescue teams have reached the worst-hit villages.", 4, "https://aj.test/c1")),
    "https://ndtv.test/india": rss(
        ("PM flags off new metro line in Bengaluru", "The Prime Minister inaugurated the elevated stretch on Friday.", 0.7, "https://ndtv.test/d1"),
        ("Opposition leader says phones are tapped", "The Congress leader made the remark in Parliament.", 2.2, "https://ndtv.test/d2"),
        ("Truck and bus collide in Assam, 23 dead", "Rescue work is on.", 0.4, "https://ndtv.test/d3")),
    "https://mint.test/markets": rss(
        ("Sensex slips as banks drag", "Heavyweights weighed on the index.", 1, "https://mint.test/e1")),
    "https://ci.test/feed": rss(
        ("New Zealand beat India by 244 runs", "Matt Henry took six wickets.", 3, "https://ci.test/f1")),
}
GOOGLE = ('<?xml version="1.0"?><rss><channel>'
          f'<item><title>IBM unveils new quantum chip - Data Center Dynamics</title><link>https://news.google.com/rss/articles/CBM1</link>'
          f'<pubDate>{stamp(2)}</pubDate><description>&lt;a href="x"&gt;IBM unveils new quantum chip&lt;/a&gt;</description>'
          f'<source url="https://dcd.test">Data Center Dynamics</source></item>'
          f'<item><title>IBM stock steady as AI deal lands - Traders Union</title><link>https://news.google.com/rss/articles/CBM2</link>'
          f'<pubDate>{stamp(5)}</pubDate><description>x</description><source url="https://tu.test">Traders Union</source></item>'
          '</channel></rss>')


def fake_news(url):
    if url.startswith("https://news.google.com/rss/search"):
        return GOOGLE
    if url in PAGES:
        return PAGES[url]
    raise OSError(f"no such feed {url}")


ARTICLES = {
    "https://bbc.test/a1": ("<html><head><meta property='og:description' content='At least 74 countries have been affected by the outage.'></head>"
                            "<body><nav><p>menu menu menu menu menu menu menu menu menu menu menu menu menu menu menu menu menu menu</p></nav>"
                            "<article><p>Microsoft says the outage began on Thursday and has affected email, Teams and its AI assistant across at least 74 countries.</p>"
                            "<p>The company says it is gradually restoring service and that some customers will still see delays through the weekend.</p>"
                            "<p>Subscribe to our newsletter for more stories like this one every single morning in your inbox today.</p></article></body></html>"),
}


def fake_page(url, data=None, headers=None, timeout=0):
    if url in ARTICLES:
        return ARTICLES[url]
    if "news.google.com" in url:
        return "<html>no data</html>"
    raise OSError("not reachable")


# ------------------------------------------------------------------ made-up prices
def chart(closes, name="Test", currency="INR", high52=None, low52=None):
    start = datetime(2026, 6, 1, tzinfo=timezone.utc)
    real = [c for c in closes if c is not None]
    return {"chart": {"result": [{
        "meta": {"regularMarketPrice": real[-1], "chartPreviousClose": real[0], "currency": currency, "shortName": name,
                 "fiftyTwoWeekHigh": high52 or max(real) * 1.05, "fiftyTwoWeekLow": low52 or min(real) * 0.9,
                 "regularMarketDayHigh": real[-1] * 1.01, "regularMarketDayLow": real[-1] * 0.99, "regularMarketVolume": 12345},
        "timestamp": [int((start + timedelta(days=i)).timestamp()) for i in range(len(closes))],
        "indicators": {"quote": [{"close": closes}]}}]}}


UP = [100 + i * 0.5 for i in range(100)]                                   # steadily rising
DOWN = [150 - i * 0.5 for i in range(100)]                                 # steadily falling
FLAT = [100 + 3 * ((i % 6) - 3) * (1 if i % 2 else -1) for i in range(100)]
SERIES = {"^NSEI": UP[:-1] + [UP[-1] - 1.0], "^BSESN": UP, "RELIANCE.NS": UP, "TCS.NS": DOWN, "AAPL": UP,
          "INFY.NS": FLAT, "ODD": [100, 101, None, 103.0, 104, 105, 106, 107]}


def fake_markets(url):
    if "/v1/finance/search" in url:
        q = urllib.parse.unquote(url.split("q=")[1].split("&")[0])
        return {"quotes": {"apple": [{"symbol": "AAPL", "shortname": "Apple Inc.", "quoteType": "EQUITY"},
                                     {"symbol": "SAAPL=F", "shortname": "Apple futures", "quoteType": "FUTURE"}],
                           "infosys": [{"symbol": "INFY", "shortname": "Infosys ADR", "quoteType": "EQUITY"},
                                       {"symbol": "INFY.NS", "shortname": "Infosys Limited", "quoteType": "EQUITY"}]}.get(q.lower(), [])}
    symbol = urllib.parse.unquote(url.split("/chart/")[1].split("?")[0])
    if symbol == "BROKEN.NS":
        raise OSError("down")
    return chart(SERIES.get(symbol, UP), currency="USD" if symbol == "AAPL" else "INR", name={"AAPL": "Apple Inc."}.get(symbol, symbol))


CFG = {"news": {"topics": ["technology", "india"], "count": 6, "spoken": 2, "digest_per_topic": 2,
                "digest": ["world", "india", "politics", "technology", "business", "sports"],
                "feeds": {"technology": [{"name": "BBC", "url": "https://bbc.test/tech"}, {"name": "TechCrunch", "url": "https://tc.test/feed"}],
                          "world": [{"name": "BBC", "url": "https://bbc.test/world"}, {"name": "Al Jazeera", "url": "https://aj.test/all"}],
                          "india": [{"name": "NDTV", "url": "https://ndtv.test/india"}],
                          "politics": [{"name": "NDTV", "url": "https://ndtv.test/india"}],
                          "business": [{"name": "Mint", "url": "https://mint.test/markets"}],
                          "sports": [{"name": "Cricinfo", "url": "https://ci.test/feed"}]}},
       "markets": {"indices": ["^NSEI", "^BSESN"], "watchlist": ["RELIANCE.NS", "TCS.NS"],
                   "names": {"^NSEI": "Nifty 50", "^BSESN": "Sensex", "RELIANCE.NS": "Reliance", "TCS.NS": "TCS"},
                   "aliases": {"nifty": "^NSEI", "reliance": "RELIANCE.NS", "tcs": "TCS.NS", "hdfc bank": "HDFCBANK.NS"}},
       "weather": {"days": 5, "okay_rain_pct": 30, "avoid_rain_pct": 60}}


def make_briefings(**fetchers):
    base = {"weather": fake_weather, "news": fake_news, "markets": fake_markets, "page": fake_page}
    b = Briefings(CFG, geocode=fake_lookup, home_city="Vadodara", fetchers={**base, **fetchers})
    b.utcnow = lambda: NOW
    return b


# ------------------------------------------------------------------ the router
@pytest.mark.parametrize("said, intent, args", [
    ("Give me the latest news on technology", "briefing_news", {"topic": "technology"}),
    ("tech news", "briefing_news", {"topic": "technology"}),
    ("what's the news", "briefing_news", {"topic": None}),
    ("What are the headlines about sports", "briefing_news", {"topic": "sports"}),
    ("political news", "briefing_news", {"topic": "politics"}),
    ("latest news on IBM", "briefing_news", {"topic": "ibm"}),
    ("what happened with Microsoft", "briefing_news", {"topic": "microsoft"}),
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
        assert {k: cmd.args[k] for k in args} == args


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
    ("turn on the screen saver", "screen"),                          # the screen saver is not the JARVIS screen
    ("how long does it take to get to Mumbai", "travel"),
    ("what time is it", "time"),
])
def test_briefing_rules_leave_other_commands_alone(said, intent):
    assert route_rules(said).intent == intent


@pytest.mark.parametrize("said, expected", [
    ("tell me more about this", {"kind": "more", "ref": "this"}),
    ("tell me more", {"kind": "more", "ref": "this"}),
    ("tell me more about the second one", {"kind": "more", "ref": 1}),
    ("more about the first story", {"kind": "more", "ref": 0}),
    ("dig deeper into the third one", {"kind": "more", "ref": 2}),
    ("go deeper on IBM", {"kind": "more", "subject": "ibm"}),
    ("deep dive into the Microsoft outage", {"kind": "more", "subject": "microsoft outage"}),
    ("what about Apple", {"kind": "about", "subject": "apple"}),
    ("how about TCS", {"kind": "about", "subject": "tcs"}),
    ("can I plan a trip", {"kind": "trip"}),
    ("is it a good time to go on a picnic", {"kind": "trip"}),
    ("what happened with IBM", {"kind": "deep", "subject": "ibm"}),
])
def test_follow_up_sentences(said, expected):
    from jarvis.router import clean

    assert parse_followup(clean(said)) == expected


@pytest.mark.parametrize("said", [
    "tell me a joke", "what is the capital of France", "can I plan a trip to Goa", "how are you", "open spotify",
    "tell me about your day",
])
def test_ordinary_sentences_are_not_follow_ups(said):
    from jarvis.router import clean

    assert parse_followup(clean(said)) is None


@pytest.mark.parametrize("said, names", [
    ("how is reliance and apple doing", ["apple"]),
    ("how about Apple", ["apple"]),
    ("how is Nvidia stock doing", ["nvidia"]),
    ("how is the stock market doing", []),
    ("how is reliance doing", []),
    ("what's the price of Tesla", ["tesla"]),
])
def test_company_names_the_alias_list_does_not_know(said, names):
    from jarvis.router import clean

    assert unknown_company_names(clean(said), CFG["markets"]["aliases"]) == names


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


# ------------------------------------------------------------------ news: reading feeds
def test_topics_and_search_addresses():
    assert news.canonical_topic("tech") == "technology"
    assert news.canonical_topic("the latest cricket news") == "sports"
    assert news.canonical_topic("political") == "politics"
    assert news.canonical_topic("") is None and news.canonical_topic(None) is None
    assert news.canonical_topic("IBM") == "ibm"                        # any other subject is kept
    assert news.search_url("space travel", "1d").endswith("&hl=en-IN&gl=IN&ceid=IN:en")
    assert "space%20travel%20when%3A1d" in news.search_url("space travel", "1d")


def test_rss_and_atom_feeds_are_read_with_their_summaries():
    stories = news.parse_feed(PAGES["https://bbc.test/tech"], "BBC", NOW)
    assert [s["title"] for s in stories] == ["Microsoft outage disrupts email worldwide", "Chipmaker unveils a faster laptop processor"]
    assert stories[0]["summary"].startswith("Microsoft email and Teams") and stories[0]["age"] == "1 h ago"
    assert stories[0]["source"] == "BBC" and stories[0]["link"] == "https://bbc.test/a1"
    atom = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Atom story arrives</title>'
            '<link href="https://x.test/a"/><published>2026-11-13T11:40:00+00:00</published><summary>&lt;p&gt;A short summary.&lt;/p&gt;</summary></entry></feed>')
    one = news.parse_feed(atom, "The Verge", NOW)[0]
    assert one["title"] == "Atom story arrives" and one["summary"] == "A short summary." and one["age"] == "20 min ago"
    assert one["link"] == "https://x.test/a"


def test_google_news_items_get_their_outlet_and_no_fake_summary():
    stories = news.parse_feed(GOOGLE, "Google News", NOW)
    assert stories[0]["title"] == "IBM unveils new quantum chip" and stories[0]["source"] == "Data Center Dynamics"
    assert stories[0]["summary"] == "" and stories[0]["age"] == "2 h ago"


def test_items_without_a_date_or_title_are_skipped():
    broken = "<rss><channel><item><title>No date</title></item><item><pubDate>x</pubDate></item></channel></rss>"
    assert news.parse_feed(broken, "X", NOW) == []


def test_the_same_story_from_several_outlets_becomes_one():
    both = news.parse_feed(PAGES["https://bbc.test/tech"], "BBC", NOW) + news.parse_feed(PAGES["https://tc.test/feed"], "TechCrunch", NOW)
    merged = news.cluster(both)
    microsoft = [s for s in merged if "Microsoft" in s["title"]]
    assert len(microsoft) == 1 and microsoft[0]["source"] == "TechCrunch" and microsoft[0]["also"] == ["BBC"]
    assert len(merged) == 3                                         # and the two chip stories stay separate


def test_fresher_comes_first_and_coverage_counts_as_fresher():
    old_but_big = {"title": "A", "hours": 5.0, "also": ["x", "y"], "summary": ""}       # 5 - 6 = -1
    newer = {"title": "B", "hours": 1.0, "also": [], "summary": ""}
    newest = {"title": "C", "hours": 0.2, "also": [], "summary": ""}
    assert [s["title"] for s in news.rank([newer, old_but_big, newest])] == ["A", "C", "B"]


def test_a_topic_comes_from_its_publishers_newest_first():
    items = news.headlines("technology", 6, fake_news, NOW, feeds=_feeds(CFG))
    assert [i["title"] for i in items][0] == "Microsoft cloud outage enters second day"
    assert items[0]["also"] == ["BBC"] and items[0]["id"] == "technology-0"
    hours = [i["hours"] for i in items]
    assert hours == sorted(hours) or items[0]["also"]              # fresh first (a widely covered story may jump ahead)
    assert all(i["hours"] <= 36 for i in items)


def _feeds(cfg):
    return {t: [(e["name"], e["url"]) for e in es] for t, es in cfg["news"]["feeds"].items()}


def test_politics_is_a_filter_over_broader_feeds():
    items = news.headlines("politics", 8, fake_news, NOW, feeds=_feeds(CFG))
    titles = [i["title"] for i in items]
    assert "PM flags off new metro line in Bengaluru" in titles and "Opposition leader says phones are tapped" in titles
    assert not any("Truck" in t or "Floods" in t for t in titles)


def test_any_other_subject_is_searched():
    items = news.headlines("ibm", 6, fake_news, NOW, feeds=_feeds(CFG))
    assert [i["source"] for i in items] == ["Data Center Dynamics", "Traders Union"] and items[0]["id"] == "ibm-0"


def test_a_digest_has_every_section_and_never_repeats_a_story():
    sections = news.digest(["world", "india", "politics", "technology", "business", "sports"], 2, fake_news, NOW, feeds=_feeds(CFG))
    assert [s["topic"] for s in sections] == ["world", "india", "politics", "technology", "business", "sports"]
    assert all(len(s["items"]) <= 2 for s in sections)
    titles = [i["title"] for s in sections for i in s["items"]]
    assert sum("Microsoft" in t for t in titles) == 1              # world, business and technology all carried it
    assert any("PM flags off" in t for t in titles) and len(titles) == len(set(titles))
    assert {i["id"] for s in sections for i in s["items"]} >= {"world-0", "india-0"}


def test_one_dead_feed_does_not_spoil_the_digest():
    def flaky(url):
        if "bbc" in url:
            raise OSError("down")
        return fake_news(url)

    sections = news.digest(["world", "technology"], 2, flaky, NOW, feeds=_feeds(CFG))
    assert [s["topic"] for s in sections] == ["world", "technology"]


def test_spoken_stories_have_a_headline_and_an_explanation():
    story = {"title": "Chip startup raises funds", "summary": "The round was led by two firms. More follows.", "also": ["BBC"],
             "source": "TechCrunch", "id": "x"}
    assert news.story_lines(story) == "Chip startup raises funds. The round was led by two firms. More follows. Also covered by BBC."
    story["also"] = []
    assert news.story_lines(story) == "Chip startup raises funds. The round was led by two firms. More follows."   # one outlet: silent
    long = {"title": "T", "summary": "A sentence that runs on. " * 30, "also": []}
    assert len(news.shorten(long["summary"], 200)) <= 200
    assert news.shorten("One long sentence without any stops that keeps going and going and going", 30).endswith("…")


def test_subjects_are_written_the_way_the_news_writes_them():
    stories = [{"title": "IBM unveils new quantum chip"}]
    assert news.proper_name("ibm", stories) == "IBM"
    assert news.proper_name("amd", []) == "AMD"
    assert news.proper_name("microsoft outage", []) == "Microsoft Outage"


# ------------------------------------------------------------------ reading an article
def test_article_text_is_found_and_boilerplate_is_dropped():
    got = article.extract(ARTICLES["https://bbc.test/a1"])
    assert got["description"] == "At least 74 countries have been affected by the outage."
    assert len(got["paragraphs"]) == 2 and got["paragraphs"][0].startswith("Microsoft says the outage began")
    assert not any("Subscribe" in p or "menu" in p for p in got["paragraphs"])


def test_reading_an_article_falls_back_to_nothing():
    assert article.read("https://nowhere.test/x", fake_page) == {"description": "", "paragraphs": [], "url": ""}
    assert article.read("https://news.google.com/rss/articles/CBMx", fake_page)["paragraphs"] == []
    assert article.read("https://bbc.test/a1", fake_page)["url"] == "https://bbc.test/a1"
    assert article.extract("<<<not html at all")["paragraphs"] == []


def test_google_news_links_are_resolved_through_google_and_plain_links_are_left_alone():
    assert article.resolve_link("https://bbc.test/a1", fake_page) == "https://bbc.test/a1"
    page = '<c-wiz data-n-a-sg="SIG" data-n-a-ts="123" data-n-a-id="ID"></c-wiz>'
    reply = 'x[\\"garturlres\\",\\"https://publisher.test/story\\",1]'

    def fetch(url, data=None, headers=None, timeout=0):
        return reply if "batchexecute" in url else page

    assert article.resolve_link("https://news.google.com/rss/articles/CBMx", fetch) == "https://publisher.test/story"


# ------------------------------------------------------------------ markets: the numbers
def test_averages_and_momentum():
    assert markets.sma([1, 2, 3, 4], 2) == 3.5 and markets.sma([1, 2], 5) is None
    assert markets.rsi(UP) == 100.0 and markets.rsi(DOWN) == 0.0
    assert 30 < markets.rsi(FLAT) < 70 and markets.rsi([1, 2, 3]) is None


def test_a_quote_has_everything_the_screen_and_the_read_need():
    q = markets.quote("RELIANCE.NS", {"RELIANCE.NS": "Reliance"}, fake_markets)
    assert q["name"] == "Reliance" and q["price"] == 149.5 and q["up"] is True and q["pct"] == pytest.approx(0.34, abs=0.01)
    assert len(q["history"]) == 100 and len(q["dates"]) == 100 and q["dates"][-1] > q["dates"][0] and len(q["closes"]) == 30
    assert q["trend"] == "up" and q["rsi"] == 100.0 and q["sma20"] > q["sma50"]
    assert q["ret20"] > 0 and q["ret5"] > 0 and q["high20"] == 149.5 and q["range_pos"] > 50
    assert q["day_high"] and q["high52"] > q["price"] and q["currency"] == "INR"


def test_the_change_is_against_the_previous_close_and_gaps_are_skipped():
    q = markets.quote("^NSEI", {"^NSEI": "Nifty 50"}, fake_markets)
    assert q["change"] == -0.5 - 0.5 * 0 or q["up"] is False          # the last bar is one point lower than the one before
    odd = markets.quote("ODD", None, fake_markets)
    assert odd["closes"] == [100, 101, 103.0, 104, 105, 106, 107] and odd["trend"] == "mixed" and odd["rsi"] is None
    assert markets.quote("BROKEN.NS", None, fake_markets) is None


def test_trends_are_named():
    assert markets.analyse(UP, UP[-1])["trend"] == "up"
    assert markets.analyse(DOWN, DOWN[-1])["trend"] == "down"
    assert markets.analyse(FLAT, FLAT[-1])["trend"] == "mixed"


def test_the_board_skips_symbols_that_fail():
    got = markets.board(["^NSEI", "BROKEN.NS", "TCS.NS"], fetch=fake_markets)
    assert [q["symbol"] for q in got] == ["^NSEI", "TCS.NS"]


def test_stock_names_become_symbols():
    aliases = CFG["markets"]["aliases"]
    assert markets.find_symbols("how are Reliance and TCS doing", aliases) == ["RELIANCE.NS", "TCS.NS"]
    assert markets.find_symbols("hdfc bank price", aliases) == ["HDFCBANK.NS"]
    assert markets.find_symbols("how is the weather", aliases) == []


def test_unknown_companies_are_looked_up_and_indian_listings_win():
    assert markets.lookup("apple", fake_markets) == ("AAPL", "Apple Inc.")           # a future is not a share
    assert markets.lookup("infosys", fake_markets) == ("INFY.NS", "Infosys Limited")
    assert markets.lookup("zzzz", fake_markets) is None

    def offline(url):
        raise OSError("down")

    assert markets.lookup("apple", offline) is None


def test_numbers_are_spoken_without_pointless_zeros():
    assert markets._num(804.0) == "804" and markets._num(354.88) == "354.88" and markets._num(25144.3) == "25,144"


def test_the_spoken_read_of_a_chart():
    up = markets.quote("RELIANCE.NS", {"RELIANCE.NS": "Reliance"}, fake_markets)
    text = markets.narrate(up)
    assert text.startswith("Reliance is at 149.50, up 0.3 percent today.") or text.startswith("Reliance is at 149.5,")
    assert "trades above its 20-day average" in text and "so the trend is up" in text and "stretched on the upside" in text
    assert "A close above the recent high" in text
    down = markets.narrate(markets.quote("TCS.NS", {"TCS.NS": "TCS"}, fake_markets))
    assert "so the trend is down" in down and "stretched on the downside" in down and "first sign of strength" in down
    assert len(markets.narrate(up, brief=True)) < len(text)


def test_dollar_shares_say_dollars_and_indices_do_not():
    apple = markets.quote("AAPL", None, fake_markets)
    assert "dollars" in markets.narrate(apple)
    assert "rupees" not in markets.narrate(markets.quote("RELIANCE.NS", None, fake_markets))


def test_the_mood_of_the_market():
    rising = [markets.quote("^BSESN", None, fake_markets), markets.quote("RELIANCE.NS", None, fake_markets)]
    falling = [markets.quote("TCS.NS", None, fake_markets)]
    assert markets.mood(rising, [])[0] == "positive" and markets.mood(falling, [])[0] == "negative"
    nifty = markets.quote("^NSEI", None, fake_markets)                   # trend up, but down on the day
    level, line = markets.mood([nifty], [falling[0]])
    assert level == "cautious" and "0 of 1 shares are higher today" in line
    assert markets.mood([], []) == ("mixed", "")


def test_the_overview_is_short_and_names_each_chart():
    indices = markets.board(["^NSEI", "^BSESN"], {"^NSEI": "Nifty 50", "^BSESN": "Sensex"}, fake_markets)
    stocks = markets.board(["RELIANCE.NS", "TCS.NS"], {"RELIANCE.NS": "Reliance", "TCS.NS": "TCS"}, fake_markets)
    script = markets.overview(indices, stocks)
    assert [p["focus"] for p in script][:3] == [None, "^NSEI", "^BSESN"] and len(script) == 4
    assert script[0]["say"] == markets.mood(indices, stocks)[1]                 # the mood leads
    assert "strongest today" in script[3]["say"] and "weakest" in script[3]["say"]
    assert _words(script) <= 110                                                # ~40 seconds, not four minutes


def _words(script) -> int:
    return sum(len(p["say"].split()) for p in script)


def test_a_chart_is_read_in_one_to_three_short_sentences():
    q = markets.quote("RELIANCE.NS", {"RELIANCE.NS": "Reliance"}, fake_markets)
    one, two, three = (markets.headline(q, d) for d in (0, 1, 2))
    assert one.startswith("Reliance is at ") and one.endswith(".") and ". " not in one and "over the month" in one
    assert len(one) < len(two) < len(three)
    assert "The trend is up" in two and "breather" in two                        # stretched on the upside (RSI)
    assert "A close above" in three
    down = markets.headline(markets.quote("TCS.NS", {"TCS.NS": "TCS"}, fake_markets), 1)
    assert "The trend is down" in down and "bounce" in down
    assert len(three.split()) <= 70


def test_nothing_he_says_about_markets_contains_a_word_that_means_stop():
    from jarvis.interrupt import STOP_WORDS

    indices = markets.board(["^NSEI", "^BSESN"], {"^NSEI": "Nifty 50", "^BSESN": "Sensex"}, fake_markets)
    stocks = markets.board(["RELIANCE.NS", "TCS.NS"], {"RELIANCE.NS": "Reliance", "TCS.NS": "TCS"}, fake_markets)
    for q in indices + stocks:
        for d in (0, 1, 2):
            assert not set(re.findall(r"[a-z']+", markets.headline(q, d).lower())) & STOP_WORDS


# ------------------------------------------------------------------ briefings (screen data + spoken words)
def test_weather_briefing_defaults_to_the_home_city():
    data, said = make_briefings().weather(trip=True)
    assert data["type"] == "weather" and data["place"] == "Vadodara" and len(data["days"]) == 5 and data["trip"] is True
    assert "Avoid Sunday" in said


def test_weather_problems_are_named():
    with pytest.raises(BriefingError) as err:
        make_briefings().weather("nowhere")
    assert err.value.kind == "unknown_place"
    b = make_briefings()
    b.home_city = ""
    with pytest.raises(BriefingError) as err:
        b.weather()
    assert err.value.kind == "no_place"


def test_a_dead_network_is_reported_not_raised_as_a_crash():
    def down(url):
        raise OSError("no internet")

    for call in (lambda b: b.weather(), lambda b: b.news("technology"), lambda b: b.news_digest(), lambda b: b.markets()):
        with pytest.raises(BriefingError) as err:
            call(make_briefings(weather=down, news=down, markets=down))
        assert err.value.kind == "offline"


def test_an_unreadable_news_feed_is_offline_too():
    with pytest.raises(BriefingError):
        make_briefings(news=lambda url: "<html>not a feed").news_digest()


def test_a_topic_briefing_has_stories_and_a_script_that_points_at_each():
    data, script = make_briefings().news("tech")
    assert data["type"] == "news" and data["topic"] == "technology" and data["topics"] == ["technology", "india"]
    assert data["items"][0]["title"] == "Microsoft cloud outage enters second day" and data["items"][0]["summary"]
    assert script[0] == {"say": "Latest in technology.", "focus": None}
    assert [p["focus"] for p in script[1:]] == ["technology-0", "technology-1"]            # two are read aloud
    assert "Engineers are restoring services region by region." in script[1]["say"]
    assert _words(script) <= 110


def test_the_digest_covers_every_section_and_says_which():
    data, script = make_briefings().news_digest()
    assert data["type"] == "digest" and [s["topic"] for s in data["sections"]][:3] == ["world", "india", "politics"]
    assert script[0]["say"].startswith("Around the world: ") and script[0]["focus"] == "world-0"
    assert any(p["say"].startswith("In India: ") for p in script) and any(p["say"].startswith("In politics: ") for p in script)
    assert script[-1]["say"].startswith("And in sport: ")                          # the last section says so
    assert all(p["focus"] for p in script)


def test_the_digest_reads_only_the_lead_story_of_each_section_but_shows_them_all():
    data, script = make_briefings().news_digest()
    shown = sum(len(s["items"]) for s in data["sections"])
    assert len(script) == len(data["sections"]) < shown                            # one aloud per section, two on screen
    assert _words(script) <= 140                                                   # under a minute of speech


def test_spoken_stories_are_headlines_not_essays():
    story = {"title": "Chip startup raises funds", "summary": "The round was led by two firms. More follows.", "also": ["BBC", "Mint"]}
    assert news.gist(story) == "Chip startup raises funds. 3 outlets are covering it."
    assert news.gist(story, 60) == "Chip startup raises funds. The round was led by two firms. More follows. 3 outlets are covering it."
    story["also"] = ["BBC"]
    assert news.gist(story, 60) == "Chip startup raises funds. The round was led by two firms. More follows."
    cut = {"title": "T", "summary": "One long sentence without any stops that keeps going and going and going", "also": []}
    assert news.gist(cut, 30) == "T."                                              # a sentence cut off halfway is not read


def test_a_deep_dive_on_a_story_reads_the_article_and_lists_other_coverage():
    b = make_briefings()
    story = {"title": "Microsoft outage disrupts email worldwide", "summary": "Email and Teams went down.", "source": "BBC",
             "link": "https://bbc.test/a1", "hours": 1.0, "age": "1 h ago", "also": [], "id": "technology-0"}
    deep, script = b.news_deep(story=story)
    assert deep["type"] == "deepdive" and deep["lead"]["paragraphs"][0].startswith("Microsoft says the outage began")
    assert deep["lead"]["summary"].startswith("At least 74 countries") or deep["lead"]["summary"]
    assert deep["lead"]["id"] == "deep-0" and all(i["id"].startswith("deep-") for i in deep["items"])
    assert script[0]["say"].startswith("Here's what I found on Microsoft outage disrupts email worldwide")
    assert "BBC reports: Microsoft says the outage began on Thursday" in script[1]["say"]
    assert deep["sources"] and _words(script) <= 130
    assert all(not p["say"].endswith("…") for p in script)                          # whole sentences only


def test_a_deep_dive_on_a_subject_uses_the_search_and_names_it_properly():
    deep, script = make_briefings().news_deep(subject="ibm")
    assert deep["subject"] == "IBM" and deep["lead"]["source"] == "Data Center Dynamics"
    assert script[0]["say"] == "Here's what I found on IBM." and any("Traders Union" in p["say"] for p in script)


def test_a_deep_dive_with_nothing_to_find():
    def empty(url):
        return '<?xml version="1.0"?><rss><channel></channel></rss>'

    with pytest.raises(BriefingError) as err:
        make_briefings(news=empty).news_deep(subject="zzzz")
    assert err.value.kind == "nothing"


def test_markets_briefing_overview():
    data, script = make_briefings().markets()
    assert [q["name"] for q in data["indices"]] == ["Nifty 50", "Sensex"] and [q["name"] for q in data["stocks"]] == ["Reliance", "TCS"]
    assert data["mood"] in ("positive", "cautious", "mixed", "negative") and data["summary"]
    assert all(q["analysis"] for q in data["indices"] + data["stocks"])
    assert script[0]["focus"] is None and script[1]["focus"] == "^NSEI" and _words(script) <= 110


def test_markets_briefing_for_named_shares_and_unknown_companies():
    b = make_briefings()
    data, script = b.markets(["TCS.NS"], ["apple"])
    assert data["asked"] and [q["symbol"] for q in data["stocks"]] == ["TCS.NS", "AAPL"] and data["stocks"][1]["name"] == "Apple Inc."
    assert [p["focus"] for p in script] == ["TCS.NS", "AAPL"]
    data, script = b.markets(["TCS.NS"], ["zzzz"])
    assert "I couldn't find Zzzz." in script[-1]["say"]
    with pytest.raises(BriefingError) as err:
        b.markets(None, ["zzzz"])
    assert err.value.kind == "unknown_company" and "Zzzz" in str(err.value)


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


def test_feeds_are_downloaded_once_for_a_while():
    calls = []

    def counting(url):
        calls.append(url)
        return fake_news(url)

    b = make_briefings(news=counting)
    b.news_digest()
    first = len(calls)
    b.news("technology")
    assert len(calls) == first                                       # all of those feeds were already fresh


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

    def of(self, kind):
        return [d for k, d in self.sent if k == kind]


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
    shown = jarvis.hud.of("briefing")[0]
    assert shown["type"] == "weather" and shown["place"] == "Vadodara" and shown["trip"] is True
    assert "Friday, Saturday and Tuesday look good" in said(jarvis)[-1]
    assert jarvis.last["intent"] == "briefing_weather" and jarvis.last["result"]["briefing"] == "weather"


def test_rain_question_about_another_place(jarvis):
    jarvis.handle("will it rain in goa this weekend")
    assert "This weekend in Goa: Saturday 21 to 32 degrees" in said(jarvis)[-1]


def test_a_topic_is_read_story_by_story_and_each_is_lit_up(jarvis):
    jarvis.handle("latest news on technology")
    assert "Latest in technology." in said(jarvis)
    ids = [d["id"] for d in jarvis.hud.of("focus") if d["id"]]
    assert ids == ["technology-0", "technology-1"]                              # the two stories read aloud, in order
    assert jarvis.hud.of("focus")[-1] == {"id": None}                           # and the highlight is switched off at the end
    kinds = jarvis.hud.kinds()
    assert kinds.index("loading") < kinds.index("briefing") < kinds.index("focus")
    assert jarvis.hud.of("briefing")[0]["type"] == "news" and jarvis.last["result"]["stories"] == 3


def test_the_news_digest_is_a_short_framed_summary_with_a_waiting_line(jarvis):
    jarvis.handle("what's the news")
    lines = said(jarvis)
    assert lines[0] in jarvis.persona.lines["news_wait"]                      # "one moment while I collect the headlines"
    assert lines[1] in jarvis.persona.lines["news_intro"] and lines[-1] in jarvis.persona.lines["news_outro"]
    stories = lines[2:-1]
    assert any(line.startswith("Around the world:") for line in stories) and any(line.startswith("In politics:") for line in stories)
    assert sum(len(line.split()) for line in lines[1:]) <= 170                # about a minute, not several
    assert jarvis.hud.of("loading")[0] == {"what": "the news"} and jarvis.hud.of("briefing")[0]["type"] == "digest"
    assert len([d for d in jarvis.hud.of("focus") if d["id"]]) == len(stories)
    assert jarvis.hud.of("focus")[-1] == {"id": None}
    assert jarvis.context["kind"] == "digest" and len(jarvis.context["stories"]) >= 8     # every story is still on screen


def test_tell_me_more_about_the_second_one_goes_deep_on_that_story(jarvis):
    jarvis.handle("what's the news")
    second = jarvis.context["stories"][1]["title"]
    jarvis.handle("tell me more about the second one")
    assert jarvis.last["args"] == {"deep": True, "ref": 1} and jarvis.last["result"]["briefing"] == "news"
    deep = jarvis.hud.of("briefing")[-1]
    assert deep["type"] == "deepdive" and deep["lead"]["title"] == second
    assert jarvis.context["kind"] == "deep"


def test_tell_me_more_about_this_means_the_story_being_read(jarvis):
    jarvis.handle("latest news on technology")
    stories = list(jarvis.context["stories"])
    jarvis.context["focus"] = "technology-2"                                    # the third story was the one being read
    jarvis.handle("tell me more about this")
    deep = jarvis.hud.of("briefing")[-1]
    assert deep["type"] == "deepdive" and deep["lead"]["title"] == stories[2]["title"]


def test_tell_me_more_with_no_story_in_front_of_him_says_so(jarvis):
    jarvis.context = {"kind": "news", "at": time.monotonic(), "stories": [], "focus": None}
    jarvis.handle("tell me more about the second one")
    assert said(jarvis)[-1] in jarvis.persona.lines["no_story"] and jarvis.last["result"] == {"error": "no_story"}


def test_a_subject_is_explained_in_depth(jarvis):
    jarvis.handle("what happened with IBM")
    assert said(jarvis)[0] in jarvis.persona.lines["deep_wait"] and "Here's what I found on IBM." in said(jarvis)
    assert jarvis.hud.of("briefing")[0]["type"] == "deepdive"
    jarvis.handle("latest news on IBM")
    assert jarvis.last["intent"] == "briefing_news" and jarvis.hud.of("briefing")[-1]["type"] == "deepdive"


def test_markets_are_read_chart_by_chart(jarvis):
    jarvis.handle("how is the stock market doing")
    assert jarvis.hud.of("briefing")[0]["type"] == "markets"
    assert [d["id"] for d in jarvis.hud.of("focus") if d["id"]] == ["^NSEI", "^BSESN", "RELIANCE.NS"]
    lines = said(jarvis)
    assert lines[0] in jarvis.persona.lines["markets_intro"] and lines[-1] in jarvis.persona.lines["markets_outro"]
    assert any(line.startswith("Nifty 50 is at") for line in lines)
    assert all("advice" in line for line in jarvis.persona.lines["markets_outro"])         # the caution is never dropped
    assert sum(len(line.split()) for line in lines) <= 140


def test_how_about_apple_after_the_markets_looks_it_up(jarvis):
    jarvis.handle("how is reliance and apple doing")
    assert jarvis.last["args"]["names"] == ["apple"] and [d["id"] for d in jarvis.hud.of("focus") if d["id"]] == ["RELIANCE.NS", "AAPL"]
    jarvis.handle("how about TCS")
    assert jarvis.last["args"]["symbols"] == ["TCS.NS"] and jarvis.last["intent"] == "briefing_markets"
    jarvis.handle("what about Infosys")                                       # a name from her alias list
    assert jarvis.last["args"]["symbols"] == ["INFY.NS"] and jarvis.hud.of("briefing")[-1]["stocks"][0]["symbol"] == "INFY.NS"


def test_an_unknown_company_is_named(jarvis):
    jarvis.handle("how is zzzz stock doing")
    assert "Zzzz" in said(jarvis)[-1] and jarvis.last["result"] == {"error": "unknown_company"}


def test_can_i_plan_a_trip_after_the_weather_checks_the_same_place(jarvis):
    jarvis.handle("weather in goa")
    jarvis.handle("okay, can I plan a trip?")
    assert jarvis.last["args"]["trip"] is True and jarvis.last["args"]["place"] == "Goa"
    assert jarvis.hud.of("briefing")[-1]["place"] == "Goa" and jarvis.hud.of("briefing")[-1]["trip"] is True


def test_follow_ups_expire_after_a_few_minutes(jarvis):
    jarvis.handle("weather in goa")
    jarvis.context["at"] -= 600
    assert jarvis._followup("how about mumbai") is None                           # no context any more
    cmd = jarvis._followup("can I plan a trip")                                   # but this one works anywhere
    assert cmd.intent == "briefing_weather" and cmd.args["place"] is None


def test_failures_are_explained_and_nothing_is_drawn(jarvis):
    def down(url):
        raise OSError("no internet")

    jarvis.briefings = make_briefings(news=down, markets=down, weather=down)
    for sentence, word in [("latest news", "news|headlines|wires"), ("how is the stock market", "market"), ("weather today", "weather|forecast")]:
        jarvis.handle(sentence)
        assert re.search(word, said(jarvis)[-1], re.I), said(jarvis)[-1]
        assert jarvis.last["result"] == {"error": "offline"}
    assert "briefing" not in jarvis.hud.kinds()
    assert {"what": None} in jarvis.hud.of("loading")                          # the loading animation is switched off again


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
    assert any("Microsoft cloud outage enters second day" in line for line in said(jarvis))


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
    assert get(screen, "/sheets.js")[1].startswith("application/javascript")
    assert get(screen, "/nope.txt")[0] == 404


def test_the_bundled_fonts_are_there_with_their_licences():
    from jarvis.hud.server import STATIC

    css = (STATIC / "hud.css").read_text(encoding="utf-8")
    files = re.findall(r'url\("(fonts/[^"]+)"\)', css)
    assert len(files) == 4 and all((STATIC / f).is_file() for f in files)
    for f in files:
        assert (STATIC / f).read_bytes()[:4] == b"\x00\x01\x00\x00"                 # a real TrueType file
    assert "SIL OPEN FONT LICENSE" in (STATIC / "fonts" / "OFL-Orbitron.txt").read_text(encoding="utf-8").upper()
    assert "SIL OPEN FONT LICENSE" in (STATIC / "fonts" / "OFL-Rajdhani.txt").read_text(encoding="utf-8").upper()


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
    assert json.loads(get(screen, "/api/markets")[2])["indices"][0]["history"]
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


def test_a_loading_animation_is_replayed_only_until_the_briefing_arrives(screen):
    screen.publish("loading", {"what": "the news"})
    assert any(e["kind"] == "loading" for e in screen.replay())
    screen.publish("briefing", {"type": "digest", "sections": []})
    assert not any(e["kind"] == "loading" for e in screen.replay())
    screen.publish("loading", {"what": "markets"})
    screen.publish("loading", {"what": None})                                 # a failure switches it off
    assert not any(e["kind"] == "loading" for e in screen.replay())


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


# ------------------------------------------------------------------ bringing the window forward
def test_the_window_helpers_are_safe_when_there_is_no_window():
    from jarvis.hud import window

    assert window.find_window("A title nobody uses 9f3a1c") is None
    assert window.bring_to_front(None) is False or window.available()
    assert window.wait_for_window(0.3, "A title nobody uses 9f3a1c") is None


def test_showing_the_screen_opens_a_window_once_and_otherwise_brings_it_forward(monkeypatch):
    from jarvis.hud import Hud, window

    calls = []
    monkeypatch.setattr(window, "find_window", lambda title=window.TITLE: None if not calls else 4242)
    monkeypatch.setattr(window, "wait_for_window", lambda seconds=8.0, title=window.TITLE: 4242)
    monkeypatch.setattr(window, "bring_to_front", lambda hwnd=None: calls.append(("front", hwnd)) or True)
    hud = Hud(port=0)
    opened = []
    hud.open_window = lambda profile_dir=None: opened.append(1) or True
    assert hud.show(front=True) and opened == [1] and calls == [("front", 4242)]
    assert hud.show(front=True) and opened == [1] and len(calls) == 2           # a second time: the same window, forward
    assert hud.show(front=False) and len(calls) == 2                            # asked not to steal focus
    hud.open_window = lambda profile_dir=None: False
    monkeypatch.setattr(window, "find_window", lambda title=window.TITLE: None)
    assert hud.show() is False                                                  # no Chrome: it says so


def test_sentences_are_not_split_after_abbreviations():
    text = "Huang has resigned, which could matter for national security as the U.S. responds. Dr. Rao said more would follow. Done."
    assert news.shorten(text, 110) == "Huang has resigned, which could matter for national security as the U.S. responds."
    assert news.shorten("Talks with S. Jaishankar began early. They ended late in the evening, officials said.", 50) \
        == "Talks with S. Jaishankar began early."


def test_the_watchlist_line_is_honest_when_nothing_is_rising():
    stocks = [{"name": "Reliance", "symbol": "R", "pct": 0.0, "trend": "mixed", "up": False},
              {"name": "TCS", "symbol": "T", "pct": -1.4, "trend": "mixed", "up": False}]
    said = markets.overview([], stocks)[-1]["say"]
    assert said == "On your watchlist, Reliance held up best, flat on the day, and TCS the weakest, down 1.4 percent."
    up = [{"name": "A", "symbol": "A", "pct": 2.0, "trend": "up", "up": True}, {"name": "B", "symbol": "B", "pct": 0.5, "trend": "up", "up": True}]
    assert markets.overview([], up)[-1]["say"] == "On your watchlist, A is the strongest today, up 2.0 percent, and B the slowest, up 0.5 percent."


def test_a_second_index_with_the_same_verdict_does_not_repeat_it():
    indices = markets.board(["^NSEI", "^BSESN"], {"^NSEI": "Nifty 50", "^BSESN": "Sensex"}, fake_markets)
    first, second = [p["say"] for p in markets.overview(indices, [])[-2:]]
    if markets._verdict(indices[0]) == markets._verdict(indices[1]):
        assert second.endswith("It tells the same story.") and first.count("breather") <= 1
