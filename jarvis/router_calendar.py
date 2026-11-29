"""Understanding calendar questions in many wordings (Phase 7).

    calendar   args: mode  day      "tell me about my day", "what do I have today", "what's on my calendar tomorrow"
                           range    "what's on my calendar this week", "my schedule for next week", "what's planned for December"
                           describe "describe / analyse / summarise my calendar", "how busy am I this week", "tell me my days"
                           kind     "when do I have a holiday next week", "festivals this month", "any deadlines in the next 5 days",
                                    "whose birthday is this month", "what's due this week", "any exams coming up"
                           free     "am I free tomorrow afternoon", "when am I free today"
                     when: today | tomorrow | yesterday | week | next_week | month | next_month | days:N | weekday:N | month:N
                     kinds: [festival, holiday, deadline, exam, birthday, meeting, class, appointment, task]
"""
import re
from datetime import date, datetime, timedelta

from .router import Command

_CAL = r"(?:calendar|calender|schedule|agenda|diary|plans?|planner|timetable)"
_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fourteen": 14,
        "fifteen": 15, "twenty": 20, "thirty": 30, "a couple of": 2, "a few": 3}

_KIND_WORDS = [
    ("festival", r"festivals?|celebrations?|festive days?"),
    ("holiday", r"holidays?|days? off|vacations?|breaks?|leaves?|off days?"),
    ("deadline", r"deadlines?|submissions?|assignments?|due dates?|things due|what'?s due|anything due|homework|projects? due"),
    ("exam", r"exams?|tests?|quiz(?:zes)?|vivas?|examinations?"),
    ("birthday", r"birthdays?|anniversar(?:y|ies)"),
    ("meeting", r"meetings?|calls?"),
    ("class", r"classes|lectures?|labs?"),
    ("appointment", r"appointments?|doctor|visits?"),
    ("task", r"tasks?|reminders?|to ?dos?"),
]


def when_of(t: str) -> str | None:
    """The period a sentence talks about (None = not said)."""
    if re.search(r"\b(?:today|tonight|this (?:morning|afternoon|evening)|right now|for the day)\b", t):
        return "today"
    if re.search(r"\b(?:tomorrow|tmrw|tomorrows?)\b", t):
        return "tomorrow"
    if re.search(r"\byesterday\b", t):
        return "yesterday"
    if re.search(r"\b(?:next|coming|upcoming) (?:week|seven days)\b|\bnext 7 days\b", t):
        return "next_week" if re.search(r"\bnext week\b", t) else "days:7"
    if re.search(r"\b(?:this|the|current|rest of the) week\b|\bweek ahead\b", t):
        return "week"
    if re.search(r"\bnext month\b", t):
        return "next_month"
    if re.search(r"\b(?:this|the|current|rest of the) month\b", t):
        return "month"
    if m := re.search(r"\b(?:next|coming|upcoming|in the next|within(?: the next)?|over the next)\s+(\d+|" + "|".join(_NUM) + r")\s+days?\b", t):
        n = m.group(1)
        return f"days:{int(n) if n.isdigit() else _NUM[n]}"
    if m := re.search(r"\b(?:in|for|during|of)\s+(" + "|".join(_MONTHS) + r")\b", t) or re.search(r"\b(" + "|".join(_MONTHS) + r")\b", t):
        return f"month:{_MONTHS.index(m.group(1)) + 1}"
    if m := re.search(r"\b(?:on |this |next |coming )?(" + "|".join(_WEEKDAYS) + r")\b", t):
        return f"weekday:{_WEEKDAYS.index(m.group(1))}"
    if re.search(r"\b(?:coming up|upcoming|soon|anytime soon|ahead)\b", t):
        return "days:14"
    return None


def kinds_of(t: str) -> list[str]:
    return [kind for kind, words in _KIND_WORDS if re.search(rf"\b(?:{words})\b", t)]


def period(when: str | None, today: date, default: str = "today") -> tuple[date, date, str]:
    """(first day, day after the last, how to say it)."""
    when = when or default
    if when == "today":
        return today, today + timedelta(days=1), "today"
    if when == "tomorrow":
        return today + timedelta(days=1), today + timedelta(days=2), "tomorrow"
    if when == "yesterday":
        return today - timedelta(days=1), today, "yesterday"
    if when == "week":
        end = today + timedelta(days=7 - today.weekday())
        return today, end, "this week"
    if when == "next_week":
        start = today + timedelta(days=7 - today.weekday())
        return start, start + timedelta(days=7), "next week"
    if when == "month":
        nxt = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
        return today, nxt, "this month"
    if when == "next_month":
        start = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
        return start, (start + timedelta(days=32)).replace(day=1), "next month"
    if when.startswith("days:"):
        n = max(1, int(when[5:]))
        return today, today + timedelta(days=n + 1), f"in the next {n} days"
    if when.startswith("weekday:"):
        ahead = (int(when[8:]) - today.weekday()) % 7
        d = today + timedelta(days=ahead)
        return d, d + timedelta(days=1), "today" if ahead == 0 else ("tomorrow" if ahead == 1 else f"on {d.strftime('%A')}")
    if when.startswith("month:"):
        m = int(when[6:])
        year = today.year + (1 if m < today.month else 0)
        start = date(year, m, 1)
        first = max(start, today) if (year, m) == (today.year, today.month) else start
        return first, (start + timedelta(days=32)).replace(day=1), f"in {start.strftime('%B')}"
    return period("today", today)


_DAY = [
    r"(?:tell me about|walk me through|brief me on|go over|run me through|what about|how about) my day(?: today| tomorrow)?",
    r"(?:how|what) (?:does|will|is) my day (?:look(?:ing)?|look like|going to look|seem|today|tomorrow)(?: like)?(?: today| tomorrow)?",
    r"what(?:'s| is| does) my day (?:look like|like|have|got)(?: today| tomorrow)?",
    r"what(?:'s| is) (?:on |in )?(?:for )?(?:my )?(?:today|tomorrow)(?:'s)? (?:plan|plans|schedule|agenda)",
    r"what (?:do|have) i (?:got |have |planned |scheduled )?(?:on |for )?(?:today|tomorrow|tonight)",
    r"what (?:do|have) i (?:got|have) (?:going on|planned|scheduled|lined up)(?: today| tomorrow| tonight)?",
    r"(?:plan|organi[sz]e) my day(?: today| tomorrow)?",
    r"(?:any|do i have any) plans? (?:for )?(?:today|tomorrow|tonight)",
    r"my day (?:today|tomorrow)",
]
_DESCRIBE = re.compile(rf"\b(?:describe|analy[sz]e|summari[sz]e|sum up|review|overview of|breakdown of|break down|look at|go through|walk me through)\b.*\b(?:my )?(?:{_CAL}|days|week|month)\b|"
                       rf"\bhow (?:busy|free|packed|full) (?:am i|is my (?:week|month|{_CAL}))\b|\btell me (?:about )?my (?:days|week|month)\b|"
                       rf"\bhow(?:'s| is) my (?:week|month) (?:looking|shaping up)\b")
_ASK_CAL = re.compile(rf"\b(?:what(?:'s| is| all is)?|whats|anything|show me|read|tell me|check|open|look at|what do i have)\b.*\b(?:my )?{_CAL}\b|"
                      rf"\bon my {_CAL}\b|\bmy {_CAL}\b")
_KIND_ASK = re.compile(r"\b(?:when|what|whats|what's|which|any|are there|is there|do i have|have i got|tell me|list|show|whose|who has|upcoming|next|"
                       r"how many|is|are)\b")
_FREE = re.compile(r"\b(?:am i free|am i busy|when am i free|do i have (?:any )?(?:free|spare) time|free slots?|free time|any time free|"
                   r"when can i (?:study|meet|work|go)|is my (?:morning|afternoon|evening) free)\b")


def parse(t: str) -> Command | None:
    """t: the cleaned lower-case sentence. Returns a calendar question or None."""
    t = re.sub(r"[,\s]+jarvis$", "", t.strip())
    if not t or re.match(r"(?:open|launch|start|show me) (?:my |the )?(?:google |outlook )?calendar(?: app| website| on .+)?$", t) \
            or re.search(r"\b(?:message|send|write|draft|tell (?:him|her|them)|whatsapp|weather|forecast|rain|news|stock|market|whatsapp|e-?mail|mail|chrome|youtube|volume|battery|time is it)\b", t):
        return None
    when = when_of(t)
    if _FREE.search(t):
        return Command("calendar", {"mode": "free", "when": when or "today", "kinds": []})
    kinds = kinds_of(t)
    if kinds and (_KIND_ASK.search(t) or re.match(r"(?:anything|something|stuff)\b", t)) \
            and (when or re.search(r"\b(?:upcoming|next|coming|soon|this|any|anything|when|my|do i have|have i got|i have|i got)\b", t)) \
            and not re.search(r"\b(?:open|search|play|define)\b", t):
        return Command("calendar", {"mode": "kind", "when": when or "days:30", "kinds": kinds})
    if _DESCRIBE.search(t):
        return Command("calendar", {"mode": "describe", "when": when or "days:7", "kinds": []})
    if any(re.fullmatch(pattern + r"(?: please)?", t) for pattern in _DAY) or re.fullmatch(r"(?:my )?(?:today|tomorrow)(?:'s)? (?:schedule|plan|agenda)", t):
        return Command("calendar", {"mode": "day", "when": when or "today", "kinds": []})
    # "do I have anything today", "what's planned for tomorrow", "what's coming up this week", "what do I have after lunch"
    if re.fullmatch(r"(?:do|did) i have (?:anything|something|any plans|plans|stuff|much)(?: (?:on|planned|scheduled|lined up|going on))?(?: (?:today|tomorrow|tonight|"
                    r"this (?:morning|afternoon|evening|week|weekend)|on \w+day|next week))?(?: please)?|"
                    r"what(?:'s| is) (?:planned|scheduled|lined up|on|coming up|happening)(?: for| on)? (?:today|tomorrow|tonight|this (?:week|weekend|month)|next week|\w+day)|"
                    r"what(?:'s| is) coming up(?: (?:this|next) (?:week|month))?|what do i have (?:after|before) (?:lunch|dinner|noon|class|work)|"
                    r"what do i have (?:in the|this) (?:morning|afternoon|evening)", t):
        span = when or "today"
        mode = "range" if span in ("week", "next_week", "month", "next_month") or span.startswith("days:") and span != "days:1" else "day"
        if re.search(r"\bcoming up\b", t) and not when:
            span, mode = "days:7", "range"
        return Command("calendar", {"mode": mode, "when": span, "kinds": []})
    if re.fullmatch(r"how (?:does|do|will|is) (?:my )?(?:week|month|weekend)(?: ahead)? (?:look|looking|shape up|shaping up)(?: like)?(?: please)?", t):
        return Command("calendar", {"mode": "describe", "when": "month" if "month" in t else "week", "kinds": []})
    if re.fullmatch(r"what(?:'s| is) (?:my )?next (?:event|meeting|class|thing|appointment|deadline|exam)(?: on my calendar)?|what(?:'s| is) next(?: for me| on my agenda)?|"
                    r"when is my next (?:event|meeting|class|appointment|deadline|exam)", t):
        kind = re.search(r"\b(meeting|class|appointment|deadline|exam)\b", t)
        return Command("calendar", {"mode": "next", "when": "days:30", "kinds": [kind.group(1)] if kind else []})
    if str(when).startswith("weekday:") and re.search(r"\bwhat (?:do|have|did) i\b|\bwhat(?:'s| is) (?:on|happening|planned)\b", t):
        return Command("calendar", {"mode": "day", "when": when, "kinds": []})      # "what do I have planned on Monday"
    if _ASK_CAL.search(t):
        mode = "day" if when in (None, "today", "tomorrow", "yesterday") or str(when).startswith("weekday:") else "range"
        return Command("calendar", {"mode": mode, "when": when or "today", "kinds": []})
    return None
