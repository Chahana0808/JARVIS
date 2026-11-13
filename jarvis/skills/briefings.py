"""Briefings: weather, news and markets, ready for the screen AND for the voice.

Each method returns (screen_data, spoken_text). The screen_data is what the HUD draws;
the spoken text is the short version JARVIS says aloud. Network fetchers are injectable
so tests never touch the internet.
"""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from xml.etree.ElementTree import ParseError          # a broken news feed raises this

from . import article, markets, news, travel, weather


_TOPIC_NAMES = {"india": "India", "world": "the world", "politics": "politics"}
# How each section of the digest is introduced when read aloud (varied, so it doesn't sound like a list)
_DIGEST_LEAD = {"world": "Around the world:", "india": "In India:", "politics": "In politics:",
                "technology": "In technology:", "business": "In business:", "sports": "In sport:"}


def _digest_lead(topic: str, position: int, total: int) -> str:
    lead = _DIGEST_LEAD.get(topic) or f"In {_topic_name(topic)}:"
    if total >= 3 and position == total - 1:                         # the last one: "And in sport: ..."
        lead = "And " + lead[0].lower() + lead[1:]
    return lead


def _topic_name(topic: str | None) -> str:
    return _TOPIC_NAMES.get(topic or "", topic or "the news")


def _short_label(text: str, limit: int = 70) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def _same_story(a: dict, b: dict) -> bool:
    """True when two stories are about the same event (their headlines share the main words)."""
    return news.same_event(news._keywords(a["title"]), news._keywords(b["title"]))


class BriefingError(Exception):
    """Something went wrong; .kind says what ("no_place", "unknown_place", "offline")."""

    def __init__(self, kind: str, detail: str = ""):
        super().__init__(detail or kind)
        self.kind = kind


class Briefings:
    CACHE_SECONDS = 90

    def __init__(self, cfg: dict | None = None, geocode=travel.geocode, home_city: str = "", fetchers: dict | None = None,
                 clock=time.monotonic):
        cfg = cfg or {}
        self.news_cfg = cfg.get("news") or {}
        self.markets_cfg = cfg.get("markets") or {}
        self.weather_cfg = cfg.get("weather") or {}
        self.geocode, self.home_city, self.clock = geocode, home_city, clock
        fetchers = fetchers or {}
        self.fetch_weather = fetchers.get("weather", weather.fetch_json)
        self.fetch_news = fetchers.get("news", news.fetch_text)
        self.fetch_markets = fetchers.get("markets", markets.fetch_json)
        self.fetch_page = fetchers.get("page", article.fetch_page)         # an article's own page
        self.fetch_pool = ThreadPoolExecutor(max_workers=4)
        self.utcnow = lambda: datetime.now(timezone.utc)                    # tests replace this with a fixed moment
        self._cache: dict = {}

    # ------------------------------------------------------------------ helpers
    def _cached(self, key, make):
        hit = self._cache.get(key)
        if hit and self.clock() - hit[0] < self.CACHE_SECONDS:
            return hit[1]
        value = make()
        self._cache[key] = (self.clock(), value)
        return value

    @property
    def topics(self) -> list[str]:
        return list(self.news_cfg.get("topics") or ["technology", "india", "world", "business", "sports"])

    @property
    def names(self) -> dict:
        return self.markets_cfg.get("names") or {}

    # ------------------------------------------------------------------ weather
    def weather(self, place: str | None = None, days: int | None = None, when: str | None = None, trip: bool = False,
                rain: bool = False):
        name = (place or self.home_city or "").strip()
        if not name:
            raise BriefingError("no_place")
        try:
            found = travel.resolve_place(name, self.geocode)
        except OSError as exc:
            raise BriefingError("offline", repr(exc)) from exc
        if not found:
            raise BriefingError("unknown_place", name)
        days = days or int(self.weather_cfg.get("days", 5))
        limits = {k: v for k, v in self.weather_cfg.items() if k != "days"}
        try:
            fc = self._cached(("weather", found["lat"], found["lon"], days), lambda: weather.forecast(
                found["lat"], found["lon"], days, limits, self.fetch_weather))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise BriefingError("offline", repr(exc)) from exc
        shown = found["name"]
        data = {"type": "weather", "place": shown, "country": found.get("country", ""), "trip": trip, "when": when, **fc}
        return data, weather.spoken(fc, shown, when, trip, rain)

    # ------------------------------------------------------------------ news
    # news(), news_digest() and news_deep() return (screen data, script). A script is a list of
    # {"say": words, "focus": id of the story being spoken}: the screen lights up each story as it is read.
    def _feeds(self) -> dict:
        """Publisher feeds per topic: the built-in list, overridden by `news.feeds` in briefings.yaml."""
        feeds = {k: list(v) for k, v in news.DEFAULT_FEEDS.items()}
        for topic, entries in (self.news_cfg.get("feeds") or {}).items():
            feeds[str(topic).lower()] = [(str(e.get("name", topic)), str(e["url"])) for e in entries if e.get("url")]
        return feeds

    def _fetch(self, url: str) -> str:
        """Feed downloads, remembered for two minutes so a digest and a follow-up don't download everything twice."""
        hit = self._cache.get(("feed", url))
        if hit and self.clock() - hit[0] < 120:
            return hit[1]
        text = self.fetch_news(url)
        self._cache[("feed", url)] = (self.clock(), text)
        return text

    def _no_news(self, exc: Exception):
        return BriefingError("offline", repr(exc))

    def news(self, topic: str | None = None):
        """The freshest stories on one topic, each with its short explanation."""
        topic = news.canonical_topic(topic)
        count = int(self.news_cfg.get("count", 8))
        try:
            items = news.headlines(topic, count, self._fetch, self.utcnow(), feeds=self._feeds())
        except (OSError, ValueError, ParseError) as exc:
            raise self._no_news(exc) from exc
        if not items:
            raise BriefingError("offline", "empty feed")
        data = {"type": "news", "topic": topic or "top stories", "topics": self.topics, "items": items}
        n = int(self.news_cfg.get("spoken", 3))
        script = [{"say": f"Latest in {_topic_name(topic)}." if topic else "Here are the top stories.", "focus": None}]
        chars = int(self.news_cfg.get("spoken_summary_chars", 130))
        script += [{"say": news.gist(s, chars), "focus": s["id"]} for s in items[:n]]
        return data, script

    def news_digest(self):
        """The top stories from every section (world, India, politics, technology, business, sports...)."""
        topics = list(self.news_cfg.get("digest") or ["world", "india", "politics", "technology", "business", "sports"])
        per = int(self.news_cfg.get("digest_per_topic", 2))
        try:
            sections = news.digest(topics, per, self._fetch, self.utcnow(), feeds=self._feeds())
        except (OSError, ValueError, ParseError) as exc:
            raise self._no_news(exc) from exc
        if not sections:
            raise BriefingError("offline", "empty feeds")
        data = {"type": "digest", "sections": sections, "topics": self.topics}
        # Aloud: the lead story of each section, headline only. The screen carries every story and its explanation;
        # "tell me more about the second one" goes deeper into any of them.
        aloud = max(int(self.news_cfg.get("digest_spoken", 1)), 1)
        chars = int(self.news_cfg.get("digest_summary_chars", 0))
        script = []
        for position, section in enumerate(sections):
            lead = _digest_lead(section["topic"], position, len(sections))
            for i, story in enumerate(section["items"][:aloud]):
                script.append({"say": (lead + " " if i == 0 else "") + news.gist(story, chars), "focus": story["id"]})
        return data, script

    def news_deep(self, subject: str | None = None, story: dict | None = None):
        """One story or subject in depth: the lead story's own opening paragraphs, plus what else is being reported."""
        query = subject or " ".join(sorted(news._keywords(story["title"]), key=story["title"].lower().find)[:5])
        reads = {}
        if story is not None:                                           # start reading her story while the rest is searched
            reads[id(story)] = self.fetch_pool.submit(article.read, story["link"], self.fetch_page)
        try:
            found = news.related(query, 8, self._fetch, self.utcnow(), feeds=self._feeds())
        except (OSError, ValueError, ParseError) as exc:
            raise self._no_news(exc) from exc
        if story is not None:                                           # the story she asked about leads
            found = [story] + [s for s in found if not _same_story(s, story)]
        if not found:
            raise BriefingError("nothing", subject or story["title"])
        lead, others = found[0], found[1:6]
        reading = [lead] + others[:2]
        for item in reading:
            reads.setdefault(id(item), self.fetch_pool.submit(article.read, item["link"], self.fetch_page))
        for item in reading:
            text = reads[id(item)].result()
            item["paragraphs"] = text["paragraphs"]
            if len(text["description"]) > len(item.get("summary", "")):
                item["summary"] = news.shorten(text["description"], 600)
        for item in found:
            item.setdefault("paragraphs", [])
        for i, item in enumerate([lead] + others):
            item["id"] = f"deep-{i}"
        label = news.proper_name(subject, found) if subject else lead["title"]
        data = {"type": "deepdive", "subject": label, "lead": lead, "items": others,
                "sources": sorted({s["source"] for s in found} | {o for s in found for o in s["also"]})}
        script = [{"say": (f"Here's what I found on {_short_label(label)}." if subject else "Here's that story in more detail."), "focus": lead["id"]}]
        paragraphs = lead["paragraphs"][:2]
        if paragraphs:                                                  # the article's own opening, in whole sentences
            first = news.clip_spoken(paragraphs[0], int(self.news_cfg.get("deep_chars", 280)))
            if len(first) < 120 and len(paragraphs) > 1:
                first += " " + news.clip_spoken(paragraphs[1], 160)
            script.append({"say": f"{lead['source']} reports: {first}", "focus": lead["id"]})
        else:
            script.append({"say": news.gist(lead, int(self.news_cfg.get("deep_chars", 280))), "focus": lead["id"]})
        if lead["also"]:
            outlets = lead["also"][:3]
            script.append({"say": "It's also being covered by " + (", ".join(outlets[:-1]) + " and " + outlets[-1]
                                                                   if len(outlets) > 1 else outlets[0]) + ".", "focus": lead["id"]})
        if others:                                                      # the other reports: on screen, one line aloud
            script.append({"say": f"Another report, from {others[0]['source']}: " + news.clip_spoken(others[0]["title"], 110).rstrip(".!?") + ".",
                           "focus": others[0]["id"]})
        return data, script

    # ------------------------------------------------------------------ markets
    def markets(self, symbols: list[str] | None = None, names: list[str] | None = None):
        """The market as charts plus a plain-language technical read. With nothing named: the indices and your
        watchlist. With names ("Reliance", "Apple"): just those. Returns (screen data, script of passages)."""
        indices = list(self.markets_cfg.get("indices") or [])
        watch = list(self.markets_cfg.get("watchlist") or [])
        asked = list(symbols or [])
        extra_names, missing = {}, []
        for name in names or []:                                      # a company the aliases don't know: ask Yahoo
            hit = markets.lookup(name, self.fetch_markets)
            if hit and hit[0] not in asked:
                asked.append(hit[0])
                extra_names[hit[0]] = hit[1]
            elif not hit:
                missing.append(name)
        if (symbols or names) and not asked:
            raise BriefingError("unknown_company", (missing or ["that"])[0].title())
        wanted = asked or indices + watch
        all_names = {**self.names, **extra_names}
        quotes = self._cached(("markets", tuple(wanted)), lambda: markets.board(wanted, all_names, self.fetch_markets))
        if not quotes:
            raise BriefingError("offline", "no quotes")
        for q in quotes:
            q["analysis"] = markets.narrate(q)
        by_symbol = {q["symbol"]: q for q in quotes}
        if asked:
            shown_indices = [by_symbol[s] for s in asked if s.startswith("^") and s in by_symbol]
            shown_stocks = [by_symbol[s] for s in asked if not s.startswith("^") and s in by_symbol]
        else:
            shown_indices = [by_symbol[s] for s in indices if s in by_symbol]
            shown_stocks = [by_symbol[s] for s in watch if s in by_symbol]
        level, line = markets.mood(shown_indices, shown_stocks if not asked else [])
        data = {"type": "markets", "asked": bool(asked), "indices": shown_indices, "stocks": shown_stocks,
                "mood": level, "summary": line}
        if asked:
            shown = shown_indices + shown_stocks
            detail = 2 if len(shown) == 1 else 1 if len(shown) <= 3 else 0
            script = [{"say": markets.headline(q, detail), "focus": q["symbol"]} for q in shown]
            if missing:
                script.append({"say": f"I couldn't find {' or '.join(m.title() for m in missing)}.", "focus": None})
        else:
            script = markets.overview(shown_indices, shown_stocks)
        return data, script

    # ------------------------------------------------------------------ for the screen's own requests
    def providers(self) -> dict:
        """Functions the HUD can call by itself (/api/weather?place=..., /api/news?topic=..., /api/markets)."""
        return {
            "weather": lambda place=None, days=None, **_: self.weather(place, int(days) if days else None)[0],
            "news": lambda topic=None, **_: self.news(topic)[0],
            "markets": lambda symbols=None, **_: self.markets([s for s in (symbols or "").split(",") if s] or None)[0],
        }


