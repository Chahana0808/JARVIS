"""News headlines from Google News RSS feeds (free, no key). Only the topic is sent."""
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

_EDITION = "hl=en-IN&gl=IN&ceid=IN:en"
_TOPIC_FEEDS = {"technology": "TECHNOLOGY", "business": "BUSINESS", "world": "WORLD", "india": "NATION",
                "sports": "SPORTS", "science": "SCIENCE", "health": "HEALTH", "entertainment": "ENTERTAINMENT"}
_ALIASES = {"tech": "technology", "it": "technology", "gadgets": "technology", "economy": "business",
            "finance": "business", "markets": "business", "international": "world", "global": "world",
            "national": "india", "indian": "india", "sport": "sports", "cricket": "sports", "movies": "entertainment",
            "bollywood": "entertainment", "medical": "health"}
MAX_BYTES = 2_000_000


def canonical_topic(spoken: str | None) -> str | None:
    """'tech' -> 'technology'. None means the general top stories."""
    t = (spoken or "").lower().strip(" .?")
    t = re.sub(r"^(?:the |today'?s |latest |top |breaking )+", "", t)
    t = re.sub(r"\s+(?:news|headlines|updates|stories)$", "", t).strip()
    if t in ("", "top", "everything", "anything", "general", "today", "what's happening", "latest"):
        return None
    return _ALIASES.get(t, t)


def feed_url(topic: str | None) -> str:
    topic = canonical_topic(topic)
    if topic is None:
        return f"https://news.google.com/rss?{_EDITION}"
    if topic in _TOPIC_FEEDS:
        return f"https://news.google.com/rss/headlines/section/topic/{_TOPIC_FEEDS[topic]}?{_EDITION}"
    return f"https://news.google.com/rss/search?q={urllib.parse.quote(topic)}&{_EDITION}"      # any other subject


def fetch_text(url: str, timeout: float = 8.0) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        return reply.read(MAX_BYTES).decode("utf-8", "replace")


def _age(published: str | None, now: datetime | None = None) -> str:
    try:
        when = parsedate_to_datetime(published)
    except (TypeError, ValueError):
        return ""
    seconds = ((now or datetime.now(timezone.utc)) - when).total_seconds()
    if seconds < 3600:
        return f"{max(int(seconds // 60), 1)} min ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)} h ago"
    return f"{int(seconds // 86400)} d ago"


def headlines(topic: str | None = None, count: int = 6, fetch=fetch_text, now: datetime | None = None) -> list[dict]:
    """[{'title', 'source', 'age', 'link'}, ...], newest first. The "- Source" Google adds is split off."""
    root = ET.fromstring(fetch(feed_url(topic)))
    out = []
    for item in root.findall("./channel/item")[: count * 2]:
        title = (item.findtext("title") or "").strip()
        source = (item.findtext("source") or "").strip()
        if source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3].strip()
        elif " - " in title:
            title, source = title.rsplit(" - ", 1)
        if title and title not in [h["title"] for h in out]:
            out.append({"title": title, "source": source, "age": _age(item.findtext("pubDate"), now),
                        "link": (item.findtext("link") or "").strip()})
        if len(out) == count:
            break
    return out


def spoken(topic: str | None, items: list[dict], count: int = 2) -> str:
    """'In technology: <headline>. <headline>.' (a headline with no full stop gets one)"""
    if not items:
        return ""
    lead = f"In {canonical_topic(topic)}: " if canonical_topic(topic) else "Top stories: "
    shorten = lambda s: (s[:117].rsplit(" ", 1)[0] + "...") if len(s) > 120 else s       # noqa: E731
    return lead + " ".join(shorten(h["title"]).rstrip(".") + "." for h in items[:count])
