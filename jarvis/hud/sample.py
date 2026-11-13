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
    closes = _closes(start, drift, seed)
    change = closes[-1] - closes[-2]
    return {"symbol": symbol, "name": name, "price": closes[-1], "change": round(change, 2),
            "pct": round(change / closes[-2] * 100, 2), "up": change >= 0, "closes": closes}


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


def news(topic: str | None = None) -> dict:
    topic = topic or "technology"
    heads = [("Open-source chip design gets a major funding push", "Sample Wire", "12 min ago"),
             ("New laptop processors promise a day of battery life", "Sample Daily", "35 min ago"),
             ("Researchers show a faster way to run language models on small devices", "Sample Review", "1 h ago"),
             ("Cybersecurity teams warn of a fresh wave of phishing emails", "Sample Times", "2 h ago"),
             ("Startup unveils a pocket-sized translator that works offline", "Sample Wire", "3 h ago"),
             ("Cloud outage briefly slows popular apps across the region", "Sample Daily", "5 h ago")]
    return {"type": "news", "topic": topic, "topics": ["technology", "india", "world", "business", "sports"],
            "items": [{"title": f"{t}" if topic == "technology" else f"[{topic}] {t}", "source": s, "age": a, "link": ""} for t, s, a in heads]}


def markets() -> dict:
    return {"type": "markets", "asked": False,
            "indices": [_quote("^NSEI", "Nifty 50", 24800, 0.03, 1), _quote("^BSESN", "Sensex", 81000, 0.025, 2)],
            "stocks": [_quote("RELIANCE.NS", "Reliance", 1450, 0.02, 3), _quote("TCS.NS", "TCS", 3100, -0.03, 4),
                       _quote("INFY.NS", "Infosys", 1580, 0.01, 5), _quote("HDFCBANK.NS", "HDFC Bank", 1000, 0.04, 6)]}


def providers() -> dict:
    return {"weather": lambda place=None, **_: weather(place or "Vadodara"),
            "news": lambda topic=None, **_: news(topic),
            "markets": lambda **_: markets()}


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
        heard("Latest news on technology")
        hud.publish("briefing", {**news()})
        say("In technology: Open-source chip design gets a major funding push. New laptop processors promise a day of battery life.", 7)
        time.sleep(4)
        hud.publish("state", {"orb": "listening"})
        time.sleep(2)
        heard("How is the stock market doing?")
        hud.publish("briefing", {**markets()})
        say("Nifty 50 is up 0.4 percent at 24,980. Sensex is up 0.3 percent at 81,500.", 6)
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
    hud = Hud(port=port, theme=theme, providers=providers(), config={"home": "Vadodara", "user": "C",
                                                                      "topics": ["technology", "india", "world", "business", "sports"]})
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
