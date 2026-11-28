"""Made-up data and a scripted "conversation", so the screen can be previewed with no network,
no microphone and no assistant running:   python -m jarvis --hud-demo
(Nothing here is real weather, news or prices.)"""
import math
import random
import threading
import time

from .server import Hud


def _closes(start: float, drift: float, seed: int, n: int = 30) -> list[float]:
    rng = random.Random(seed)
    out, v = [], start
    for _ in range(n):
        v *= 1 + drift / n + rng.uniform(-0.007, 0.007)
        out.append(round(v, 2))
    return out


def _quote(symbol: str, name: str, start: float, drift: float, seed: int) -> dict:
    """A made-up price history, run through the real analysis code so the screen shows the real kind of read."""
    from datetime import datetime, timedelta, timezone

    from ..skills import markets as m

    closes = _closes(start, drift, seed, 130)
    first = datetime.now(timezone.utc) - timedelta(days=len(closes))
    chart = {"chart": {"result": [{
        "meta": {"regularMarketPrice": closes[-1], "currency": "INR", "fiftyTwoWeekHigh": max(closes) * 1.08,
                 "fiftyTwoWeekLow": min(closes) * 0.88, "regularMarketDayHigh": closes[-1] * 1.006,
                 "regularMarketDayLow": closes[-1] * 0.992},
        "timestamp": [int((first + timedelta(days=i)).timestamp()) for i in range(len(closes))],
        "indicators": {"quote": [{"close": closes}]}}]}}
    q = m.quote(symbol, {symbol: name}, lambda url: chart)
    q["analysis"] = m.narrate(q)
    return q


def weather(place: str = "Vadodara", trip: bool = False) -> dict:
    days = [("Fri", "Friday", "2026-11-13", "sun", "Clear", 33, 21, 0, 12), ("Sat", "Saturday", "2026-11-14", "partly", "Partly cloudy", 32, 21, 10, 14),
            ("Sun", "Sunday", "2026-11-15", "rain", "Showers", 29, 20, 70, 22), ("Mon", "Monday", "2026-11-16", "cloud", "Overcast", 30, 20, 35, 18),
            ("Tue", "Tuesday", "2026-11-17", "sun", "Mostly clear", 34, 22, 5, 10)]
    out = []
    for short, weekday, date, icon, label, hi, lo, rain, wind in days:
        verdict, reason = ("avoid", "rain likely") if rain >= 60 else ("okay", "a chance of rain") if rain >= 30 else ("good", "pleasant")
        out.append({"date": date, "weekday": weekday, "short": short, "code": 0, "label": label, "icon": icon, "max": hi,
                    "min": lo, "rain": rain, "wind": wind, "verdict": verdict, "reason": reason})
    return {"type": "weather", "place": place, "country": "IN", "trip": trip, "when": None,
            "current": {"temp": 31, "feels": 33, "label": "Clear", "icon": "sun", "wind": 11, "humidity": 46}, "days": out}


TOPICS = ["technology", "india", "world", "politics", "business", "sports"]
_STORIES = [
    ("Open-source chip design gets a major funding push", "Sample Wire", 0.2, "A coalition of labs and startups has pooled money for open hardware, aiming to cut the cost of designing custom chips.", ["Sample Daily"]),
    ("New laptop processors promise a day of battery life", "Sample Daily", 0.6, "Early tests show the new parts idling at a fraction of last year's power draw, though real-world use will tell.", []),
    ("Researchers show a faster way to run language models on small devices", "Sample Review", 1.4, "The method trims memory use by half without a visible drop in answer quality, according to the paper.", ["Sample Wire", "Sample Times"]),
    ("Cybersecurity teams warn of a fresh wave of phishing emails", "Sample Times", 2.5, "Messages pretending to be from delivery firms are carrying links that steal sign-in details.", []),
    ("Startup unveils a pocket-sized translator that works offline", "Sample Wire", 3.1, "The device handles twelve languages without a connection and costs less than a mid-range phone.", []),
    ("Cloud outage briefly slows popular apps across the region", "Sample Daily", 5.0, "Engineers rolled back a faulty update; most services were back within an hour.", ["Sample Review"])]


def _story(i: int, prefix: str, topic_tag: str = "") -> dict:
    title, source, hours, summary, also = _STORIES[i % len(_STORIES)]
    age = f"{int(hours * 60)} min ago" if hours < 1 else f"{int(hours)} h ago"
    return {"id": f"{prefix}-{i}", "title": (f"[{topic_tag}] " if topic_tag else "") + title, "summary": summary, "source": source,
            "hours": hours, "age": age, "link": "", "also": also, "published": ""}


def news(topic: str | None = None) -> dict:
    topic = topic or "technology"
    tag = "" if topic == "technology" else topic
    return {"type": "news", "topic": topic, "topics": TOPICS, "items": [_story(i, topic, tag) for i in range(6)]}


def digest() -> dict:
    return {"type": "digest", "topics": TOPICS,
            "sections": [{"topic": t, "items": [_story(2 * k + j, t, t) for j in range(2)]} for k, t in enumerate(["world", "india", "politics", "technology", "business", "sports"])]}


def deep(subject: str = "Global cloud outage") -> dict:
    lead = {**_story(5, "deep"), "title": "Global cloud outage enters a second day as engineers restore services region by region",
            "source": "Sample Daily", "hours": 0.4, "age": "24 min ago", "also": ["Sample Wire", "Sample Times", "Sample Review"],
            "summary": "A faulty update knocked out email and messaging for millions of users.",
            "paragraphs": ["Engineers began restoring services on Friday after a faulty configuration change cascaded through the provider's network, taking email, chat and storage offline for millions of customers across more than seventy countries.",
                           "The company says recovery is gradual and that some customers may still see delays. A full explanation will follow once the review is complete."]}
    others = [{**_story(i, "deep"), "id": f"deep-{i}"} for i in range(1, 5)]
    return {"type": "deepdive", "subject": subject, "lead": lead, "items": others,
            "sources": ["Sample Daily", "Sample Wire", "Sample Times", "Sample Review"]}


def markets() -> dict:
    from ..skills import markets as m

    indices = [_quote("^NSEI", "Nifty 50", 24800, 0.12, 1), _quote("^BSESN", "Sensex", 81000, 0.10, 2)]
    stocks = [_quote("RELIANCE.NS", "Reliance", 1250, 0.14, 3), _quote("TCS.NS", "TCS", 3100, -0.12, 4),
              _quote("INFY.NS", "Infosys", 1580, 0.01, 5), _quote("HDFCBANK.NS", "HDFC Bank", 880, 0.18, 6)]
    level, line = m.mood(indices, stocks)
    return {"type": "markets", "asked": False, "indices": indices, "stocks": stocks, "mood": level, "summary": line}


def calendar_week():
    """A made-up week for the calendar panel (no real person's calendar)."""
    from datetime import date, timedelta

    plan = [[("10:00", "Physics lab", "class"), ("", "DBMS assignment due", "deadline"), ("16:30", "Doctor visit", "appointment")],
            [("09:00", "Team stand-up", "meeting"), ("14:00", "ML quiz", "exam")], [("", "Sam's birthday", "birthday")],
            [("11:00", "Project review", "meeting"), ("15:00", "Library", "task"), ("18:00", "Gym", "other"), ("20:00", "Call home", "task")],
            [], [("", "Festival holiday", "festival")], [("10:00", "Brunch with friends", "other")]]
    today = date.today()
    days = [{"date": (today + timedelta(days=i)).isoformat(), "dow": (today + timedelta(days=i)).strftime("%a"), "day": (today + timedelta(days=i)).day,
             "today": i == 0, "items": [{"time": t, "title": n, "kind": k, "cal": "University" if k in ("class", "deadline", "exam") else "Personal"}
                                         for t, n, k in plan[i]]} for i in range(7)]
    return {"configured": True, "days": days, "sources": ["University", "Personal"], "problems": [],
            "due": [{"title": "DBMS assignment", "day": "today"}, {"title": "ML quiz", "day": "tomorrow"}]}


def providers() -> dict:
    return {"weather": lambda place=None, **_: weather(place or "Vadodara"),
            "news": lambda topic=None, **_: news(topic),
            "digest": lambda **_: digest(),
            "markets": lambda **_: markets(),
            "calendar": lambda **_: calendar_week()}


def script(hud: Hud, loop: bool = True):
    """Plays a short, repeatable conversation so every state and sheet can be seen."""
    def say(text, pause=1.6):
        hud.publish("state", {"orb": "speaking"})
        hud.publish("emit", {"state": "jarvis", "detail": text})
        time.sleep(pause)
        hud.publish("state", {"orb": "ready"})

    def heard(text, pause=1.0):
        hud.publish("emit", {"state": "heard", "detail": f"{text}   (understood in 0.7s)"})
        hud.publish("state", {"orb": "thinking", "detail": "working it out"})
        time.sleep(pause)

    time.sleep(2.5)
    while True:
        hud.publish("state", {"orb": "sleeping"})
        time.sleep(3)
        hud.publish("emit", {"state": "wake", "detail": "hey_jarvis, score 0.93"})
        hud.publish("state", {"orb": "listening"})
        say("Yes?", 1.0)
        hud.publish("state", {"orb": "listening"})
        time.sleep(2)
        heard("What's the weather for the next five days? Can I plan a trip?")
        hud.publish("briefing", {**weather(trip=True)})
        say("For Vadodara, Friday, Saturday and Tuesday look good for a trip. Avoid Sunday: rain likely.", 6)
        time.sleep(4)
        hud.publish("state", {"orb": "listening"})
        time.sleep(2)
        heard("What's the news?")
        hud.publish("loading", {"what": "the news"})
        say("One moment while I collect the headlines.", 3)
        d = digest()
        hud.publish("briefing", d)
        for sec in d["sections"][:3]:
            for s in sec["items"]:
                hud.publish("focus", {"id": s["id"]})
                say(f"{s['title']}. {s['summary']}", 4)
        hud.publish("focus", {"id": None})
        time.sleep(3)
        heard("Tell me more about the first one")
        hud.publish("loading", {"what": "digging deeper"})
        say("Looking into it now.", 3)
        hud.publish("briefing", deep())
        hud.publish("focus", {"id": "deep-0"})
        say("Engineers began restoring services on Friday after a faulty configuration change cascaded through the network.", 5)
        hud.publish("focus", {"id": "deep-2"})
        say("Sample Times: Cybersecurity teams warn of a fresh wave of phishing emails.", 4)
        hud.publish("focus", {"id": None})
        time.sleep(4)
        hud.publish("state", {"orb": "listening"})
        time.sleep(2)
        heard("How is the stock market doing?")
        hud.publish("loading", {"what": "markets"})
        time.sleep(1.5)
        mk = markets()
        hud.publish("briefing", mk)
        for q in mk["indices"] + mk["stocks"]:
            hud.publish("focus", {"id": q["symbol"]})
            say(q["analysis"], 5)
        hud.publish("focus", {"id": None})
        time.sleep(4)
        hud.publish("state", {"orb": "listening"})
        time.sleep(2)
        heard("How long does it take to get to Goa?")
        hud.publish("travel", {"origin": "Vadodara", "destination": "Goa", "km": 880, "car": 16.0, "flight": 2.1, "bike": 59.0, "walk": 176.0})
        say("About 880 kilometres. A flight takes around two hours, by car about sixteen.", 5)
        hud.publish("choices", {"title": "Which Chrome profile?", "items": ["Main", "GSFC University", "Work", "Study", "Personal", "Projects"]})
        say("Which Chrome profile?", 4)
        time.sleep(6)
        hud.publish("choices", {"items": []})
        if not loop:
            return
        say("Opening directions to Goa.", 2)
        time.sleep(18)


def run_demo(port: int = 8765, theme: str = "arc", open_window: bool = True, loop: bool = True):
    hud = Hud(port=port, theme=theme, providers=providers(),
              config={"home": "Vadodara", "user": "C", "topics": TOPICS,
                      "voice": "bm_lewis", "brain": "qwen3:4b-instruct", "wake": "hey_jarvis"})
    url = hud.start()
    print(f"JARVIS screen demo (made-up data) at {url}   (Ctrl+C to stop)")
    if open_window:
        from pathlib import Path

        from ..settings import ROOT

        hud.open_window(Path(ROOT) / "data" / "hud-profile")
    threading.Thread(target=script, args=(hud, loop), daemon=True).start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        hud.stop()
