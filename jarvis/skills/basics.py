"""Small read-only skills: the time, the date and the battery."""
from datetime import datetime

import psutil


def spoken_time(now: datetime | None = None) -> str:
    """'4:05 PM' (no leading zero, so the voice doesn't say 'zero four')."""
    now = now or datetime.now()
    return now.strftime("%I:%M %p").lstrip("0")


def spoken_date(now: datetime | None = None) -> str:
    """'Thursday, the 12th of November'"""
    now = now or datetime.now()
    day = now.day
    suffix = "th" if 11 <= day % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{now.strftime('%A')}, the {day}{suffix} of {now.strftime('%B')}"


def battery() -> dict | None:
    """{'percent': 63, 'state': 'charging'} or None if Windows won't say."""
    info = psutil.sensors_battery()
    if info is None:
        return None
    return {"percent": round(info.percent), "state": "charging" if info.power_plugged else "running on battery"}
