"""Weather and "can I plan a trip?" verdicts, from Open-Meteo (free, no key).
Only coordinates are sent. The verdict rules and limits live in config/briefings.yaml."""
import json
import urllib.request
from datetime import date

_URL = ("https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max"
        "&timezone=auto&forecast_days={days}")

# WMO weather codes -> (words, icon name used by the screen)
_CODES = {0: ("Clear", "sun"), 1: ("Mostly clear", "sun"), 2: ("Partly cloudy", "partly"), 3: ("Overcast", "cloud"),
          45: ("Fog", "fog"), 48: ("Fog", "fog"), 51: ("Light drizzle", "rain"), 53: ("Drizzle", "rain"),
          55: ("Heavy drizzle", "rain"), 56: ("Freezing drizzle", "rain"), 57: ("Freezing drizzle", "rain"),
          61: ("Light rain", "rain"), 63: ("Rain", "rain"), 65: ("Heavy rain", "rain"), 66: ("Freezing rain", "rain"),
          67: ("Freezing rain", "rain"), 71: ("Light snow", "snow"), 73: ("Snow", "snow"), 75: ("Heavy snow", "snow"),
          77: ("Snow grains", "snow"), 80: ("Showers", "rain"), 81: ("Showers", "rain"), 82: ("Heavy showers", "storm"),
          85: ("Snow showers", "snow"), 86: ("Snow showers", "snow"), 95: ("Thunderstorm", "storm"),
          96: ("Thunderstorm, hail", "storm"), 99: ("Thunderstorm, hail", "storm")}
DEFAULT_LIMITS = {"okay_rain_pct": 30, "avoid_rain_pct": 60, "okay_hot_c": 36, "avoid_hot_c": 40,
                  "okay_cold_c": 12, "avoid_cold_c": 3, "okay_wind_kmh": 28, "avoid_wind_kmh": 40}


def fetch_json(url: str, timeout: float = 8.0) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "jarvis"}), timeout=timeout) as r:
        return json.load(r)


def describe(code) -> tuple[str, str]:
    return _CODES.get(int(code or 0), ("Unsettled", "cloud"))


def verdict(day: dict, limits: dict | None = None) -> tuple[str, str]:
    """('good' | 'okay' | 'avoid', the reason) for a day out and about."""
    lim = {**DEFAULT_LIMITS, **(limits or {})}
    rain, hot, cold, wind = day["rain"] or 0, day["max"], day["min"], day["wind"] or 0
    if day["code"] in (95, 96, 99):
        return "avoid", "thunderstorms"
    if rain >= lim["avoid_rain_pct"]:
        return "avoid", "rain likely"
    if hot >= lim["avoid_hot_c"]:
        return "avoid", "very hot"
    if cold <= lim["avoid_cold_c"]:
        return "avoid", "freezing"
    if wind >= lim["avoid_wind_kmh"]:
        return "avoid", "very windy"
    if rain >= lim["okay_rain_pct"]:
        return "okay", "a chance of rain"
    if hot >= lim["okay_hot_c"]:
        return "okay", "hot"
    if cold <= lim["okay_cold_c"]:
        return "okay", "cold"
    if wind >= lim["okay_wind_kmh"]:
        return "okay", "windy"
    return "good", "pleasant"


def forecast(lat: float, lon: float, days: int = 5, limits: dict | None = None, fetch=fetch_json) -> dict:
    """{'current': {...}, 'days': [{'date', 'weekday', 'label', 'icon', 'max', 'min', 'rain', 'wind',
    'verdict', 'reason'}, ...]}"""
    raw = fetch(_URL.format(lat=lat, lon=lon, days=days))
    now, daily = raw["current"], raw["daily"]
    label, icon = describe(now.get("weather_code"))
    current = {"temp": round(now["temperature_2m"]), "feels": round(now.get("apparent_temperature", now["temperature_2m"])),
               "label": label, "icon": icon, "wind": round(now.get("wind_speed_10m", 0)),
               "humidity": round(now.get("relative_humidity_2m", 0))}
    out = []
    for i, day in enumerate(daily["time"]):
        d = date.fromisoformat(day)
        words, icon = describe(daily["weather_code"][i])
        item = {"date": day, "weekday": d.strftime("%A"), "short": d.strftime("%a"), "code": daily["weather_code"][i],
                "label": words, "icon": icon, "max": round(daily["temperature_2m_max"][i]),
                "min": round(daily["temperature_2m_min"][i]), "rain": daily["precipitation_probability_max"][i] or 0,
                "wind": round(daily["wind_speed_10m_max"][i] or 0)}
        item["verdict"], item["reason"] = verdict(item, limits)
        out.append(item)
    return {"current": current, "days": out}


def _names(days: list[dict]) -> str:
    names = [d["weekday"] for d in days]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _day_line(d: dict) -> str:
    return f"{d['weekday']} {d['min']} to {d['max']} degrees, {d['rain']} percent chance of rain"


def spoken(fc: dict, place: str, when: str | None = None, trip: bool = False, rain: bool = False) -> str:
    """One or two short sentences to say aloud. `rain` = the question was about rain ("will it rain...")."""
    days, now = fc["days"], fc["current"]
    if trip:
        good = [d for d in days if d["verdict"] == "good"]
        okay = [d for d in days if d["verdict"] == "okay"]
        avoid = [d for d in days if d["verdict"] == "avoid"]
        if when == "weekend":
            days = [d for d in days if d["weekday"] in ("Saturday", "Sunday")] or days
            good, okay, avoid = ([d for d in days if d["verdict"] == v] for v in ("good", "okay", "avoid"))
        if len(good) == len(days) and len(days) > 2:
            line = f"For {place}, all {len(days)} days look good for a trip."
        elif good:
            line = f"For {place}, {_names(good)} look good for a trip"
            line += f", and {_names(okay)} are fine." if okay else "."
        elif okay:
            line = f"No perfect days in {place}. {_names(okay)} are the best of them."
        else:
            line = f"I wouldn't plan a trip to {place} just now."
        if avoid:
            line += f" Avoid {_names(avoid)}: {avoid[0]['reason']}."
        return line
    if when == "tomorrow" and len(days) > 1:
        d = days[1]
        return f"Tomorrow in {place}: {d['label'].lower()}, {d['min']} to {d['max']} degrees, {d['rain']} percent chance of rain."
    if when == "weekend":
        weekend = [d for d in days if d["weekday"] in ("Saturday", "Sunday")]
        if weekend:
            return f"This weekend in {place}: " + "; ".join(_day_line(d) for d in weekend) + "."
    if when == "today":
        d = days[0]
        return f"Today in {place}: {d['label'].lower()}, {d['min']} to {d['max']} degrees, {d['rain']} percent chance of rain."
    wet = [d for d in days if d["rain"] >= 50]
    if rain:
        if wet:
            return f"Yes, rain is likely in {place} on {_names(wet)}."
        wettest = max(days, key=lambda d: d["rain"])
        return (f"No rain expected in {place} this week. The highest chance is {wettest['rain']} percent on {wettest['weekday']}."
                if wettest["rain"] else f"No rain in the forecast for {place}.")
    outlook = f"Rain is likely on {_names(wet)}." if wet else "No rain expected."
    return (f"It's {now['temp']} degrees in {place}, {now['label'].lower()}. "
            f"Highs of {min(d['max'] for d in days)} to {max(d['max'] for d in days)} this week. {outlook}")
