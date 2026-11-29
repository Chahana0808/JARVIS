"""Calendar answers for the Jarvis engine (Phase 7): her calendars merged into one, said briefly, shown in full on the screen.

All of it is put together on this laptop from the events themselves (no model, nothing sent online), so it is quick and exact.
"""
import re
from datetime import date, datetime, timedelta

from .router_calendar import period
from .skills import calendar as cal_skill
from .skills.calendar import Calendars, Event, spoken_day, spoken_time

_ORDINAL = lambda n: f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"
_KIND_NAMES = {"festival": ("festival", "festivals"), "holiday": ("holiday", "holidays"), "deadline": ("deadline", "deadlines"),
               "exam": ("exam", "exams"), "birthday": ("birthday", "birthdays"), "meeting": ("meeting", "meetings"),
               "class": ("class", "classes"), "appointment": ("appointment", "appointments"), "task": ("task", "tasks"),
               "other": ("other thing", "other things")}
_PARTS = {"morning": (5, 12), "afternoon": (12, 17), "evening": (17, 21), "night": (19, 24)}


def _count(n: int, kind: str) -> str:
    one, many = _KIND_NAMES.get(kind, (kind, kind + "s"))
    return f"{'one' if n == 1 else n} {one if n == 1 else many}"


def _join(items: list[str]) -> str:
    items = [i for i in items if i]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def _phrase(e: Event, today: date, with_day: bool = False) -> str:
    """One event as a few spoken words."""
    when = f" {spoken_day(e.day, today)}" if with_day else ""
    if e.kind in ("deadline", "exam") and e.all_day:
        title = re.sub(r"\s*\b(?:is )?due\b.*$", "", e.title, flags=re.I).strip() or e.title
        return f"{title} is due{when}"
    if e.kind == "birthday":
        return f"{e.title}{when}" if "birthday" in e.title.lower() else f"{e.title}'s birthday{when}"
    if e.all_day:
        return f"{e.title}{when}"
    return f"{e.title} at {spoken_time(e.start)}{when}"


def _slot(a: datetime, b: datetime, day_end: int) -> str:
    if b.hour >= day_end and b.minute == 0:
        return f"after {spoken_time(a)}"
    return f"{spoken_time(a)} to {spoken_time(b)}"


class CalendarMixin:
    _calendars = None

    def _cal(self) -> Calendars:
        """Her calendars, read again when the private file changes."""
        path = cal_skill.CONFIG / "local_calendar.yaml"
        stamp = path.stat().st_mtime if path.exists() else 0
        if self._calendars is None or getattr(self, "_cal_stamp", None) != stamp:
            self._calendars, self._cal_stamp = Calendars(), stamp
        return self._calendars

    # -------------------------------------------------------------- the screen panel: the next seven days
    def _calendar_week(self, **_):
        cal = self._cal()
        today = cal.clock().date()
        if not cal.configured:
            return {"configured": False, "days": []}
        start = datetime.combine(today, datetime.min.time())
        events = cal.events(start, start + timedelta(days=7))
        days = []
        for i in range(7):
            d = today + timedelta(days=i)
            items = [{"time": "" if e.all_day else e.start.strftime("%H:%M"), "title": e.title, "kind": e.kind, "cal": e.calendar}
                     for e in events if e.covers(d)]
            days.append({"date": d.isoformat(), "dow": d.strftime("%a"), "day": d.day, "today": i == 0, "items": items})
        return {"configured": True, "days": days, "sources": cal.names(), "problems": cal.problems,
                "due": [{"title": e.title, "day": spoken_day(e.day, today)} for e in cal.due_soon()][:4]}

    # -------------------------------------------------------------- answering
    def _calendar(self, cmd, heard: str = ""):
        p, a = self.persona, cmd.args
        cal = self._cal()
        if not cal.configured:
            path = cal_skill.template()
            self.say(p.line("calendar_not_set", address=False))
            return "(calendars not connected)", {"_spoken": True, "file": path.name}
        today = cal.clock().date()
        mode = a.get("mode", "day")
        first, after, label = period(a.get("when"), today, "days:7" if mode in ("describe", "range") else "today")
        start, end = datetime.combine(first, datetime.min.time()), datetime.combine(after, datetime.min.time())
        events = cal.events(start, end)
        if cal.problems and not events:
            self.say(p.line("calendar_unreachable", address=False))
            return "(calendars unreachable)", {"_spoken": True, "problems": len(cal.problems)}
        mentioned: set[tuple] = set()
        if mode == "kind":
            text = self._cal_kinds(cal, events, a.get("kinds") or [], first, after, label, today, mentioned)
        elif mode == "describe":
            text = self._cal_describe(cal, events, first, after, label, today, mentioned)
        elif mode == "next":
            text = self._cal_next(cal, a.get("kinds") or [], today)
        elif mode == "free":
            text = self._cal_free(cal, first, label, heard)
        elif mode == "range" and (after - first).days > 1:
            text = self._cal_range(events, first, after, label, today, mentioned)
        else:
            text = self._cal_day(cal, first, label, today, mentioned)
        reminder = self._cal_reminder(cal, today, mentioned) if mode != "kind" or "deadline" not in (a.get("kinds") or []) else ""
        self._show_sheet(self._cal_sheet(events, first, after, label, today, cal))
        reply = re.sub(r"\.\.+(?=\s|$)", ".", " ".join(s for s in (text, reminder) if s))       # ("5 p.m." at a sentence end)
        self.say(reply)
        return reply, {"_spoken": True, "mode": mode, "events": len(events), "calendars": len(cal.sources)}

    def _cal_day(self, cal, d, label, today, mentioned) -> str:
        p = self.persona
        events = cal.on_day(d)
        if not events:
            return p.line("cal_nothing", when=label, address=False)
        for e in events:
            mentioned.add((e.title, e.start))
        all_day = [_phrase(e, today) for e in events if e.all_day]
        timed = [e for e in events if not e.all_day]
        parts = [p.line("cal_day_intro", when=label.capitalize() if label in ("today", "tomorrow", "yesterday") else label,
                        count=_count(len(events), "thing"), address=False)]
        if all_day:
            parts.append(_join(all_day) + ".")
        if timed:
            shown = [f"{e.title} at {spoken_time(e.start)}" for e in timed[:5]]
            more = f", and {len(timed) - 5} more" if len(timed) > 5 else ""
            parts.append(("Then " if all_day else "") + _join(shown) + more + ".")
        if d >= today:
            slots = cal.free_slots(d, events)
            if slots:
                parts.append(p.line("cal_free", slots=_join([_slot(s, e, cal.day_end) for s, e in slots[:3]]), address=False))
            else:
                parts.append(p.line("cal_no_free", address=False))
        return " ".join(parts)

    def _cal_range(self, events, first, after, label, today, mentioned) -> str:
        p = self.persona
        if not events:
            return p.line("cal_nothing", when=label, address=False)
        by_day: dict[date, list[Event]] = {}
        for e in events:
            by_day.setdefault(e.day, []).append(e)
        lines = []
        for d in sorted(by_day)[:5]:
            items = by_day[d]
            for e in items[:3]:
                mentioned.add((e.title, e.start))
            extra = f" and {len(items) - 3} more" if len(items) > 3 else ""
            lines.append(f"{spoken_day(d, today).capitalize()}: {_join([_phrase(e, today) for e in items[:3]])}{extra}.")
        rest = len(by_day) - 5
        tail = f" Plus {rest} more {'day' if rest == 1 else 'days'} on the screen." if rest > 0 else ""
        return p.line("cal_range_intro", when=label, count=len(events), address=False) + " " + " ".join(lines) + tail

    def _cal_describe(self, cal, events, first, after, label, today, mentioned) -> str:
        p = self.persona
        if not events:
            return p.line("cal_nothing", when=label, address=False)
        counts: dict[str, int] = {}
        for e in events:
            counts[e.kind] = counts.get(e.kind, 0) + 1
        order = ["class", "meeting", "appointment", "deadline", "exam", "task", "birthday", "festival", "holiday", "other"]
        summary = _join([_count(counts[k], k) for k in order if counts.get(k)])
        days = [first + timedelta(days=i) for i in range((after - first).days)]
        load = {d: sum(1 for e in events if e.covers(d) and not e.all_day) for d in days}
        busiest = [d for d in sorted(days, key=lambda d: -load[d]) if load[d] >= 2][:2]
        free = [d for d in days if load[d] == 0 and not any(e.covers(d) and e.kind in ("deadline", "exam") for e in events)]
        parts = [p.line("cal_describe_intro", when=label, summary=summary, address=False)]
        if busiest:
            parts.append(f"Busiest: {_join([spoken_day(d, today) for d in sorted(busiest)])}.")
        if free and len(free) < len(days):
            parts.append(f"Clear: {_join([spoken_day(d, today) for d in free[:3]])}{' and more' if len(free) > 3 else ''}.")
        offs = [e for e in events if e.kind in ("holiday", "festival")]
        if offs:
            parts.append(f"Holidays and festivals: {_join([_phrase(e, today, True) for e in offs[:3]])}.")
            mentioned.update((e.title, e.start) for e in offs[:3])
        return " ".join(parts)

    def _cal_kinds(self, cal, events, kinds, first, after, label, today, mentioned) -> str:
        p = self.persona
        wanted = set(kinds)
        if "holiday" in wanted:
            wanted.add("festival")                                  # a festival is a holiday too
        if "festival" in wanted and any(re.search(r"holiday", e.calendar, re.I) and e.kind == "holiday" for e in events):
            wanted.add("holiday")                                   # (public holidays from a holidays calendar count as festive days)
        found = [e for e in events if e.kind in wanted]
        name = _KIND_NAMES.get(kinds[0], (kinds[0], kinds[0] + "s"))[1] if kinds else "events"
        if not found:
            start = datetime.combine(after, datetime.min.time())
            later = [e for e in cal.events(start, start + timedelta(days=90)) if e.kind in wanted][:1]
            nxt = f" The next one is {_phrase(later[0], today, True)}." if later else ""
            return p.line("cal_kind_none", kinds=name, when=label, address=False) + nxt
        for e in found:
            mentioned.add((e.title, e.start))
        shown = [_phrase(e, today, True) for e in found[:6]]
        more = f", and {len(found) - 6} more on the screen" if len(found) > 6 else ""
        text = p.line("cal_kind_list", kinds=name.capitalize(), when=label, address=False) + " " + _join(shown) + more + "."
        if wanted & {"festival", "holiday"} and (after - first).days > 2:         # "...and these days are occupied"
            busy = sorted({e.day for e in events if not e.all_day or e.kind in ("deadline", "exam")})
            if busy:
                text += f" You have something on {len(busy)} {'day' if len(busy) == 1 else 'days'} {label}."
        return text

    def _cal_next(self, cal, kinds, today) -> str:
        now = cal.clock()
        upcoming = [e for e in cal.events(now, now + timedelta(days=60))
                    if (e.all_day and e.day >= now.date() or not e.all_day and e.start >= now) and (not kinds or e.kind in kinds)]
        if not upcoming:
            return self.persona.line("cal_nothing", when="in the next two months", address=False)
        e = upcoming[0]
        return f"Next up: {_phrase(e, today, True)}."

    def _cal_free(self, cal, d, label, heard) -> str:
        p = self.persona
        events = cal.on_day(d)
        slots = cal.free_slots(d, events)
        part = next((k for k in _PARTS if re.search(rf"\b{k}\b", heard or "", re.I)), None)
        if part:
            lo, hi = _PARTS[part]
            slots = [(max(s, s.replace(hour=lo, minute=0)), min(e, e.replace(hour=min(hi, 23), minute=0))) for s, e in slots]
            slots = [(s, e) for s, e in slots if e - s >= timedelta(minutes=30)]
        when = f"{label} {part}" if part else label
        if not slots:
            return p.line("cal_busy", when=when, address=False)
        return p.line("cal_free_when", when=when.capitalize(), slots=_join([_slot(s, e, cal.day_end) for s, e in slots[:4]]), address=False)

    def _cal_reminder(self, cal, today, mentioned) -> str:
        """Deadlines and exams in the next few days that were not already said: the reminder she asked for."""
        due = [e for e in cal.due_soon() if (e.title, e.start) not in mentioned][:3]
        if not due:
            return ""
        return self.persona.line("cal_reminder", items=_join([_phrase(e, today, True) for e in due]), address=False)

    def _cal_sheet(self, events, first, after, label, today, cal) -> dict:
        days = []
        for i in range(min((after - first).days, 62)):
            d = first + timedelta(days=i)
            items = [{"time": "all day" if e.all_day else f"{e.start.strftime('%H:%M')}-{e.end.strftime('%H:%M')}", "title": e.title,
                      "kind": e.kind, "cal": e.calendar} for e in events if e.covers(d)]
            if items:
                days.append({"label": spoken_day(d, today).capitalize(), "date": d.strftime("%a %d %b"), "items": items[:12]})
        return {"type": "calendar", "title": "Your calendar", "sub": f"{label} · {len(events)} {'item' if len(events) == 1 else 'items'} · "
                f"{', '.join(cal.names())}", "days": days[:40],
                "due": [{"title": e.title, "day": spoken_day(e.day, today)} for e in cal.due_soon()][:5]}
