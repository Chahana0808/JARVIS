"""A little background reading for a message that has to be written from a general subject ("how AI is changing today's world").

Only the bare subject is ever used, and only after the privacy check has passed for it (see jarvis/cloud.py): Wikipedia gives the
settled facts, Google News headlines give what is recent. Both are free and need no key. Everything is best-effort: a slow or failed
lookup just means the writer works from what it knows (and is told not to state recent dates or events as facts).
"""
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

_CURRENT = re.compile(r"\b(?:today|now|current(?:ly)?|latest|recent(?:ly)?|this (?:year|week|month)|upcoming|next|new|news|202\d|2030|"
                      r"trend(?:s|ing)?|nowadays|these days|at the moment|changing)\b", re.I)
_FILLER = re.compile(r"\b(?:today'?s|todays|a good amount of|a lot of|lots of|some|detailed|information|info|details|about|on|the|a|an)\b", re.I)
TIMEOUT = 4.0


def query_for(topic: str) -> str:
    """The subject as a short search phrase."""
    words = re.sub(r"[^\w\s'-]", " ", _FILLER.sub(" ", topic)).split()
    return " ".join(words[:8]) or topic[:60]


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (assistant; reading background facts)"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read(400_000)


def wikipedia(query: str) -> str:
    url = ("https://en.wikipedia.org/w/api.php?action=query&format=json&generator=search&gsrlimit=2&prop=extracts&exintro=1"
           "&explaintext=1&exchars=800&gsrsearch=" + urllib.parse.quote(query))
    pages = (json.loads(_get(url)).get("query") or {}).get("pages") or {}
    ordered = sorted(pages.values(), key=lambda page: page.get("index", 99))
    return "\n".join(f"- {page['title']}: {' '.join(page.get('extract', '').split())}" for page in ordered if page.get("extract"))[:1500]


def headlines(query: str) -> str:
    url = "https://news.google.com/rss/search?hl=en-IN&gl=IN&ceid=IN:en&q=" + urllib.parse.quote(query + " when:30d")
    root = ET.fromstring(_get(url))
    items = []
    for item in root.iter("item"):
        title = re.sub(r"\s+-\s+[^-]+$", "", (item.findtext("title") or "").strip())
        date = " ".join((item.findtext("pubDate") or "").split()[:4])
        if title:
            items.append(f"- {title} ({date})")
        if len(items) >= 6:
            break
    return "\n".join(items)


def gather(topic: str) -> str:
    """Background facts for a subject: "" if nothing could be found in a few seconds."""
    query = query_for(topic)
    jobs = [("Background (encyclopedia)", wikipedia)]
    if _CURRENT.search(topic):
        jobs.append(("Recent headlines (latest first)", headlines))
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = [(label, pool.submit(job, query)) for label, job in jobs]
        parts = []
        for label, future in futures:
            try:
                text = future.result(timeout=TIMEOUT + 1)
            except Exception:
                continue
            if text.strip():
                parts.append(f"{label}:\n{text.strip()}")
    return "\n\n".join(parts)
