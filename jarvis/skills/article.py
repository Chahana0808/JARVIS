"""Reading a news article's opening paragraphs, so JARVIS can explain a story in more than a headline.

* resolve_link  turns a Google News address (news.google.com/rss/articles/...) into the publisher's own address
                (an unofficial method: it can stop working, and then the story is simply explained from its
                headline and summary instead)
* read          fetches a page and returns {"description", "paragraphs"} (meta description + first paragraphs)
Only the article's address is requested, from the publisher itself. Nothing about you is sent.
"""
import html
import json
import re
import urllib.parse
import urllib.request
from html.parser import HTMLParser

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
MAX_BYTES = 1_500_000
_BOILERPLATE = re.compile(r"cookie|subscribe|sign in|log in|newsletter|all rights reserved|advertisement|follow us|"
                          r"click here|download the app|read more:|also read|read also|copyright", re.I)


def fetch_page(url: str, data: bytes | None = None, headers: dict | None = None, timeout: float = 6.0) -> str:
    request = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9",
                                                              **(headers or {})})
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        return reply.read(MAX_BYTES).decode("utf-8", "replace")


def resolve_link(url: str, fetch=fetch_page) -> str | None:
    """The publisher's address for a Google News link; a normal address is returned as it is."""
    if "news.google.com/" not in url:
        return url
    try:
        page = fetch(url)
        sig = re.search(r'data-n-a-sg="([^"]+)"', page)
        stamp = re.search(r'data-n-a-ts="([^"]+)"', page)
        ident = re.search(r'data-n-a-id="([^"]+)"', page)
        if not (sig and stamp and ident):
            return None
        inner = ('["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],"X","X",1,'
                 f'[1,1,1],1,1,null,0,0,null,0],"{ident.group(1)}",{stamp.group(1)},"{sig.group(1)}"]')
        body = "f.req=" + urllib.parse.quote(json.dumps([[["Fbv4je", inner, None, "generic"]]]))
        reply = fetch("https://news.google.com/_/DotsSplashUi/data/batchexecute", data=body.encode("utf-8"),
                      headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
        found = re.search(r'garturlres\\",\\"(https?://[^\\"]+)', reply)
        return found.group(1) if found else None
    except (OSError, ValueError):
        return None


class _Reader(HTMLParser):
    """Collects the page's meta description and its paragraphs (preferring those inside <article>)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.paragraphs: list[tuple[bool, str]] = []      # (inside an <article>, text)
        self._p: list[str] | None = None
        self._depth_article = 0
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key in ("og:description", "description", "twitter:description") and a.get("content"):
                self.meta.setdefault(key, a["content"])
        elif tag == "article":
            self._depth_article += 1
        elif tag in ("script", "style", "noscript", "nav", "footer", "aside", "form", "header"):
            self._skip += 1
        elif tag == "p" and not self._skip:
            self._p = []

    def handle_endtag(self, tag):
        if tag == "article":
            self._depth_article = max(0, self._depth_article - 1)
        elif tag in ("script", "style", "noscript", "nav", "footer", "aside", "form", "header"):
            self._skip = max(0, self._skip - 1)
        elif tag == "p" and self._p is not None:
            text = re.sub(r"\s+", " ", "".join(self._p)).strip()
            if text:
                self.paragraphs.append((self._depth_article > 0, text))
            self._p = None

    def handle_data(self, data):
        if self._p is not None:
            self._p.append(data)


def extract(page: str, max_paragraphs: int = 5) -> dict:
    """{'description': str, 'paragraphs': [str, ...]} from an article page's HTML."""
    reader = _Reader()
    try:
        reader.feed(page)
    except Exception:                                  # a broken page is not worth a crash
        pass
    description = html.unescape(reader.meta.get("og:description") or reader.meta.get("description")
                                or reader.meta.get("twitter:description") or "").strip()
    inside = [t for flag, t in reader.paragraphs if flag]
    pool = inside if len(inside) >= 2 else [t for _, t in reader.paragraphs]
    good = [t for t in pool if len(t) >= 70 and not _BOILERPLATE.search(t)]
    return {"description": description, "paragraphs": good[:max_paragraphs]}


def read(url: str, fetch=fetch_page) -> dict:
    """Open an article (Google News links are resolved first) and return its description and paragraphs.
    An empty result means it couldn't be read; callers fall back to the headline and summary."""
    try:
        real = resolve_link(url, fetch)
        if not real:
            return {"description": "", "paragraphs": [], "url": ""}
        return {**extract(fetch(real)), "url": real}
    except (OSError, ValueError):
        return {"description": "", "paragraphs": [], "url": ""}
