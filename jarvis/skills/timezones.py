"""The time in other places ("what time is it in London / the US / Tokyo").

Windows ships without a time-zone database, and installing one just for this is
unnecessary, so this file holds a small table of well-known places and their rules for
summer time (daylight saving). A place that isn't listed returns None, and JARVIS then
falls back to a web search for it.
"""
import re
from datetime import datetime, timedelta, timezone


def _nth_sunday(year: int, month: int, n: int) -> datetime:
    """The n-th Sunday of a month (n=1,2,...) or the last one (n=-1), at 00:00 UTC."""
    if n > 0:
        first = datetime(year, month, 1, tzinfo=timezone.utc)
        return first + timedelta(days=(6 - first.weekday()) % 7, weeks=n - 1)
    following = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=timezone.utc)
    last_day = following - timedelta(days=1)
    return last_day - timedelta(days=(last_day.weekday() + 1) % 7)


def _summer(rule: str | None, utc: datetime, std_min: int) -> bool:
    y = utc.year
    at = lambda sunday, hour, shift=0: sunday.replace(hour=hour) - timedelta(minutes=std_min + shift)  # noqa: E731
    if rule == "us":        # 2nd Sunday of March to 1st Sunday of November, changing at 2 AM local
        return at(_nth_sunday(y, 3, 2), 2) <= utc < at(_nth_sunday(y, 11, 1), 2, 60)
    if rule == "eu":        # last Sunday of March to last Sunday of October, at 01:00 UTC
        return _nth_sunday(y, 3, -1).replace(hour=1) <= utc < _nth_sunday(y, 10, -1).replace(hour=1)
    if rule == "au":        # southern hemisphere: 1st Sunday of October to 1st Sunday of April
        return utc >= at(_nth_sunday(y, 10, 1), 2) or utc < at(_nth_sunday(y, 4, 1), 2)
    if rule == "nz":        # last Sunday of September to 1st Sunday of April
        return utc >= at(_nth_sunday(y, 9, -1), 2) or utc < at(_nth_sunday(y, 4, 1), 2)
    return False


# (names people say, standard offset from UTC in minutes, summer-time rule)
_ZONES = [
    (("new york", "nyc", "eastern", "east coast", "boston", "washington", "miami", "atlanta", "florida",
      "new jersey", "philadelphia", "toronto", "ottawa", "montreal"), -300, "us"),
    (("chicago", "central", "texas", "dallas", "houston", "austin", "illinois"), -360, "us"),
    (("denver", "mountain", "utah", "colorado"), -420, "us"),
    (("phoenix", "arizona"), -420, None),
    (("los angeles", "la", "california", "san francisco", "seattle", "pacific", "west coast", "las vegas",
      "vancouver", "san diego", "silicon valley"), -480, "us"),
    (("hawaii", "honolulu"), -600, None),
    (("alaska", "anchorage"), -540, "us"),
    (("mexico city", "mexico"), -360, None),
    (("london", "uk", "england", "britain", "great britain", "united kingdom", "scotland", "wales",
      "edinburgh", "manchester", "dublin", "ireland", "lisbon", "portugal"), 0, "eu"),
    (("paris", "france", "berlin", "germany", "madrid", "spain", "rome", "italy", "amsterdam", "netherlands",
      "brussels", "belgium", "vienna", "austria", "zurich", "switzerland", "stockholm", "sweden", "oslo",
      "norway", "copenhagen", "denmark", "warsaw", "poland", "prague", "budapest"), 60, "eu"),
    (("athens", "greece", "helsinki", "finland", "kyiv", "kiev", "ukraine"), 120, "eu"),
    (("istanbul", "turkey", "moscow", "russia", "riyadh", "saudi arabia", "saudi", "doha", "qatar",
      "nairobi", "kenya"), 180, None),
    (("dubai", "uae", "united arab emirates", "abu dhabi", "emirates"), 240, None),
    (("karachi", "lahore", "pakistan", "islamabad"), 300, None),
    (("india", "mumbai", "delhi", "new delhi", "kolkata", "calcutta", "chennai", "bangalore", "bengaluru",
      "hyderabad", "ahmedabad", "vadodara", "baroda", "surat", "pune", "jaipur", "gujarat", "maharashtra",
      "goa", "kerala", "sri lanka", "colombo"), 330, None),
    (("kathmandu", "nepal"), 345, None),
    (("dhaka", "bangladesh"), 360, None),
    (("bangkok", "thailand", "jakarta", "indonesia", "hanoi", "vietnam"), 420, None),
    (("singapore", "malaysia", "kuala lumpur", "china", "beijing", "shanghai", "hong kong", "taiwan", "manila",
      "philippines", "perth"), 480, None),
    (("tokyo", "japan", "seoul", "korea", "south korea"), 540, None),
    (("adelaide",), 570, "au"),
    (("sydney", "melbourne", "canberra", "australia"), 600, "au"),
    (("brisbane", "queensland"), 600, None),
    (("auckland", "new zealand", "wellington"), 720, "nz"),
    (("lagos", "nigeria"), 60, None),
    (("johannesburg", "south africa", "cape town"), 120, None),
    (("sao paulo", "brazil", "rio", "buenos aires", "argentina"), -180, None),
    (("bogota", "colombia", "lima", "peru"), -300, None),
]
# "the US" spans several zones: these three give a fair picture.
_US_WORDS = {"us", "usa", "america", "united states", "the states", "states"}
_US_CITIES = ("New York", "Chicago", "Los Angeles")


def _norm(place: str) -> str:
    place = place.lower().replace(".", " ")
    place = re.sub(r"[^a-z ]", " ", place)
    place = re.sub(r"^(?:the|in|at)\s+", "", re.sub(r"\s+", " ", place).strip())
    return {"u s": "us", "u s a": "usa"}.get(place, place)


def _display(place: str) -> str:
    place = place.strip()
    return place.upper() if len(place) <= 3 else place.title()


def _lookup(name: str):
    for names, std_min, rule in _ZONES:
        if name in names:
            return std_min, rule
    return None


def local_time(std_min: int, rule: str | None, utc: datetime) -> datetime:
    """The wall-clock time (a plain datetime) for a zone, including summer time."""
    offset = std_min + (60 if _summer(rule, utc, std_min) else 0)
    return (utc + timedelta(minutes=offset)).replace(tzinfo=None)


def place_times(place: str, utc_now: datetime | None = None):
    """[(name, local datetime), ...] for a place, or None if JARVIS doesn't know it.
    "the US" gives three cities because the country has several time zones."""
    utc = utc_now or datetime.now(timezone.utc)
    name = _norm(place)
    if name in _US_WORDS:
        return [(city, local_time(*_lookup(city.lower()), utc)) for city in _US_CITIES]
    found = _lookup(name)
    if found is None:
        return None
    return [(_display(name), local_time(*found, utc))]
