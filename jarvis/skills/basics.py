"""Small read-only skills: the time, the date and the battery.

Each returns a dictionary of ready-to-say pieces. The reply lines in
config/persona.yaml choose which pieces to use, which is where the variety comes from.
"""
from datetime import datetime

import psutil

_HOURS = ["twelve", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven"]
_FIVES = {5: "five", 10: "ten", 15: "quarter", 20: "twenty", 25: "twenty-five", 30: "half"}


def spoken_time(now: datetime | None = None) -> str:
    """'4:05 PM' (no leading zero, so the voice doesn't say 'zero four')."""
    now = now or datetime.now()
    return now.strftime("%I:%M %p").lstrip("0")


def _hour_name(hour24: int) -> str:
    """0 -> 'midnight', 12 -> 'noon', 22 -> 'ten'"""
    hour24 %= 24
    return {0: "midnight", 12: "noon"}.get(hour24, _HOURS[hour24 % 12])


def _time_phrase(now: datetime) -> tuple[str, int]:
    """The spoken phrase, and which hour it refers to ('ten to eleven' refers to 23)."""
    minute, this, nxt = now.minute, now.hour, (now.hour + 1) % 24
    if minute == 0:
        return (_hour_name(this) if this in (0, 12) else f"{_hour_name(this)} o'clock"), this
    if minute <= 2:
        return f"just gone {_hour_name(this)}", this
    if minute >= 58:
        return f"almost {_hour_name(nxt)}", nxt
    if minute % 5 == 0:
        if minute <= 30:
            return f"{_FIVES[minute]} past {_hour_name(this)}", this
        return f"{_FIVES[60 - minute]} to {_hour_name(nxt)}", nxt
    if minute < 30:
        return f"{minute} minutes past {_hour_name(this)}", this
    return f"{60 - minute} minutes to {_hour_name(nxt)}", nxt


def time_in_words(now: datetime | None = None) -> str:
    """The way a person says it: 'twenty past ten', 'quarter to eleven', 'almost midnight'."""
    return _time_phrase(now or datetime.now())[0]


def time_in_words_ampm(now: datetime | None = None) -> str:
    """'twenty to ten PM'. Midnight and noon need no AM/PM, so they get none."""
    phrase, hour = _time_phrase(now or datetime.now())
    if hour in (0, 12):
        return phrase
    return f"{phrase} {'AM' if hour < 12 else 'PM'}"


def part_of_day(now: datetime | None = None) -> str:
    hour = (now or datetime.now()).hour
    if 5 <= hour < 12:
        return "in the morning"
    if 12 <= hour < 17:
        return "in the afternoon"
    if 17 <= hour < 21:
        return "in the evening"
    return "at night"


_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
         "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS_WORDS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty"}


def _minutes_in_words(n: int) -> str:
    """7 -> 'seven', 24 -> 'twenty-four', 40 -> 'forty'"""
    if n < 20:
        return _ONES[n]
    tens, ones = divmod(n, 10)
    return _TENS_WORDS[tens] + (f"-{_ONES[ones]}" if ones else "")


def time_forms(now: datetime | None = None) -> list[tuple[str, int]]:
    """Every natural way of saying the time, each with the hour it refers to (0-23).

    For 1:07 PM: '7 minutes past one', 'seven past one', 'one oh seven', 'just gone one', ...
    The first form is always the plain classic one.
    """
    now = now or datetime.now()
    minute, hour, following = now.minute, now.hour, (now.hour + 1) % 24
    forms = [_time_phrase(now)]
    this, nxt = _hour_name(hour), _hour_name(following)
    named = hour in (0, 12)                          # "midnight" / "noon" take no "oh seven"
    if minute and minute % 5 and minute < 30:
        forms.append((f"{_minutes_in_words(minute)} past {this}", hour))
        forms.append((f"{minute} minutes after {this}", hour))
    if minute > 30 and minute % 5:
        forms.append((f"{_minutes_in_words(60 - minute)} to {nxt}", following))
    if 0 < minute and not named:
        forms.append((f"{this} oh {_minutes_in_words(minute)}" if minute < 10
                      else f"{this} {_minutes_in_words(minute)}", hour))
    if 3 <= minute <= 9:
        forms.append((f"just after {this}", hour))
    if 21 <= minute <= 27:
        forms.append((f"nearly half past {this}", hour))
    return list(dict.fromkeys(forms))


def time_values(now: datetime | None = None, rng=None) -> dict:
    """Everything a time reply might use. 'late' marks the small hours (midnight to 5 AM).

    With rng (a random generator) the spoken wording changes every time; without it the
    plain classic wording is used (what the tests rely on).
    """
    now = now or datetime.now()
    phrase, hour = rng.choice(time_forms(now)) if rng else _time_phrase(now)
    named = hour in (0, 12)
    return {"time": spoken_time(now), "time_words": phrase,
            "time_words_ampm": phrase if named else f"{phrase} {'AM' if hour < 12 else 'PM'}",
            "ampm": now.strftime("%p"), "part_of_day": part_of_day(now), "late": now.hour < 5}


def spoken_date(now: datetime | None = None) -> str:
    """'Thursday, the 12th of November'"""
    values = date_values(now)
    return f"{values['weekday']}, the {values['day']} of {values['month']}"


def date_values(now: datetime | None = None) -> dict:
    now = now or datetime.now()
    day = now.day
    suffix = "th" if 11 <= day % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    values = {"weekday": now.strftime("%A"), "day": f"{day}{suffix}", "month": now.strftime("%B")}
    values["date"] = f"{values['weekday']}, the {values['day']} of {values['month']}"
    return values


def battery() -> dict | None:
    """{'percent': 63, 'charging': True, 'low': False, 'full': False} or None if Windows won't say."""
    info = psutil.sensors_battery()
    if info is None:
        return None
    percent = round(info.percent)
    charging = bool(info.power_plugged)
    return {"percent": percent, "charging": charging, "low": percent <= 20 and not charging,
            "full": percent >= 99 and charging}
