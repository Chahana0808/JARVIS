"""Share prices and indices from Yahoo's public chart feed (free, no key, unofficial: it can break), and a plain-language
technical read of them. Only the symbols (or a company name, for the search) are sent.
Symbols, names and spoken aliases live in config/briefings.yaml.

The "read" is simple arithmetic on recent prices (averages, momentum, ranges). It describes what the chart is doing;
it is not a prediction and not financial advice.
"""
import json
import statistics
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=6mo&interval=1d"
_SEARCH = "https://query2.finance.yahoo.com/v1/finance/search?q={q}&quotesCount=6&newsCount=0"
_CURRENCY_WORDS = {"USD": "dollars", "EUR": "euros", "GBP": "pounds", "JPY": "yen", "INR": "rupees", "AUD": "Australian dollars",
                   "CAD": "Canadian dollars", "CNY": "yuan", "HKD": "Hong Kong dollars"}


def fetch_json(url: str, timeout: float = 8.0) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=timeout) as r:
        return json.load(r)


# ------------------------------------------------------------------ the numbers
def sma(values: list[float], n: int) -> float | None:
    return round(sum(values[-n:]) / n, 2) if len(values) >= n else None


def rsi(values: list[float], n: int = 14) -> float | None:
    """Relative strength index (Wilder): 0 to 100; above 70 is stretched upwards, below 30 stretched downwards."""
    if len(values) <= n:
        return None
    gains = losses = 0.0
    for a, b in zip(values[:n], values[1:n + 1]):
        gains, losses = gains + max(b - a, 0), losses + max(a - b, 0)
    avg_gain, avg_loss = gains / n, losses / n
    for a, b in zip(values[n:], values[n + 1:]):
        avg_gain = (avg_gain * (n - 1) + max(b - a, 0)) / n
        avg_loss = (avg_loss * (n - 1) + max(a - b, 0)) / n
    if avg_loss == 0:
        return 100.0
    return round(100 - 100 / (1 + avg_gain / avg_loss), 1)


def _pct(now: float, then: float | None) -> float | None:
    return round((now - then) / then * 100, 2) if then else None


def analyse(closes: list[float], price: float, high52: float | None = None, low52: float | None = None) -> dict:
    """Averages, momentum and ranges from the daily closes."""
    s20, s50 = sma(closes, 20), sma(closes, 50)
    out = {"sma20": s20, "sma50": s50, "rsi": rsi(closes),
           "ret5": _pct(price, closes[-6]) if len(closes) > 5 else None,
           "ret20": _pct(price, closes[-21]) if len(closes) > 20 else None,
           "ret60": _pct(price, closes[-61]) if len(closes) > 60 else None,
           "high20": round(max(closes[-20:]), 2) if closes else None, "low20": round(min(closes[-20:]), 2) if closes else None}
    daily = [(b - a) / a * 100 for a, b in zip(closes[-21:], closes[-20:]) if a]
    out["volatility"] = round(statistics.pstdev(daily), 2) if len(daily) > 5 else None          # typical daily swing, %
    if high52 and low52 and high52 > low52:
        out["range_pos"] = round((price - low52) / (high52 - low52) * 100)                      # 0 = at the 52-week low
        out["from_high"] = _pct(price, high52)
    if s20 and s50:
        out["trend"] = ("up" if price > s20 > s50 else "down" if price < s20 < s50 else "mixed")
    elif s20:
        out["trend"] = "up" if price > s20 else "down"
    else:
        out["trend"] = "mixed"
    return out


def quote(symbol: str, names: dict | None = None, fetch=fetch_json) -> dict | None:
    """Everything the screen and the spoken read need for one symbol, or None if unavailable.
    "Change" is against the previous trading day (not against months ago)."""
    try:
        result = fetch(_URL.format(symbol=urllib.parse.quote(symbol)))["chart"]["result"][0]
        meta = result["meta"]
        stamps = result.get("timestamp") or []
        raw = result["indicators"]["quote"][0]["close"]
        pairs = [(stamps[i] if i < len(stamps) else None, c) for i, c in enumerate(raw) if c is not None]
        closes = [c for _, c in pairs]
        price = meta.get("regularMarketPrice") or closes[-1]
        previous = closes[-2] if len(closes) >= 2 else meta.get("chartPreviousClose") or price
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None
    change = price - previous
    pct = change / previous * 100 if previous else 0.0
    dates = [datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d") if t else "" for t, _ in pairs]
    out = {"symbol": symbol,
           "name": (names or {}).get(symbol) or (meta.get("shortName") if not symbol.startswith("^") else None)
                   or symbol.replace(".NS", "").replace("^", ""),
           "price": round(price, 2), "change": round(change, 2), "pct": round(pct, 2), "up": change >= 0,
           "closes": [round(c, 2) for c in closes[-30:]], "history": [round(c, 2) for c in closes[-130:]],
           "dates": dates[-130:], "currency": meta.get("currency", ""),
           "day_high": meta.get("regularMarketDayHigh"), "day_low": meta.get("regularMarketDayLow"),
           "volume": meta.get("regularMarketVolume"), "high52": meta.get("fiftyTwoWeekHigh"), "low52": meta.get("fiftyTwoWeekLow")}
    out.update(analyse(closes, price, out["high52"], out["low52"]))
    return out


def board(symbols: list[str], names: dict | None = None, fetch=fetch_json) -> list[dict]:
    """Quotes for several symbols at once (fetched in parallel), skipping any that fail."""
    with ThreadPoolExecutor(max_workers=6) as pool:
        quotes = list(pool.map(lambda s: quote(s, names, fetch), symbols))
    return [q for q in quotes if q]


def find_symbols(text: str, aliases: dict) -> list[str]:
    """Symbols for the stock names in what you said ("how is Reliance and TCS doing")."""
    text = " " + " ".join(text.lower().replace("&", " and ").replace("'", "").split()) + " "
    found = []
    for name in sorted(aliases, key=len, reverse=True):          # "hdfc bank" before "hdfc"
        key = f" {name.lower()} "
        if key in text and aliases[name] not in found:
            found.append(aliases[name])
            text = text.replace(key, " ")
    return found


def lookup(name: str, fetch=fetch_json) -> tuple[str, str] | None:
    """(symbol, company name) for a company the aliases don't know ("apple" -> AAPL), by Yahoo's search.
    Shares and indices only; Indian exchanges are preferred when the name exists there."""
    try:
        hits = fetch(_SEARCH.format(q=urllib.parse.quote(name))).get("quotes", [])
    except (OSError, ValueError):
        return None
    hits = [h for h in hits if h.get("quoteType") in ("EQUITY", "INDEX", "ETF") and h.get("symbol")]
    if not hits:
        return None
    indian = [h for h in hits if str(h["symbol"]).endswith((".NS", ".BO"))]
    best = (indian or hits)[0]
    return best["symbol"], best.get("shortname") or best.get("longname") or best["symbol"]


# ------------------------------------------------------------------ words
def _num(value: float | None, decimals: int | None = None) -> str:
    """1,340 / 804 / 354.88 (no useless '.00', since it is read aloud)."""
    if value is None:
        return ""
    if decimals is None:
        decimals = 0 if abs(value) >= 1000 else 2
    text = f"{value:,.{decimals}f}"
    return text[:-3] if text.endswith(".00") else text


def _money(q: dict) -> str:
    """'1,340' for indices and rupee shares, '230.45 dollars' for the rest."""
    word = "" if q["symbol"].startswith("^") else _CURRENCY_WORDS.get(q.get("currency", ""), "")
    return f"{_num(q['price'])}{' ' + word if word and word != 'rupees' else ''}"


def _move(pct: float | None, flat: str = "flat") -> str:
    if pct is None:
        return ""
    if abs(pct) < 0.05:
        return flat
    return f"{'up' if pct > 0 else 'down'} {abs(pct):.1f} percent"


def spoken(quotes: list[dict], limit: int = 3) -> str:
    """'Nifty 50 is up 0.4 percent at 25,094. Sensex is down 0.1 percent at 81,332.'"""
    if not quotes:
        return ""
    parts = []
    for q in quotes[:limit]:
        move = _move(q["pct"], "unchanged")
        parts.append(f"{q['name']} is {move} at {_money(q)}." if move != "unchanged" else f"{q['name']} is unchanged at {_money(q)}.")
    return " ".join(parts)


def _rsi_words(value: float | None) -> str:
    if value is None:
        return ""
    if value >= 70:
        return f"The RSI is {value:.0f}, which is stretched on the upside, so a breather or pullback would not be a surprise."
    if value <= 30:
        return f"The RSI is {value:.0f}, which is stretched on the downside, so a bounce is possible."
    if value >= 55:
        return f"The RSI is {value:.0f}: momentum is healthy."
    if value <= 45:
        return f"The RSI is {value:.0f}: momentum is soft."
    return f"The RSI is {value:.0f}: momentum is neutral."


def narrate(q: dict, brief: bool = False) -> str:
    """A few sentences on what one chart is doing."""
    name, today = q["name"], _move(q["pct"], "flat")
    parts = [f"{name} is at {_money(q)}, {today} today." if today != "flat" else f"{name} is at {_money(q)}, flat today."]
    month, week = q.get("ret20"), q.get("ret5")
    if month is not None:
        parts.append(f"Over the past month it is {_move(month, 'unchanged')}" + (f", and {_move(week, 'unchanged')} over the past week." if week is not None else "."))
    s20, s50 = q.get("sma20"), q.get("sma50")
    trend = q.get("trend")
    if s20 and s50:
        side20 = "above" if q["price"] > s20 else "below"
        side50 = "above" if q["price"] > s50 else "below"
        verdict = {"up": "so the trend is up.", "down": "so the trend is down.",
                   "mixed": "so the picture is mixed."}[trend]
        parts.append(f"It trades {side20} its 20-day average of {_num(s20)} and {side50} its 50-day average of {_num(s50)}, {verdict}")
    if brief:
        return " ".join(parts[:3])
    parts.append(_rsi_words(q.get("rsi")))
    if q.get("from_high") is not None and q.get("range_pos") is not None:
        if q["from_high"] >= -1:
            parts.append("It is at or near its 52-week high.")
        elif q["range_pos"] <= 10:
            parts.append("It is close to its 52-week low.")
        else:
            parts.append(f"It is {abs(q['from_high']):.0f} percent below its 52-week high.")
    high, low = q.get("high20"), q.get("low20")
    if high and low and s20:
        if trend == "up":
            parts.append(f"A close above the recent high of {_num(high)} would extend the move; slipping below its 20-day average near {_num(s20)} would weaken the picture.")
        elif trend == "down":
            parts.append(f"A recovery above its 20-day average near {_num(s20)} would be the first sign of strength; a close below the recent low of {_num(low)} would extend the fall.")
        else:
            parts.append(f"It has been moving between about {_num(low)} and {_num(high)}; a close outside that range would set the next direction.")
    return " ".join(p for p in parts if p)


def mood(indices: list[dict], stocks: list[dict]) -> tuple[str, str]:
    """('positive' | 'negative' | 'mixed' | 'cautious', one sentence) for the market as a whole."""
    leaders = indices or stocks
    if not leaders:
        return "mixed", ""
    ups = sum(1 for q in leaders if q["trend"] == "up")
    downs = sum(1 for q in leaders if q["trend"] == "down")
    today_up = sum(1 for q in leaders if q["up"])
    breadth = (sum(1 for q in stocks if q["up"]), len(stocks)) if stocks else None
    if ups == len(leaders) and today_up == len(leaders):
        level, line = "positive", "The broad picture is positive: the main indices are rising and above their averages."
    elif downs == len(leaders):
        level, line = "negative", "The broad picture is weak: the main indices are below their averages."
    elif ups == len(leaders) and today_up < len(leaders):
        level, line = "cautious", "The trend is still up, but today is lower, so this looks like a breather, not a reversal."
    else:
        level, line = "mixed", "The picture is mixed: the indices are not pointing the same way."
    if breadth:
        line += f" On your list, {breadth[0]} of {breadth[1]} shares {'is' if breadth[0] == 1 else 'are'} higher today."
    return level, line


def _verdict(q: dict) -> str:
    """What a chart adds up to, in one short sentence: the trend, and whether it looks stretched or oversold."""
    trend, rsi = q.get("trend"), q.get("rsi")
    base = {"up": "The trend is up", "down": "The trend is down", "mixed": "The picture is mixed"}.get(trend or "")
    if rsi is not None and rsi >= 70:
        return (f"{base}, but it" if base else "It") + " looks stretched, so a breather would not be a surprise."
    if rsi is not None and rsi <= 30:
        return (f"{base}, though it" if base else "It") + " looks oversold, so a bounce is possible."
    if base:
        extra = (" and momentum is healthy" if trend == "up" and rsi is not None and rsi >= 55
                 else " and momentum is soft" if trend == "down" and rsi is not None and rsi <= 45 else "")
        return f"{base}{extra}."
    return ""


def headline(q: dict, detail: int = 1) -> str:
    """A short spoken read of one chart (the screen has the full analysis). detail 0: one sentence (price, today, the
    month); 1: plus what it adds up to (trend and momentum); 2: plus the level to watch. Written to avoid words the
    "stop" listener acts on (pause, quiet, enough...), since JARVIS's own voice reaches his microphone."""
    today = _move(q["pct"], "flat")
    line = f"{q['name']} is at {_money(q)}, " + (f"{today} today" if today != "flat" else "flat today")
    month = q.get("ret20")
    if month is not None and abs(month) >= 0.05:
        opposite = q["pct"] is not None and abs(q["pct"]) >= 0.05 and (month > 0) != (q["pct"] > 0)
        line += f"{', though' if opposite else ', and'} {_move(month)} over the month"
    line += "."
    if detail < 1:
        return line
    verdict = _verdict(q)
    if verdict:
        line += " " + verdict
    if detail >= 2:
        trend = q.get("trend")
        high, low, s20 = q.get("high20"), q.get("low20"), q.get("sma20")
        if high and s20 and trend == "up":
            line += f" A close above {_num(high)} would extend the move; a slip below {_num(s20)} would weaken it."
        elif low and s20 and trend == "down":
            line += f" A recovery above {_num(s20)} would be the first sign of strength; a close below {_num(low)} would extend the fall."
        elif high and low:
            line += f" It has been moving between {_num(low)} and {_num(high)}, and a move outside that range would set the next direction."
    return line


def overview(indices: list[dict], stocks: list[dict]) -> list[dict]:
    """The spoken market summary as passages [{'say', 'focus'}]: the overall mood, one short read per index, and the
    strongest and weakest share on the list. Brief on purpose: every chart and its full analysis are on the screen."""
    level, line = mood(indices, stocks)
    script = [{"say": line, "focus": None}] if line else []
    seen = ""
    for q in indices:
        said = headline(q, 1)
        verdict = _verdict(q)
        if verdict and verdict == seen:                    # the second index says the same: don't repeat it word for word
            said = headline(q, 0) + " It tells the same story."
        seen = verdict or seen
        script.append({"say": said, "focus": q["symbol"]})
    if stocks:
        ranked = sorted(stocks, key=lambda q: q["pct"], reverse=True)
        best, worst = ranked[0], ranked[-1]
        lead = (f"{best['name']} is the strongest today, {_move(best['pct'])}" if best["pct"] > 0.05 else
                f"{best['name']} held up best, {_move(best['pct'], 'flat on the day')}")
        tail = (f"{worst['name']} the weakest, {_move(worst['pct'])}" if worst["pct"] < -0.05 else
                f"{worst['name']} the slowest, {_move(worst['pct'], 'flat')}")
        script.append({"say": f"On your watchlist, {lead}, and {tail}." if best is not worst else
                              f"On your watchlist, {best['name']} is {_move(best['pct'], 'flat')} today.", "focus": best["symbol"]})
    return script
