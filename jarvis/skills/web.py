"""Searching websites: which sites JARVIS knows, and the address to open for a search.

The sites live in config/sites.yaml, so adding one is a few lines there, not code.
"""
import re
import urllib.parse
from urllib.parse import quote_plus

from ..settings import load_yaml

_cache: dict = {}
_PERSON_WORDS = re.compile(r"\s+(?:person|people|profile|profiles|account)$")


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", text.lower().replace("'", ""))).strip()


def _load() -> tuple[dict, dict]:
    """(sites, spoken-name -> site key)"""
    if "sites" not in _cache:
        sites = (load_yaml("sites") or {}).get("sites", {})
        names: dict[str, str] = {}
        for key, info in sites.items():
            names[norm(key)] = key
            for alias in info.get("aliases", []):
                names[norm(alias)] = key
            names[norm(info.get("name", key))] = key
        _cache["sites"] = (sites, names)
    return _cache["sites"]


def reload():
    _cache.clear()


def find_site(spoken: str) -> str | None:
    """'you tube' -> 'youtube'. None if JARVIS doesn't know that site."""
    q = norm(spoken)
    q = re.sub(r"\s+(?:dot com|dot in|website|site|app)$", "", q)
    q = re.sub(r"^(?:the|my)\s+", "", q)
    return _load()[1].get(q)


def site_name(key: str) -> str:
    """The proper way to say and write the site's name: 'youtube' -> 'YouTube'."""
    return _load()[0].get(key, {}).get("name", key.title())


def can_search(key: str) -> bool:
    return "search" in _load()[0].get(key, {})


def app_name(key: str) -> str | None:
    """The desktop app that can search this site by itself (Spotify), if the config names one."""
    return _load()[0].get(key, {}).get("app")


def app_search_uri(key: str, query: str) -> str | None:
    """A link that makes the DESKTOP app run the search, e.g. spotify:search:billie%20eilish."""
    template = _load()[0].get(key, {}).get("app_search")
    query = query.strip(" .,!?")
    return template.format(q=urllib.parse.quote(query)) if template and query else None


def search_url(key: str, query: str) -> str | None:
    """The address that shows search results, or the site's home page if it can't search."""
    info = _load()[0].get(key)
    if not info:
        return None
    query = query.strip(" .,!?")
    if key == "linkedin" and "people" in info and _PERSON_WORDS.search(query):
        # "open LinkedIn and search Satya Nadella person" -> people search for the name
        return info["people"].format(q=quote_plus(_PERSON_WORDS.sub("", query).strip()))
    if "search" in info and query:
        return info["search"].format(q=quote_plus(query))
    return info.get("home")
