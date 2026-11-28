"""Her calendars, merged into one (Phase 7): university deadlines, personal birthdays and reminders, festivals and holidays.

Each calendar is read (never changed) from its private iCal address, the "Secret address in iCal format" that Google Calendar gives
in each calendar's settings (Settings -> the calendar -> Integrate calendar). The addresses live in config/local_calendar.yaml,
which is never committed; the downloaded copies are kept in cache/calendar/ (also never committed) and refreshed every 15 minutes.
Nothing here is sent to the online brain: the answers are put together on this laptop.

Read: one event (title, start, end, all-day or not, which calendar) per occurrence, with repeating events (weekly classes, yearly
birthdays) worked out over the asked period, and each event sorted into a kind: deadline, exam, meeting, class, appointment,
birthday, festival, holiday, task or other.
"""
import hashlib
import re
import time
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from ..settings import CACHE, CONFIG, load_yaml

CACHE_DIR = CACHE / "calendar"
REFRESH_S = 15 * 60


@dataclass
class Event:
    title: str
    start: datetime                 # local time (an all-day event starts at midnight)
    end: datetime
    all_day: bool
    calendar: str
    location: str = ""
    kind: str = "other"

    @property
    def day(self) -> date:
        return self.start.date()

    def covers(self, d: date) -> bool:
        """Does this event fall on day d (an all-day event of several days covers each of them)?"""
        last = (self.end - timedelta(seconds=1)).date() if self.end > self.start else self.start.date()
        return self.start.date() <= d <= last


# ------------------------------------------------------------------ sorting events into kinds
FESTIVALS = re.compile(r"\b(?:diwali|deepavali|holi|christmas|eid|ramadan|ramzan|navratri|navaratri|dussehra|dasara|durga puja|ganesh|"
                       r"raksha bandhan|rakhi|janmashtami|pongal|lohri|onam|guru nanak|gurpurab|makar sankranti|sankranti|uttarayan|"
                       r"good friday|easter|new year|bhai dooj|karva chauth|chhath|baisakhi|vaisakhi|ugadi|gudi padwa|mahashivratri|"
                       r"maha shivaratri|ram navami|hanuman jayanti|buddha purnima|mahavir jayanti|muharram|bakrid|parsi new year|"
                       r"hanukkah|thanksgiving|halloween|valentine|dhanteras|govardhan|vasant panchami|basant panchami|teej|"
                       r"paryushan|samvatsari|kali puja|bihu|navroz|nowruz)\b", re.I)
_KINDS = [
    ("birthday", re.compile(r"\b(?:birthday|b'?day|bday|anniversary)\b", re.I)),
    ("exam", re.compile(r"\b(?:exam|examination|quiz|test|viva|mid ?sem|end ?sem|midterm|final|practical exam)\b", re.I)),
    ("deadline", re.compile(r"\b(?:due|deadline|submission|submit|assignment|homework|project|report|last date|apply by)\b", re.I)),
    ("appointment", re.compile(r"\b(?:doctor|dr\.?|dentist|clinic|hospital|appointment|appt|check ?up|physio|therapy|salon|visit)\b", re.I)),
    ("class", re.compile(r"\b(?:class|lecture|lab|tutorial|seminar|workshop|course|lesson|practical)\b", re.I)),
    ("meeting", re.compile(r"\b(?:meeting|meet|call|sync|stand[- ]?up|interview|review|discussion|1:1|one on one|catch ?up)\b", re.I)),
    ("holiday", re.compile(r"\b(?:holiday|vacation|day off|leave|break|closed|jayanti|independence day|republic day|gandhi)\b", re.I)),
    ("task", re.compile(r"\b(?:reminder|remind|todo|to do|task|pay|buy|renew|book|pick up|collect|return)\b", re.I)),
]


def kind_of(title: str, calendar: str = "") -> str:
    if FESTIVALS.search(title):
        return "festival"
    for kind, pattern in _KINDS:
        if pattern.search(title):
            return kind
    if re.search(r"holiday|festival", calendar, re.I):              # an entry in a holidays calendar
        return "holiday"
    return "other"


# ------------------------------------------------------------------ reading iCal (.ics) text
def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        elif raw:
            lines.append(raw)
    return lines


def _prop(line: str) -> tuple[str, dict, str]:
    head, _, value = line.partition(":")
    name, *params = head.split(";")
    return name.upper(), {k.upper(): v for k, _, v in (p.partition("=") for p in params)}, value


def _text(value: str) -> str:
    return value.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\").strip()


def _offset(value: str) -> timedelta:
    sign = -1 if value.startswith("-") else 1
    v = value.lstrip("+-")
    return sign * timedelta(hours=int(v[:2]), minutes=int(v[2:4] or 0))


def _when(value: str, params: dict, zones: dict) -> tuple[datetime, bool]:
    """(local naive datetime, all-day?) from an iCal date or date-time."""
    value = value.strip()
    if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", value):
        return datetime.strptime(value[:8], "%Y%m%d"), True
    moment = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        return moment.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None), False
    tzid = params.get("TZID")
    if tzid and tzid in zones:
        return moment.replace(tzinfo=timezone(zones[tzid])).astimezone().replace(tzinfo=None), False
    return moment, False                                             # floating time: as written


def parse_ics(text: str, calendar: str) -> list[dict]:
    """The raw events of one calendar (repeating ones not yet expanded)."""
    zones, events, current, zone, block = {}, [], None, None, []
    for line in _unfold(text):
        name, params, value = _prop(line)
        if name == "BEGIN" and value == "VTIMEZONE":
            zone, block = {}, []
        elif name == "BEGIN" and value in ("STANDARD", "DAYLIGHT") and zone is not None:
            block.append(value)
        elif zone is not None and name == "TZID":
            zone["id"] = value
        elif zone is not None and name == "TZOFFSETTO" and (block[-1:] == ["STANDARD"] or "offset" not in zone):
            zone["offset"] = _offset(value)
        elif name == "END" and value == "VTIMEZONE":
            if zone and "id" in zone and "offset" in zone:
                zones[zone["id"]] = zone["offset"]
            zone = None
        elif name == "BEGIN" and value == "VEVENT":
            current = {"calendar": calendar, "exdates": [], "title": "(no title)"}
        elif current is not None:
            if name == "END" and value == "VEVENT":
                if current.get("status") != "CANCELLED" and "start" in current:
                    events.append(current)
                current = None
            elif name == "SUMMARY":
                current["title"] = _text(value) or "(no title)"
            elif name == "LOCATION":
                current["location"] = _text(value)
            elif name in ("DTSTART", "DTEND"):
                current["start" if name == "DTSTART" else "end"], current["all_day" if name == "DTSTART" else "_"] = _when(value, params, zones)
            elif name == "DURATION":
                m = re.fullmatch(r"P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value)
                if m:
                    w, d, h, mi, s = (int(x or 0) for x in m.groups())
                    current["duration"] = timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)
            elif name == "RRULE":
                current["rrule"] = dict(part.split("=", 1) for part in value.split(";") if "=" in part)
            elif name == "EXDATE":
                current["exdates"] += [_when(v, params, zones)[0] for v in value.split(",") if v]
            elif name == "RECURRENCE-ID":
                current["recurrence_id"] = _when(value, params, zones)[0]
            elif name == "UID":
                current["uid"] = value
            elif name == "STATUS":
                current["status"] = value.upper()
    return events


# ------------------------------------------------------------------ repeating events
_DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def _add_months(d: datetime, months: int) -> datetime | None:
    y, m = divmod(d.month - 1 + months, 12)
    try:
        return d.replace(year=d.year + y, month=m + 1)
    except ValueError:                                               # the 31st in a short month, 29 February
        return None


def _nth_weekday(year: int, month: int, weekday: int, n: int, at: datetime) -> datetime | None:
    first = date(year, month, 1)
    days = [first + timedelta(days=i) for i in range(31) if (first + timedelta(days=i)).month == month and (first + timedelta(days=i)).weekday() == weekday]
    if not days or abs(n) > len(days):
        return None
    d = days[n - 1] if n > 0 else days[n]
    return at.replace(year=d.year, month=d.month, day=d.day)


def occurrences(start: datetime, rule: dict, until_window: datetime) -> list[datetime]:
    """The start times of a repeating event, from its first one up to the end of the window (and its own UNTIL / COUNT)."""
    freq = rule.get("FREQ", "").upper()
    interval = max(1, int(rule.get("INTERVAL", 1) or 1))
    count = int(rule["COUNT"]) if rule.get("COUNT", "").isdigit() else None
    until = None
    if rule.get("UNTIL"):
        until = _when(rule["UNTIL"], {}, {})[0]
        if len(rule["UNTIL"]) == 8:
            until += timedelta(days=1) - timedelta(seconds=1)
    limit = min(until_window, until) if until else until_window
    byday = [d for d in rule.get("BYDAY", "").split(",") if d]
    out: list[datetime] = []

    def keep(t):
        if t >= start and t <= limit and (count is None or len(out) < count):
            out.append(t)

    step = 0
    while step < 5000 and (count is None or len(out) < count):
        if freq == "DAILY":
            t = start + timedelta(days=step * interval)
            if t > limit:
                break
            keep(t)
        elif freq == "WEEKLY":
            week = start - timedelta(days=start.weekday()) + timedelta(weeks=step * interval)
            if week > limit:
                break
            days = sorted(_DAYS[d[-2:]] for d in byday) if byday else [start.weekday()]
            for wd in days:
                keep(week.replace(hour=start.hour, minute=start.minute, second=start.second) + timedelta(days=wd))
        elif freq == "MONTHLY":
            base = _add_months(start.replace(day=1), step * interval)
            if base is None or base > limit:
                break
            if byday and re.fullmatch(r"-?\d[A-Z]{2}", byday[0]):
                t = _nth_weekday(base.year, base.month, _DAYS[byday[0][-2:]], int(byday[0][:-2]), start)
            elif rule.get("BYMONTHDAY"):
                try:
                    t = base.replace(day=int(rule["BYMONTHDAY"]))
                except ValueError:
                    t = None
            else:
                t = _add_months(start, step * interval)
            if t is not None:
                keep(t)
        elif freq == "YEARLY":
            try:
                t = start.replace(year=start.year + step * interval)
            except ValueError:                                       # born on 29 February
                t = None
            if t is not None and t > limit:
                break
            if t is not None:
                keep(t)
        else:
            keep(start)
            break
        step += 1
    return out


def expand(raw: list[dict], window_start: datetime, window_end: datetime) -> list[Event]:
    """Every occurrence of every event that touches the window, with moved occurrences (RECURRENCE-ID) replacing their originals."""
    moved = {(e.get("uid"), e["recurrence_id"]) for e in raw if e.get("recurrence_id")}
    events: list[Event] = []
    for e in raw:
        start, all_day = e["start"], e.get("all_day", False)
        length = (e["end"] - start) if e.get("end") else e.get("duration", timedelta(days=1) if all_day else timedelta(hours=1))
        if length <= timedelta(0):
            length = timedelta(days=1) if all_day else timedelta(minutes=30)
        starts = occurrences(start, e["rrule"], window_end) if e.get("rrule") and not e.get("recurrence_id") else [start]
        skip = set(e.get("exdates", []))
        for s in starts:
            if s in skip or (not e.get("recurrence_id") and e.get("rrule") and (e.get("uid"), s) in moved):
                continue
            if s + length <= window_start or s >= window_end:
                continue
            events.append(Event(e["title"], s, s + length, all_day, e["calendar"], e.get("location", ""), kind_of(e["title"], e["calendar"])))
    return events


# ------------------------------------------------------------------ her calendars, fetched and merged
class Calendars:
    def __init__(self, data: dict | None = None, fetch=None, clock=None):
        cfg = load_yaml("local_calendar") if data is None else data
        self.sources = [c for c in (cfg.get("calendars") or []) if isinstance(c, dict) and (c.get("url") or c.get("file"))
                        and "PASTE" not in str(c.get("url", "")).upper()]
        self.day_start = int(cfg.get("day_starts", 9))
        self.day_end = int(cfg.get("day_ends", 21))
        self.remind_days = int(cfg.get("remind_days", 5))
        self.fetch = fetch or self._download
        self.clock = clock or datetime.now
        self.problems: list[str] = []
        self._raw: dict[str, tuple[float, list[dict]]] = {}

    @property
    def configured(self) -> bool:
        return bool(self.sources)

    def names(self) -> list[str]:
        return [str(c.get("name") or f"Calendar {i + 1}") for i, c in enumerate(self.sources)]

    @staticmethod
    def _download(source: dict) -> str:
        if source.get("file"):
            return Path(source["file"]).read_text(encoding="utf-8", errors="ignore")
        url = str(source["url"]).replace("webcal://", "https://")
        path = CACHE_DIR / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".ics")
        if path.exists() and time.time() - path.stat().st_mtime < REFRESH_S:
            return path.read_text(encoding="utf-8", errors="ignore")
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (calendar reader)"})
            with urllib.request.urlopen(request, timeout=12) as response:
                text = response.read(20_000_000).decode("utf-8", "ignore")
            if "BEGIN:VCALENDAR" not in text:
                raise ValueError("not a calendar")
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            return text
        except Exception:
            if path.exists():                                     # offline: the last copy is better than nothing
                return path.read_text(encoding="utf-8", errors="ignore")
            raise

    def _events_of(self, source: dict, name: str) -> list[dict]:
        cached = self._raw.get(name)
        if cached and time.time() - cached[0] < 60:
            return cached[1]
        raw = parse_ics(self.fetch(source), name)
        self._raw[name] = (time.time(), raw)
        return raw

    def events(self, start: datetime, end: datetime) -> list[Event]:
        """Every event of every calendar between start and end, merged, in time order (all-day ones first on their day)."""
        self.problems = []
        out: list[Event] = []
        for source, name in zip(self.sources, self.names()):
            try:
                out += expand(self._events_of(source, name), start, end)
            except Exception as exc:
                self.problems.append(f"{name}: {type(exc).__name__}")
        seen, unique = set(), []
        for e in sorted(out, key=lambda e: (e.start.date(), not e.all_day, e.start, e.title.lower())):
            key = (e.title.lower(), e.start, e.all_day)               # the same festival in two calendars is said once
            if key not in seen:
                seen.add(key)
                unique.append(e)
        return unique

    # -------------------------------------------------------------- the questions she asks
    def on_day(self, d: date) -> list[Event]:
        start = datetime.combine(d, datetime.min.time())
        return [e for e in self.events(start, start + timedelta(days=1)) if e.covers(d)]

    def free_slots(self, d: date, events: list[Event]) -> list[tuple[datetime, datetime]]:
        """Free stretches of at least 30 minutes between day_starts and day_ends (all-day items do not block time)."""
        now = self.clock()
        cursor = datetime.combine(d, datetime.min.time()).replace(hour=self.day_start)
        if d == now.date() and now > cursor:
            cursor = now.replace(second=0, microsecond=0)
        finish = datetime.combine(d, datetime.min.time()).replace(hour=self.day_end)
        slots = []
        for e in sorted((e for e in events if not e.all_day), key=lambda e: e.start):
            if e.start > cursor and e.start - cursor >= timedelta(minutes=30):
                slots.append((cursor, min(e.start, finish)))
            cursor = max(cursor, e.end)
            if cursor >= finish:
                break
        if finish - cursor >= timedelta(minutes=30):
            slots.append((cursor, finish))
        return [s for s in slots if s[0] < s[1]]

    def due_soon(self, days: int | None = None, after: date | None = None) -> list[Event]:
        """Deadlines and exams in the next few days (the reminder she asked for)."""
        now = self.clock()
        start = datetime.combine(after or now.date(), datetime.min.time())
        return [e for e in self.events(start, start + timedelta(days=(days or self.remind_days) + 1)) if e.kind in ("deadline", "exam")]


# ------------------------------------------------------------------ saying it
def spoken_time(t: datetime) -> str:
    hour = t.hour % 12 or 12
    suffix = "a.m." if t.hour < 12 else "p.m."
    if t.hour == 12 and t.minute == 0:
        return "noon"
    return f"{hour} {suffix}" if t.minute == 0 else f"{hour}:{t.minute:02d} {suffix}"


def spoken_day(d: date, today: date) -> str:
    delta = (d - today).days
    if delta == 0:
        return "today"
    if delta == 1:
        return "tomorrow"
    if delta == -1:
        return "yesterday"
    if 1 < delta < 7:
        return d.strftime("%A")
    suffix = "th" if 10 <= d.day % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(d.day % 10, "th")
    return f"{d.strftime('%A')} the {d.day}{suffix}" if delta < 28 else f"{d.day}{suffix} {d.strftime('%B')}"


def template(path: Path | None = None) -> Path:
    """Write config/local_calendar.yaml with instructions if it does not exist yet (private: config/local*.yaml is never committed)."""
    target = path or CONFIG / "local_calendar.yaml"
    if not target.exists():
        target.write_text(TEMPLATE, encoding="utf-8")
    return target


TEMPLATE = """# PRIVATE: your calendars. This file is never committed to git (config/local*.yaml is ignored).
#
# For each Google Calendar: open calendar.google.com on the computer -> Settings (gear) -> under "Settings for my calendars" click
# the calendar -> "Integrate calendar" -> copy "Secret address in iCal format" (it ends in basic.ics) and paste it below.
# Do this for your university account's calendar and your personal one. JARVIS only READS them; it never changes anything.
# The secret address is like a password for reading that calendar: keep it here only, never share it.
# (If your university account hides the secret address, ask me: we can use an exported .ics file instead, with  file: C:\\path\\file.ics)

calendars:
  - name: University
    url: PASTE_THE_SECRET_ICAL_ADDRESS_HERE
  - name: Personal
    url: PASTE_THE_SECRET_ICAL_ADDRESS_HERE
  # Optional, for festivals and public holidays (a public calendar, nothing personal):
  - name: Holidays in India
    url: https://calendar.google.com/calendar/ical/en.indian%23holiday%40group.v.calendar.google.com/public/basic.ics

day_starts: 9         # "you're free from ... to ...": your day, from this hour
day_ends: 21          # ...to this hour
remind_days: 5        # when you ask about your calendar, deadlines and exams in the next this-many days are mentioned
"""
