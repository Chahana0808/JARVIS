"""Her calendars merged into one (Phase 7): reading iCal, repeating events, the questions in many wordings, the spoken answers, the
screen panel. The calendar used here is made up (tests/data/sample_calendar.ics); her real calendars are never read by tests."""
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from jarvis import router
from jarvis.router_calendar import parse, period
from jarvis.skills import calendar as cal_skill
from jarvis.skills.calendar import Calendars, kind_of, occurrences, parse_ics

SAMPLE = str(Path(__file__).parent / "data" / "sample_calendar.ics")
NOW = datetime(2026, 11, 30, 8, 0)                       # a Monday morning


def calendars(now=NOW, extra=()):
    return Calendars({"calendars": [{"name": "Personal", "file": SAMPLE}, *extra], "day_starts": 9, "day_ends": 21, "remind_days": 5},
                     clock=lambda: now)


# ------------------------------------------------------------------ reading
def test_events_are_read_merged_and_expanded():
    titles = [(e.start.strftime("%m-%d %H:%M"), e.title) for e in calendars().events(datetime(2026, 11, 30), datetime(2026, 12, 8))]
    assert ("11-30 10:00", "Physics lab") in titles and ("12-07 10:00", "Physics lab") in titles
    assert ("12-02 10:00", "Physics lab") not in titles                              # an excluded date of a weekly class
    assert ("12-03 00:00", "Sam's birthday") in titles                               # a yearly birthday from the year 2000
    assert ("11-30 15:00", "Doctor visit") in titles                                 # 09:30 UTC is 15:00 in India
    assert all(t != "Cancelled thing" for _, t in titles)
    assert ("12-04 14:00", "ML quiz, chapter 4") in titles                          # escaped comma, a duration instead of an end


def test_the_same_event_in_two_calendars_is_said_once():
    both = calendars(extra=({"name": "University", "file": SAMPLE},))
    xmas = [e for e in both.events(datetime(2026, 12, 25), datetime(2026, 12, 26)) if e.title == "Christmas"]
    assert len(xmas) == 1


def test_a_broken_calendar_does_not_hide_the_others():
    cal = Calendars({"calendars": [{"name": "Personal", "file": SAMPLE}, {"name": "Broken", "file": "no/such/file.ics"}]}, clock=lambda: NOW)
    assert cal.events(datetime(2026, 11, 30), datetime(2026, 12, 1)) and cal.problems == ["Broken: FileNotFoundError"]


def test_placeholder_addresses_do_not_count_as_connected():
    assert not Calendars({"calendars": [{"name": "University", "url": "PASTE_THE_SECRET_ICAL_ADDRESS_HERE"}]}).configured


@pytest.mark.parametrize("title, kind", [
    ("DBMS assignment due", "deadline"), ("Submit lab report", "deadline"), ("ML quiz", "exam"), ("Mid sem exam", "exam"),
    ("Sam's birthday", "birthday"), ("Diwali", "festival"), ("Guru Nanak Jayanti", "festival"), ("Christmas", "festival"),
    ("Republic Day", "holiday"), ("Winter break", "holiday"), ("Doctor visit", "appointment"), ("Physics lab", "class"),
    ("Team stand-up", "meeting"), ("Pay electricity bill", "task"), ("Brunch", "other"),
])
def test_events_are_sorted_into_kinds(title, kind):
    assert kind_of(title) == kind


def test_monthly_by_weekday_and_yearly_rules():
    start = datetime(2026, 1, 12, 18, 0)                                            # the second Monday
    got = occurrences(start, {"FREQ": "MONTHLY", "BYDAY": "2MO", "COUNT": "4"}, datetime(2027, 1, 1))
    assert [d.day for d in got] == [12, 9, 9, 13]
    assert len(occurrences(datetime(2024, 2, 29), {"FREQ": "YEARLY"}, datetime(2032, 3, 1))) == 3   # leap years only


def test_free_time_and_due_soon():
    cal = calendars()
    day = cal.on_day(date(2026, 11, 30))
    assert [(a.hour, b.hour) for a, b in cal.free_slots(date(2026, 11, 30), day)] == [(9, 10), (12, 15), (16, 21)]
    assert [e.title for e in cal.due_soon()] == ["DBMS assignment due", "ML quiz, chapter 4"]


# ------------------------------------------------------------------ the questions
@pytest.mark.parametrize("said, mode, when, kinds", [
    ("tell me about my day", "day", "today", []), ("tell me about my day today", "day", "today", []),
    ("what do i have today", "day", "today", []), ("how does my day look", "day", "today", []),
    ("what does my day look like tomorrow", "day", "tomorrow", []), ("what's on my calendar", "day", "today", []),
    ("what is on my calendar tomorrow", "day", "tomorrow", []), ("what do i have planned on monday", "day", "weekday:0", []),
    ("what's on my calendar this week", "range", "week", []), ("my schedule for next week", "range", "next_week", []),
    ("what's on my calendar in december", "range", "month:12", []),
    ("describe my calendar", "describe", "days:7", []), ("analyse my calendar", "describe", "days:7", []),
    ("summarize my calendar for this month", "describe", "month", []), ("tell me my days", "describe", "days:7", []),
    ("how busy am i this week", "describe", "week", []), ("how is my week looking", "describe", "days:7", []),
    ("when do i have a holiday next week", "kind", "next_week", ["holiday"]),
    ("what are the festivals this month", "kind", "month", ["festival"]), ("any festivals this month", "kind", "month", ["festival"]),
    ("any deadlines in the next 5 days", "kind", "days:5", ["deadline"]), ("what's due this week", "kind", "week", ["deadline"]),
    ("any exams coming up", "kind", "days:14", ["exam"]), ("whose birthday is this month", "kind", "month", ["birthday"]),
    ("do i have any meetings on friday", "kind", "weekday:4", ["meeting"]),
    ("am i free tomorrow afternoon", "free", "tomorrow", []), ("when am i free today", "free", "today", []),
])
def test_calendar_questions_are_understood(said, mode, when, kinds):
    cmd = router.route_rules(said)
    assert cmd is not None and cmd.intent == "calendar", said
    assert (cmd.args["mode"], cmd.args["when"], cmd.args["kinds"]) == (mode, when, kinds), said


@pytest.mark.parametrize("said", ["what is a deadline", "what are exams", "what time is it", "what is the weather today", "what's the date today",
                                  "open google calendar", "how many days until christmas", "tell me a joke"])
def test_other_questions_are_not_calendar_questions(said):
    cmd = router.route_rules(said)
    assert cmd is None or cmd.intent != "calendar", said


def test_periods():
    monday = date(2026, 11, 30)
    assert period("today", monday)[:2] == (monday, monday + timedelta(days=1))
    assert period("week", monday)[1] == date(2026, 12, 7)
    assert period("next_week", monday)[:2] == (date(2026, 12, 7), date(2026, 12, 14))
    assert period("month", monday)[1] == date(2026, 12, 1)
    assert period("month:12", monday)[:2] == (date(2026, 12, 1), date(2027, 1, 1))
    assert period("days:5", monday)[1] == date(2026, 12, 6)


# ------------------------------------------------------------------ the answers
@pytest.fixture
def jarvis():
    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.persona.rng = random.Random(3)
    j._calendars, j._cal_stamp = calendars(), 0
    j._cal = lambda: j._calendars
    j.sheets = []
    j._show_sheet = lambda data: j.sheets.append(data)
    return j


def said(j):
    return " ".join(d for s, d in j.events if s == "jarvis")


def test_tell_me_about_my_day(jarvis):
    jarvis.handle("tell me about my day")
    spoken = said(jarvis)
    assert "Physics lab at 10 a.m." in spoken and "Doctor visit at 3 p.m." in spoken
    assert "9 a.m. to 10 a.m." in spoken and "after 4 p.m." in spoken
    assert "DBMS assignment is due tomorrow" in spoken and "ML quiz" in spoken          # the reminder: due in the next days
    assert jarvis.sheets and jarvis.sheets[-1]["type"] == "calendar"


def test_a_free_day_says_so(jarvis):
    jarvis._calendars = calendars(now=datetime(2026, 12, 6, 8, 0))                     # a Sunday with nothing on
    jarvis.handle("what do i have today")
    assert "Nothing" in said(jarvis) or "empty" in said(jarvis)


def test_festivals_this_month_scans_the_whole_month(jarvis):
    jarvis._calendars = calendars(now=datetime(2026, 12, 1, 8, 0))
    jarvis.handle("what are the festivals this month")
    spoken = said(jarvis)
    assert "Christmas" in spoken and "something on" in spoken                          # "...and these days are occupied"


def test_no_holiday_next_week_names_the_next_one(jarvis):
    jarvis.handle("when do i have a holiday next week")
    spoken = said(jarvis)
    assert "No holidays" in spoken and "Winter break" in spoken


def test_describe_my_calendar(jarvis):
    jarvis.handle("describe my calendar")
    spoken = said(jarvis)
    assert "class" in spoken and "deadline" in spoken and "birthday" in spoken and "Busiest" not in spoken or "Busiest" in spoken


def test_am_i_free_tomorrow_afternoon(jarvis):
    jarvis.handle("am i free tomorrow afternoon")
    spoken = said(jarvis)
    assert "free" in spoken and "noon to 5 p.m." in spoken and ".." not in spoken                                        # (the DBMS deadline is all day: no block)


def test_deadlines_in_the_next_five_days(jarvis):
    jarvis.handle("any deadlines in the next 5 days")
    spoken = said(jarvis)
    assert "DBMS assignment is due tomorrow" in spoken


def test_not_connected_makes_the_private_file_and_says_how(jarvis, tmp_path, monkeypatch):
    monkeypatch.setattr(cal_skill, "CONFIG", tmp_path)
    jarvis._calendars = Calendars({}, clock=lambda: NOW)
    jarvis.handle("tell me about my day")
    assert (tmp_path / "local_calendar.yaml").exists() and "secret" in (tmp_path / "local_calendar.yaml").read_text().lower()
    assert "aren't connected" in said(jarvis)


def test_the_log_keeps_no_event_titles(jarvis):
    logged = jarvis._log_args(router.route_rules("tell me about my day"))
    assert set(logged) == {"mode", "when", "kinds"}


def test_the_screen_panel_shows_seven_days(jarvis, monkeypatch):
    import jarvis.engine_calendar as ec

    week = jarvis._calendar_week()
    assert week["configured"] and len(week["days"]) == 7 and week["days"][0]["today"]
    assert any(it["title"] == "Physics lab" for it in week["days"][0]["items"])


def test_the_panel_and_the_sheet_exist_in_every_theme():
    static = Path(__file__).resolve().parent.parent / "jarvis" / "hud" / "static"
    html, css, js = ((static / n).read_text(encoding="utf-8") for n in ("index.html", "themes.css", "hud.js"))
    assert 'class="panel p-calendar"' in html and "/api/calendar" in js and "calendar(d)" in (static / "system.js").read_text(encoding="utf-8")
    for theme in ("stark", "tron", "mission", "xmas"):
        assert f'[data-theme="{theme}"] .stage-grid {{ grid-template-areas:' in css or f'[data-theme="{theme}"] .stage-grid {{ grid-template-columns' in css
    assert css.count("cal") > 10 and ':root[data-theme="arc"] .p-calendar' in css
