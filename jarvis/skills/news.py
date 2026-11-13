"""News: fresh stories from publishers' own RSS feeds (they carry a short summary and the newest items first),
plus Google News search for any other subject. Free, no keys. Only the feed addresses are requested.

A "story" is {'id', 'title', 'summary', 'source', 'age', 'hours', 'link', 'also', 'published'}:
  hours  how old it is (float), age the same in words, also = other outlets that covered the same story.
"""
import html
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

_EDITION = "hl=en-IN&gl=IN&ceid=IN:en"
MAX_BYTES = 2_000_000
ATOM = "{http://www.w3.org/2005/Atom}"

# Where each topic's stories come from. Edit or add your own under news.feeds in config/briefings.yaml.
_BBC = "https://feeds.bbci.co.uk/news"
DEFAULT_FEEDS: dict[str, list[tuple[str, str]]] = {
    "technology": [("BBC", f"{_BBC}/technology/rss.xml"), ("TechCrunch", "https://techcrunch.com/feed/"),
                   ("The Verge", "https://www.theverge.com/rss/index.xml"),
                   ("Indian Express", "https://indianexpress.com/section/technology/feed/")],
    "india": [("NDTV", "https://feeds.feedburner.com/ndtvnews-india-news"),
              ("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss"),
              ("Times of India", "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms"),
              ("Indian Express", "https://indianexpress.com/section/india/feed/")],
    "world": [("BBC", f"{_BBC}/world/rss.xml"), ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
              ("The Hindu", "https://www.thehindu.com/news/international/feeder/default.rss")],
    "business": [("BBC", f"{_BBC}/business/rss.xml"), ("Mint", "https://www.livemint.com/rss/markets"),
                 ("The Hindu", "https://www.thehindu.com/business/feeder/default.rss"),
                 ("Economic Times", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms")],
    "politics": [("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss"),
                 ("Indian Express", "https://indianexpress.com/section/political-pulse/feed/"),
                 ("NDTV", "https://feeds.feedburner.com/ndtvnews-india-news"),
                 ("BBC", f"{_BBC}/world/rss.xml"), ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml")],
    "sports": [("BBC Sport", "https://feeds.bbci.co.uk/sport/rss.xml"),
               ("ESPNcricinfo", "https://www.espncricinfo.com/rss/content/story/feeds/0.xml"),
               ("The Hindu", "https://www.thehindu.com/sport/feeder/default.rss")],
}
# Topics that are a filter over broader feeds.
_FILTERS = {"politics": re.compile(r"\b(?:minister|ministry|government|govt|parliament|lok sabha|rajya sabha|election|"
                                   r"poll|bjp|congress|party|opposition|modi|president|prime minister|pm\b|senate|"
                                   r"congress|trump|putin|policy|bill|court|supreme court|diplomat|sanction|"
                                   r"treaty|vote|voters?|cabinet|chief minister|governor|mp\b|mla|talks)\b", re.I)}
_ALIASES = {"tech": "technology", "it": "technology", "gadgets": "technology", "ai": "technology",
            "economy": "business", "finance": "business", "markets": "business", "market": "business",
            "international": "world", "global": "world", "geopolitics": "world", "geographical": "world",
            "national": "india", "indian": "india", "sport": "sports", "cricket": "sports",
            "political": "politics", "government": "politics", "general": None, "top": None}
_STOP = set("the a an and or of to in on for with from by at as is are was were be been it its this that these those "
            "after over into about what why how who when new says say said will would could has have had not but "
            "more than amid also just year years week day days today live update updates news latest first".split())


# ------------------------------------------------------------------ topics
def canonical_topic(spoken: str | None) -> str | None:
    """'tech' -> 'technology'. None means the general top stories. Any other subject is kept as it is."""
    t = (spoken or "").lower().strip(" .?!")
    t = re.sub(r"^(?:the |today'?s |latest |top |breaking |some |any )+", "", t)
    t = re.sub(r"\s+(?:news|headlines|updates|stories)$", "", t).strip()
    if t in ("", "top", "everything", "anything", "today", "what's happening", "latest", "the world", "world news"):
        return "world" if t in ("the world", "world news") else None
    return _ALIASES[t] if t in _ALIASES else t


def is_topic(topic: str | None) -> bool:
    return topic in DEFAULT_FEEDS


def search_url(subject: str, window: str = "2d") -> str:
    return f"https://news.google.com/rss/search?q={urllib.parse.quote(f'{subject} when:{window}')}&{_EDITION}"


def fetch_text(url: str, timeout: float = 6.0) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        return reply.read(MAX_BYTES).decode("utf-8", "replace")


# ------------------------------------------------------------------ reading feeds
def _plain(text: str | None) -> str:
    text = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"(?:The post .*? appeared first on .*?\.?|Continue reading.*|Read more.*)$", "", text, flags=re.I).strip()
    return text


def _when(published: str | None) -> datetime | None:
    if not published:
        return None
    try:
        when = parsedate_to_datetime(published) if "," in published else datetime.fromisoformat(published.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def age_words(hours: float) -> str:
    if hours < 1:
        return f"{max(int(hours * 60), 1)} min ago"
    if hours < 24:
        return f"{int(hours)} h ago"
    return f"{int(hours // 24)} d ago"


_ABBREVIATIONS = re.compile(r"(?:\b(?:U\.S|U\.K|U\.N|E\.U|Mr|Mrs|Ms|Dr|Prof|St|Inc|Ltd|Co|Corp|vs|No|Rs|Jr|Sr|approx|etc)|\b[A-Z])\.$")


def _sentences(text: str) -> list[str]:
    """Split into sentences without breaking after "U.S.", "Dr.", "Inc." or an initial ("S. Jaishankar")."""
    out: list[str] = []
    for part in re.split(r"(?<=[.!?])\s+", text):
        if out and _ABBREVIATIONS.search(out[-1]):
            out[-1] += " " + part
        else:
            out.append(part)
    return out


def shorten(text: str, limit: int = 240) -> str:
    """Whole sentences up to `limit` characters (a long first sentence is cut at a word instead)."""
    text = _plain(text)
    if len(text) <= limit:
        return text
    out = ""
    for s in _sentences(text):
        if out and len(out) + len(s) + 1 > limit:
            break
        out = f"{out} {s}".strip()
    if len(out) > limit:
        out = out[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return out


def parse_feed(text: str, source: str, now: datetime | None = None) -> list[dict]:
    """Stories from an RSS or Atom document. Items with no title or no date are skipped."""
    now = now or datetime.now(timezone.utc)
    root = ET.fromstring(text)
    out = []
    for item in (root.findall(".//item") or root.findall(f".//{ATOM}entry")):
        title = _plain(item.findtext("title") or item.findtext(f"{ATOM}title"))
        link = (item.findtext("link") or "").strip()
        if not link:
            node = item.find(f"{ATOM}link")
            link = node.get("href", "") if node is not None else ""
        published = _when(item.findtext("pubDate") or item.findtext(f"{ATOM}published") or item.findtext(f"{ATOM}updated")
                          or item.findtext("{http://purl.org/dc/elements/1.1/}date"))
        if not title or published is None:
            continue
        name = source
        node = item.find("source")                                      # Google News items name their outlet
        if node is not None and (node.text or "").strip():
            name = node.text.strip()
            if title.endswith(f" - {name}"):
                title = title[: -len(name) - 3].strip()
        elif " - " in title and source == "Google News":
            title, name = title.rsplit(" - ", 1)
        summary = shorten(item.findtext("description") or item.findtext(f"{ATOM}summary") or "", 600)
        if source == "Google News" or summary.lower().startswith(title.lower()[:40]):
            summary = ""                                              # Google's "description" is just related headlines
        hours = max((now - published).total_seconds() / 3600, 0.0)
        out.append({"title": title, "summary": summary, "source": name, "hours": round(hours, 2), "age": age_words(hours),
                    "link": link, "also": [], "published": published.isoformat()})
    return out


def _keywords(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", title.lower()) if len(w) > 3 and w not in _STOP}


def same_event(a: set[str], b: set[str]) -> bool:
    """Two headlines (as keyword sets) are about the same event when they share at least two main words,
    and those are a good part of the shorter headline."""
    shared = a & b
    return len(shared) >= 2 and len(shared) / max(1, min(len(a), len(b))) >= 0.3


def cluster(stories: list[dict]) -> list[dict]:
    """Merge the same story told by several outlets: the freshest one with a summary leads, the rest become `also`."""
    stories = sorted(stories, key=lambda s: s["hours"])
    groups: list[list[dict]] = []
    for story in stories:
        words = _keywords(story["title"])
        for group in groups:
            if same_event(words, group[0].setdefault("_kw", _keywords(group[0]["title"]))):
                group.append(story)
                break
        else:
            groups.append([story])
    out = []
    for group in groups:
        lead = next((s for s in group if s["summary"]), group[0])
        merged = {k: v for k, v in lead.items() if k != "_kw"}
        merged["also"] = sorted({s["source"] for s in group if s is not lead and s["source"] != lead["source"]})
        if not merged["summary"]:                                      # borrow a summary from a sibling
            merged["summary"] = next((s["summary"] for s in group if s["summary"]), "")
        out.append(merged)
    return out


def rank(stories: list[dict]) -> list[dict]:
    """Newest first, but a story many outlets are covering counts as fresher (3 hours per extra outlet)."""
    return sorted(stories, key=lambda s: s["hours"] - 3 * len(s["also"]))


def _load(feed: tuple[str, str], fetch, now) -> list[dict]:
    name, url = feed
    try:
        return parse_feed(fetch(url), name, now)
    except (OSError, ValueError, ET.ParseError):
        return []


def _finish(stories: list[dict], topic: str, count: int, max_hours: float) -> list[dict]:
    fresh = [s for s in stories if s["hours"] <= max_hours] or stories
    ranked = rank(cluster(fresh))[:count]
    for i, story in enumerate(ranked):
        story["id"] = f"{(topic or 'top').replace(' ', '-')}-{i}"
    return ranked


def headlines(topic: str | None = None, count: int = 6, fetch=fetch_text, now: datetime | None = None,
              feeds: dict | None = None, max_hours: float = 36) -> list[dict]:
    """The freshest stories for a topic. Known topics come from the publishers' feeds; anything else is searched."""
    topic = canonical_topic(topic)
    feeds = feeds or DEFAULT_FEEDS
    now = now or datetime.now(timezone.utc)
    if topic is None:
        sources = [f for t in ("india", "world", "technology", "business") for f in feeds.get(t, [])[:2]]
        pool = _dedupe_sources(sources)
    elif topic in feeds:
        pool = _dedupe_sources(feeds[topic])
    else:
        return _finish(_load(("Google News", search_url(topic)), fetch, now), topic, count, max_hours)
    with ThreadPoolExecutor(max_workers=8) as workers:
        stories = [s for part in workers.map(lambda f: _load(f, fetch, now), pool) for s in part]
    if topic in _FILTERS:
        stories = [s for s in stories if _FILTERS[topic].search(f"{s['title']} {s['summary']}")]
    return _finish(stories, topic or "top", count, max_hours)


def _dedupe_sources(sources):
    seen, out = set(), []
    for name, url in sources:
        if url not in seen:
            seen.add(url)
            out.append((name, url))
    return out


def digest(topics: list[str], per_topic: int = 3, fetch=fetch_text, now: datetime | None = None,
           feeds: dict | None = None) -> list[dict]:
    """[{'topic', 'items': [stories]}, ...]: the top stories of each topic. A story already shown under an earlier topic
    is not repeated under a later one (the Microsoft outage is technology AND world AND business news)."""
    feeds = feeds or DEFAULT_FEEDS
    now = now or datetime.now(timezone.utc)
    urls = _dedupe_sources([f for t in topics for f in feeds.get(t, [])])
    with ThreadPoolExecutor(max_workers=8) as workers:                 # each feed is downloaded once
        cache = dict(zip([url for _, url in urls], workers.map(lambda f: _safe(fetch, f[1]), urls)))
    sections, used = [], []
    for topic in topics:
        pool = []
        for name, url in feeds.get(topic, []):
            if cache.get(url):
                try:
                    pool += parse_feed(cache[url], name, now)
                except (ValueError, ET.ParseError):
                    pass
        if topic in _FILTERS:
            pool = [s for s in pool if _FILTERS[topic].search(f"{s['title']} {s['summary']}")]
        fresh = [s for s in pool if s["hours"] <= 36] or pool
        items = []
        for story in rank(cluster(fresh)):
            words = _keywords(story["title"])
            if any(same_event(words, u) for u in used):
                continue                                               # told already, under another topic
            used.append(words)
            items.append(story)
            if len(items) == per_topic:
                break
        for i, story in enumerate(items):
            story["id"] = f"{topic}-{i}"
        if items:
            sections.append({"topic": topic, "items": items})
    return sections


def _safe(fn, *args):
    try:
        return fn(*args)
    except (OSError, ValueError):
        return ""


# ------------------------------------------------------------------ spoken words
def spoken(topic: str | None, items: list[dict], count: int = 2) -> str:
    """'In technology: <headline>. <headline>.' (kept for short answers)"""
    if not items:
        return ""
    lead = f"In {canonical_topic(topic)}: " if canonical_topic(topic) else "Top stories: "
    return lead + " ".join(shorten(h["title"], 120).rstrip(".") + "." for h in items[:count])


def story_lines(story: dict, summary_chars: int = 200, min_outlets: int = 2) -> str:
    """A headline and its short explanation, as one spoken passage. A story several outlets are covering says so."""
    title = shorten(story["title"], 160).rstrip(".!?")
    line = f"{title}."
    summary = shorten(story.get("summary", ""), summary_chars)
    if summary and not summary.lower().startswith(title.lower()[:30]):
        line += f" {summary if summary.endswith(('.', '!', '?', '…')) else summary + '.'}"
    if len(story.get("also") or []) + 1 >= min_outlets:
        outlets = story["also"][:3]
        line += f" Also covered by {', '.join(outlets[:-1]) + ' and ' + outlets[-1] if len(outlets) > 1 else outlets[0]}."
    return line


def clip_spoken(text: str, limit: int = 280) -> str:
    """Text to be read aloud, at most about `limit` characters, ending like a sentence (never "...").
    Whole sentences if they fit; otherwise the first sentence cut at its last comma, semicolon or dash."""
    text = shorten(text, limit)
    if not text.endswith("…"):
        return text
    body = text[:-1]
    for mark in ("; ", ", ", " - ", " — ", ": "):
        cut = body.rfind(mark)
        if cut > limit * 0.4:
            return body[:cut].rstrip(" ,;:-—") + "."
    return body.rstrip(" ,;:-—") + "."


def gist(story: dict, summary_chars: int = 0) -> str:
    """A story as a SHORT spoken line: its headline and, if asked for, the first whole sentence(s) of its summary
    (never a sentence cut off halfway). A story three or more outlets are running says so. The screen carries the rest."""
    title = clip_spoken(story["title"], 130).rstrip(".!?")
    line = f"{title}."
    if summary_chars:
        summary = shorten(story.get("summary", ""), summary_chars)
        if summary and not summary.endswith("…") and not summary.lower().startswith(title.lower()[:30]):
            line += f" {summary if summary.endswith(('.', '!', '?')) else summary + '.'}"
    outlets = len(story.get("also") or []) + 1
    if outlets >= 3:
        line += f" {outlets} outlets are covering it."
    return line


def proper_name(subject: str, stories: list[dict]) -> str:
    """How a subject is usually written in the news ("ibm" -> "IBM", "microsoft outage" -> "Microsoft outage")."""
    for story in stories:
        hit = re.search(rf"\b{re.escape(subject)}\b", story["title"], re.I)
        if hit:
            found = hit.group(0)
            return found if found != found.lower() else subject
    return subject.upper() if len(subject) <= 4 and subject.isalpha() and not re.search(r"[aeiou]{2}", subject) else subject.title()


# ------------------------------------------------------------------ one subject, in depth
def related(subject: str, count: int = 8, fetch=fetch_text, now: datetime | None = None,
            feeds: dict | None = None) -> list[dict]:
    """Recent stories about a subject: matches in the publishers' feeds first (they have summaries), then Google News."""
    now = now or datetime.now(timezone.utc)
    words = [w for w in re.findall(r"[a-z0-9]+", subject.lower()) if w not in _STOP]
    pool: list[dict] = []
    feeds = feeds or DEFAULT_FEEDS
    urls = _dedupe_sources([f for fs in feeds.values() for f in fs])
    sources = urls + [("Google News", search_url(subject))]
    with ThreadPoolExecutor(max_workers=10) as workers:
        parts = list(workers.map(lambda f: _load(f, fetch, now), sources))
    for source, part in zip(sources, parts):
        for story in part:
            text = f"{story['title']} {story['summary']}".lower()
            if source[0] == "Google News" or (words and all(re.search(rf"\b{re.escape(w)}", text) for w in words[:3])):
                pool.append(story)         # (Google's results are already about the subject)
    fresh = [s for s in pool if s["hours"] <= 72] or pool
    return _finish(fresh, subject, count, 72)
