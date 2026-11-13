"""How long a trip takes, and opening directions in Google Maps.

The estimates are rough: straight-line distance from a free place lookup (Open-Meteo; only
the two place names are sent), stretched for real roads and divided by typical speeds. The
real route times are in the Google Maps window JARVIS opens.
"""
import json
import math
import unicodedata
import urllib.parse
import urllib.request

_GEOCODER = "https://geocoding-api.open-meteo.com/v1/search?count=10&language=en&name="
ROAD_FACTOR = 1.25                                   # roads are longer than a straight line
SPEEDS_KMH = {"car": 55, "bike": 15, "walk": 5}      # averages including stops, not motorway speed
FLIGHT_KMH, FLIGHT_EXTRA_H, MIN_FLIGHT_KM = 800, 0.5, 250
MIN_POPULATION = 50_000                              # smaller places are too easily confused with namesakes


def _plain(text: str) -> str:
    """'Goá' -> 'goa' so spelling with or without accents counts as the same name."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c)).strip()


def _lookup(name: str, country: str | None, timeout: float) -> dict | None:
    url = _GEOCODER + urllib.parse.quote(name) + (f"&countryCode={country}" if country else "")
    try:
        with urllib.request.urlopen(url, timeout=timeout) as reply:
            results = json.load(reply).get("results") or []
    except (OSError, ValueError):
        return None
    # Only a place whose NAME matches exactly counts. The service happily returns the nearest
    # sounding town (it offered Genoa for "Goa"); no estimate is better than a wrong one.
    # And only a real city: a village that happens to share a name (a "Goa" in Rajasthan, a
    # "Narnia" in Bangladesh) would give a confidently wrong distance. Maps still opens for those.
    exact = [r for r in results if _plain(r.get("name", "")) == _plain(name)
             and (r.get("population") or 0) >= MIN_POPULATION]
    if not exact:
        return None
    hit = max(exact, key=lambda r: r.get("population") or 0)      # the biggest place with that name
    return {"name": hit["name"], "country": hit.get("country", ""), "lat": hit["latitude"], "lon": hit["longitude"]}


def geocode(name: str, country: str | None = None, timeout: float = 6.0) -> dict | None:
    """{'name': 'Mumbai', 'country': 'India', 'lat': 19.07, 'lon': 72.88}, or None (offline, unknown place).
    With a country code ('IN') that country is tried first, then the whole world."""
    return (_lookup(name, country, timeout) if country else None) or _lookup(name, None, timeout)


def straight_line_km(a: dict, b: dict) -> float:
    """Distance over the earth's surface between two {'lat','lon'} points (haversine)."""
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dp, dl = p2 - p1, math.radians(b["lon"] - a["lon"])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def hours_phrase(hours: float) -> str:
    """0.75 -> '45 minutes', 7.2 -> 'about 7 hours', 1.33 -> '1 hour 20 minutes', 52 -> '2 days 4 hours'."""
    minutes = round(hours * 60)
    if minutes < 60:
        return f"{max(minutes, 1)} minutes"
    if hours < 5:
        h, m = divmod(minutes, 60)
        m = round(m / 5) * 5
        if m == 60:
            h, m = h + 1, 0
        return f"{h} hour{'s' if h != 1 else ''}" + (f" {m} minutes" if m else "")
    if hours < 48:
        return f"{round(hours)} hours"
    days, rest = divmod(round(hours), 24)
    return f"{days} days" + (f" {rest} hours" if rest else "")


def estimate(origin: dict, destination: dict) -> dict:
    """{'km': 432, 'car': 9.0, 'bike': 35.9, 'walk': 107.6, 'flight': 1.4 or None}"""
    km = straight_line_km(origin, destination)
    road = km * ROAD_FACTOR
    out = {"km": round(km), **{mode: road / speed for mode, speed in SPEEDS_KMH.items()}}
    out["flight"] = km / FLIGHT_KMH + FLIGHT_EXTRA_H if km >= MIN_FLIGHT_KM else None
    return out


def describe(est: dict) -> str:
    """'about 9 hours by car, 1 hour 25 minutes by plane, about 36 hours by bike or 4 days on foot'"""
    parts = [f"{hours_phrase(est['car'])} by car"]
    if est.get("flight"):
        parts.append(f"{hours_phrase(est['flight'])} by plane")
    parts += [f"{hours_phrase(est['bike'])} by bike", f"{hours_phrase(est['walk'])} on foot"]
    return ", ".join(parts[:-1]) + " or " + parts[-1]


def trip(origin_name: str, destination_name: str, lookup=geocode) -> dict | None:
    """Estimates for a trip between two named places, or None if either can't be found."""
    a, b = lookup(origin_name), lookup(destination_name)
    if not a or not b:
        return None
    return {"origin": a["name"], "destination": b["name"], **estimate(a, b)}


def maps_url(origin: str | None, destination: str, mode: str | None = None) -> str:
    """A Google Maps directions page. Without an origin, Maps starts from where you are."""
    params = {"api": "1", "destination": destination, "travelmode": mode or "driving"}
    if origin:
        params["origin"] = origin
    return "https://www.google.com/maps/dir/?" + urllib.parse.urlencode(params)


def flights_url(origin: str | None, destination: str) -> str:
    question = f"Flights to {destination}" + (f" from {origin}" if origin else "")
    return "https://www.google.com/travel/flights?q=" + urllib.parse.quote(question)
