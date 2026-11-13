"""Briefings: weather, news and markets, ready for the screen AND for the voice.

Each method returns (screen_data, spoken_text). The screen_data is what the HUD draws;
the spoken text is the short version JARVIS says aloud. Network fetchers are injectable
so tests never touch the internet.
"""
import time
from xml.etree.ElementTree import ParseError          # a broken news feed raises this

from . import markets, news, travel, weather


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
    def news(self, topic: str | None = None):
        topic = news.canonical_topic(topic)
        count = int(self.news_cfg.get("count", 6))
        try:
            items = self._cached(("news", topic, count), lambda: news.headlines(topic, count, self.fetch_news))
        except (OSError, ValueError, ParseError) as exc:
            raise BriefingError("offline", repr(exc)) from exc
        if not items:
            raise BriefingError("offline", "empty feed")
        data = {"type": "news", "topic": topic or "top stories", "topics": self.topics, "items": items}
        return data, news.spoken(topic, items, int(self.news_cfg.get("spoken", 2)))

    # ------------------------------------------------------------------ markets
    def markets(self, symbols: list[str] | None = None):
        indices = list(self.markets_cfg.get("indices") or [])
        watch = list(self.markets_cfg.get("watchlist") or [])
        asked = list(symbols or [])
        wanted = asked or indices + watch
        key = ("markets", tuple(wanted))
        quotes = self._cached(key, lambda: markets.board(wanted, self.names, self.fetch_markets))
        if not quotes:
            raise BriefingError("offline", "no quotes")
        by_symbol = {q["symbol"]: q for q in quotes}
        data = {"type": "markets", "asked": bool(asked),
                "indices": [by_symbol[s] for s in (indices if not asked else []) if s in by_symbol],
                "stocks": [by_symbol[s] for s in (watch if not asked else asked) if s in by_symbol]}
        if asked:
            data["indices"] = [by_symbol[s] for s in asked if s.startswith("^") and s in by_symbol]
            data["stocks"] = [by_symbol[s] for s in asked if not s.startswith("^") and s in by_symbol]
        lead = data["indices"] or data["stocks"]
        spoken = markets.spoken(lead, limit=2 if not asked else 3)
        if not asked and data["stocks"]:                       # add the day's biggest mover from the watchlist
            mover = max(data["stocks"], key=lambda q: abs(q["pct"]))
            spoken += f" On your list, {mover['name']} moved the most, {'up' if mover['up'] else 'down'} {abs(mover['pct']):.1f} percent."
        return data, spoken

    # ------------------------------------------------------------------ for the screen's own requests
    def providers(self) -> dict:
        """Functions the HUD can call by itself (/api/weather?place=..., /api/news?topic=..., /api/markets)."""
        return {
            "weather": lambda place=None, days=None, **_: self.weather(place, int(days) if days else None)[0],
            "news": lambda topic=None, **_: self.news(topic)[0],
            "markets": lambda symbols=None, **_: self.markets([s for s in (symbols or "").split(",") if s])[0],
        }


