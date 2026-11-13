"""Share prices and indices from Yahoo's public chart feed (free, no key, unofficial: it can break).
Only the symbols are sent. Symbols, names and spoken aliases live in config/briefings.yaml."""
import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1mo&interval=1d"


def fetch_json(url: str, timeout: float = 8.0) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=timeout) as r:
        return json.load(r)


def quote(symbol: str, names: dict | None = None, fetch=fetch_json) -> dict | None:
    """{'symbol', 'name', 'price', 'change', 'pct', 'up', 'closes': [..30 days..]} or None if unavailable.
    "Change" is against the previous trading day (not against a month ago)."""
    try:
        result = fetch(_URL.format(symbol=urllib.parse.quote(symbol)))["chart"]["result"][0]
        closes = [c for c in result["indicators"]["quote"][0]["close"] if c is not None]
        price = result["meta"].get("regularMarketPrice") or closes[-1]
        previous = closes[-2] if len(closes) >= 2 else result["meta"].get("chartPreviousClose") or price
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None
    change = price - previous
    pct = change / previous * 100 if previous else 0.0
    return {"symbol": symbol, "name": (names or {}).get(symbol, symbol.replace(".NS", "").replace("^", "")),
            "price": round(price, 2), "change": round(change, 2), "pct": round(pct, 2), "up": change >= 0,
            "closes": [round(c, 2) for c in closes[-30:]]}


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


def _price(value: float) -> str:
    return f"{value:,.0f}" if value >= 1000 else f"{value:,.2f}"


def spoken(quotes: list[dict], limit: int = 3) -> str:
    """'Nifty 50 is up 0.4 percent at 25,094. Sensex is down 0.1 percent at 81,332.'"""
    if not quotes:
        return ""
    parts = []
    for q in quotes[:limit]:
        direction = "up" if q["up"] else "down"
        parts.append(f"{q['name']} is {direction} {abs(q['pct']):.1f} percent at {_price(q['price'])}.")
    return " ".join(parts)
