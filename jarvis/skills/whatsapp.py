"""WhatsApp (Phase 6, part 3): what is unread and from whom, reading a chat aloud, and writing a reply that is sent only after
C's spoken yes. It works on the WhatsApp desktop app's window the way C does: it looks (a picture, read by Windows' text reader
and a small digit reader, and deleted at once) and then, only when asked, clicks and types through `hands.py`.

  badges_in_bmp()    the green unread badges in a picture, and the number inside each (read by shape: Windows' text reader
                     cannot read a lone digit)
  chat_rows()        the chat list: name, last message, time, unread count, group or person
  chat_view()        the open chat: title, who said what, where the "unread" divider is, the box where a message is typed
  match_name()       "Sam" -> the chat called "Samantha Lee"
  Messenger          overview / open / read / draft / send, with the checks that make sending safe
  build_page()       a made-up WhatsApp window (used by the dry run and by the tests)

Nothing is kept: the log records counts, never names or messages. The layout rules were measured on C's own window (chat list
about 30% of the width, rows 95 px apart, the time at the right of each name, the unread badge under the time).
"""
import re
import statistics
import struct
import time

from rapidfuzz import fuzz

from . import hands as hands_module

APP_EXES = {"whatsapproot", "whatsapp"}


class WhatsAppError(Exception):
    """kind: not_open | no_list | no_front | not_found | ambiguous | no_composer | changed | cannot_type"""

    def __init__(self, kind: str, detail: str = "", options: list[str] | None = None):
        super().__init__(detail or kind)
        self.kind = kind
        self.options = options or []


# ------------------------------------------------------------------ reading the unread badges by shape
_GRID_H, _GRID_W = 16, 12
_templates: list | None = None


def _render(ch: str, px: int, weight: int):
    """How Windows draws one character in Segoe UI (the font WhatsApp uses on Windows): ink coverage 0..1 of its bounding box."""
    import ctypes

    import numpy as np

    gdi32 = ctypes.windll.gdi32
    for name in ("CreateCompatibleDC", "CreateFontW", "SelectObject", "CreateDIBSection"):
        getattr(gdi32, name).restype = ctypes.c_void_p
    w, h = px * 3, px * 2
    hdc = gdi32.CreateCompatibleDC(None)
    font = gdi32.CreateFontW(-px, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 4, 0, "Segoe UI")
    info = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = ctypes.c_void_p()
    bitmap = gdi32.CreateDIBSection(ctypes.c_void_p(hdc), info, 0, ctypes.byref(bits), None, 0)
    old_bitmap = gdi32.SelectObject(ctypes.c_void_p(hdc), ctypes.c_void_p(bitmap))
    old_font = gdi32.SelectObject(ctypes.c_void_p(hdc), ctypes.c_void_p(font))
    try:
        gdi32.SetBkColor(ctypes.c_void_p(hdc), 0)
        gdi32.SetTextColor(ctypes.c_void_p(hdc), 0xFFFFFF)
        gdi32.TextOutW(ctypes.c_void_p(hdc), px // 2, px // 4, ch, 1)
        raw = ctypes.string_at(bits, w * h * 4)
    finally:
        gdi32.SelectObject(ctypes.c_void_p(hdc), ctypes.c_void_p(old_font))
        gdi32.SelectObject(ctypes.c_void_p(hdc), ctypes.c_void_p(old_bitmap))
        gdi32.DeleteObject(ctypes.c_void_p(font))
        gdi32.DeleteObject(ctypes.c_void_p(bitmap))
        gdi32.DeleteDC(ctypes.c_void_p(hdc))
    arr = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 4)[..., :3].astype(float).mean(axis=2) / 255.0
    ys, xs = np.nonzero(arr > 0.15)
    return arr[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _normalise(ink):
    """A glyph scaled to a fixed height (keeping its proportions), centred on a small grid, as a unit vector."""
    import numpy as np
    from scipy import ndimage

    h, w = ink.shape
    new_w = max(1, min(_GRID_W, int(round(w * _GRID_H / h))))
    resized = ndimage.zoom(ink, (_GRID_H / h, new_w / w), order=1)[:_GRID_H, :new_w]
    canvas = np.zeros((_GRID_H, _GRID_W))
    x0 = (_GRID_W - resized.shape[1]) // 2
    canvas[:resized.shape[0], x0:x0 + resized.shape[1]] = resized
    v = canvas.flatten()
    v -= v.mean()
    n = np.linalg.norm(v)
    return v / n if n else v


def _digit_templates() -> list:
    global _templates
    if _templates is None:
        built = []
        try:
            for px in (10, 11, 12, 13, 14):
                for weight in (400, 600, 700):
                    for ch in "0123456789+":
                        built.append((ch, _normalise(_render(ch, px, weight))))
        except Exception:                                        # no Windows fonts here: counts stay unknown, nothing breaks
            built = []
        _templates = built
    return _templates


def classify_glyph(ink) -> tuple[str, float]:
    """The digit (or +) a small glyph looks most like, and how well it matches (1.0 = identical)."""
    templates = _digit_templates()
    if not templates or ink.size == 0:
        return "?", 0.0
    v = _normalise(ink)
    best = max(((float(v @ t), ch) for ch, t in templates))
    return best[1], best[0]


def read_badge_text(ink) -> tuple[int | None, bool]:
    """The number in a badge from its ink map (0..1, digits light on nothing): (count or None, ends with +)."""
    import numpy as np

    on = (ink > 0.3).any(axis=0)
    segments, start = [], None
    for x, flag in enumerate(on):
        if flag and start is None:
            start = x
        if start is not None and (not flag or x == len(on) - 1):
            segments.append((start, x + 1 if flag else x))
            start = None
    if not segments:
        return None, False
    rows = np.nonzero((ink > 0.3).any(axis=1))[0]
    height = max(int(rows.max() - rows.min() + 1), 1)
    expected = max(0.6 * height, 3.0)
    pieces = []
    for a, z in segments:                                        # two digits touching: cut them where they should part
        parts = max(1, int(round((z - a) / expected))) if (z - a) > 1.45 * expected else 1
        step = (z - a) / parts
        pieces += [(int(a + i * step), int(a + (i + 1) * step)) for i in range(parts)]
    text, worst = "", 1.0
    for a, z in pieces:
        glyph = ink[:, a:z]
        gy = np.nonzero((glyph > 0.3).any(axis=1))[0]
        if not len(gy):
            continue
        ch, score = classify_glyph(glyph[gy.min():gy.max() + 1])
        text += ch
        worst = min(worst, score)
    plus = text.endswith("+")
    digits = text.rstrip("+")
    if worst < 0.55 or not digits.isdigit():
        return None, plus
    return int(digits), plus


def find_badges(pixels) -> list[dict]:
    """The green unread badges in the left part of a picture (`pixels`: top-down BGRA array). Each: {x0, y0, x1, y1, count, plus}.
    count is None when the number could not be read."""
    import numpy as np
    from scipy import ndimage

    height, width = pixels.shape[:2]
    area = pixels[:, :max(int(width * 0.45), 1)].astype(int)
    b, g, r = area[..., 0], area[..., 1], area[..., 2]
    green = (g > r + 50) & (g > b + 20) & (g > 120)
    labels, count = ndimage.label(green)
    found = []
    for i, box in enumerate(ndimage.find_objects(labels), start=1):
        ys, xs = box
        bh, bw = ys.stop - ys.start, xs.stop - xs.start
        mask = labels[box] == i
        if not (12 <= bw <= 48 and 12 <= bh <= 40 and mask.sum() / (bh * bw) > 0.40 and bw / bh < 3.5):
            continue
        lum = area[box][..., :3].mean(axis=2)
        fill = float(np.median(lum[mask]))
        inner = ndimage.binary_erosion(ndimage.binary_fill_holes(mask), iterations=2)
        diff = np.abs(lum - fill) * inner
        peak = float(diff.max())
        number, plus = (None, False)
        if peak > 40:
            number, plus = read_badge_text(np.clip(diff / peak, 0, 1))
        found.append({"x0": int(xs.start), "y0": int(ys.start), "x1": int(xs.stop), "y1": int(ys.stop), "count": number, "plus": plus})
    return sorted(found, key=lambda badge: (badge["y0"], badge["x0"]))


def badges_in_bmp(data: bytes, width: int, height: int) -> list[dict]:
    """find_badges() on the temporary .bmp that screen.capture() wrote (32-bit, bottom-up)."""
    import numpy as np

    try:
        pixels = np.frombuffer(data[54:54 + width * height * 4], dtype=np.uint8).reshape(height, width, 4)[::-1]
        return find_badges(pixels)
    except Exception:                                            # a picture that cannot be analysed just has no badges
        return []


# ------------------------------------------------------------------ the chat list
TIME_RE = re.compile(r"^(?:\d{1,2}[:.]\d{2}\s?(?:am|pm)?|yesterday|today|(?:mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)(?:day|sday|nesday|rsday|urday)?"
                     r"|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})$", re.I)
_GROUP_PREVIEW = re.compile(r"^(?:~\s*)?(?P<who>(?:[^\W\d_]|\+\d)[\w.'’-]*(?: [\w.'’-]+){0,3}):\s+\S")
# Messages WhatsApp itself writes in a group's last-message line (nobody is named in front of them).
_GROUP_SYSTEM = re.compile(r"\b(?:added you|added \S+|removed \S+|left the group|joined (?:using|via|the group|from)|"
                           r"(?:created|changed) (?:this )?(?:the )?group|changed the (?:group|subject|icon|description)|"
                           r"messages (?:to|in) this group|you were added|you're now an admin|is now an admin|"
                           r"(?:new )?members? (?:joined|added)|invite link|group (?:icon|description|name))\b", re.I)
_NOT_A_SENDER = {"http", "https", "www", "ftp"}


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _centre(line: dict) -> float:
    return line["y"] + line["h"] / 2


def is_group_preview(preview: str) -> bool:
    """A group's last message reads 'Sender: text'; a one-to-one chat's reads just the text."""
    if _GROUP_SYSTEM.search(preview or ""):
        return True
    m = _GROUP_PREVIEW.match(preview or "")
    return bool(m) and m.group("who").lower() not in _NOT_A_SENDER and not TIME_RE.match(m.group("who"))


def chat_rows(lines: list[dict], size: tuple[int, int], badges: list[dict] | None = None) -> tuple[list[dict], int]:
    """The chats listed on the left: [{name, preview, time, unread, exact, group, click}] top to bottom, and where the list ends.
    Rows are found by the time at their right; the unread badge sits under it. click is (x, y) inside the window."""
    width, height = size
    if not lines or not width:
        return [], 0
    limit = 0.42 if width >= 900 else 0.98                      # (a narrow window is one pane: the list fills it)
    times = [ln for ln in lines if TIME_RE.match(_clean(ln["t"])) and 0.06 * width <= ln["x"] <= limit * width]
    if not times:
        return [], 0
    edge = statistics.mode(round(t["r"] / 8) for t in times) * 8
    times = sorted((t for t in times if abs(t["r"] - edge) <= 14), key=lambda t: t["y"])
    pane_right = edge + 14
    gaps = [b["y"] - a["y"] for a, b in zip(times, times[1:]) if b["y"] - a["y"] > 20]
    pitch = statistics.median(gaps) if gaps else 95
    listed = [ln for ln in lines if ln["x"] >= 0.04 * width and ln["r"] <= pane_right + 12]
    badges = badges or []
    rows = []
    for t in times:
        cy = _centre(t)
        same = [ln for ln in listed if ln is not t and abs(_centre(ln) - cy) <= max(10, 0.7 * max(ln["h"], t["h"])) and ln["r"] < t["x"] - 6]
        name = _clean(" ".join(ln["t"] for ln in sorted(same, key=lambda ln: ln["x"])))
        below = [ln for ln in listed if cy + 14 <= _centre(ln) <= cy + 0.72 * pitch and ln["x"] < t["x"] - 6]
        preview = re.sub(r"^[^\w+(~]+", "", _clean(min(below, key=lambda ln: ln["y"])["t"])) if below else ""
        mine = [bd for bd in badges if bd["x0"] >= t["x"] - 70 and cy + 4 <= (bd["y0"] + bd["y1"]) / 2 <= cy + 0.9 * pitch]
        unread, exact = 0, True
        if mine:
            badge = mine[0]
            unread = badge["count"] or 1
            exact = badge["count"] is not None and not badge.get("plus")
        left = min((ln["x"] for ln in same), default=t["x"] - 300)
        rows.append({"name": name or "an unnamed chat", "preview": preview, "time": _clean(t["t"]), "unread": unread, "exact": exact,
                     "group": is_group_preview(preview), "click": (int(left + 40), int(cy + 14)),
                     "badge": (mine[0]["x1"] - mine[0]["x0"], mine[0]["y1"] - mine[0]["y0"]) if mine else None})
    return rows, int(pane_right)


def rail_unread(badges: list[dict], size: tuple[int, int]) -> int | None:
    """The number on the Chats icon in the narrow left strip: how many chats are unread (None if there is no badge or it is not
    readable)."""
    _w, height = size
    rail = [bd for bd in badges if bd["x1"] <= 110 and bd["y0"] < 0.3 * height]
    if not rail:
        return None
    badge = min(rail, key=lambda bd: bd["y0"])
    return badge["count"]


def find_search_box(lines: list[dict], size: tuple[int, int], pane_right: int) -> tuple[int, int] | None:
    """Where to click to search the chat list (the line that reads 'Search or start a new chat')."""
    for ln in lines:
        if ln["y"] < 0.25 * size[1] and ln["x"] < (pane_right or size[0]) and re.search(r"search", ln["t"], re.I):
            return int((ln["x"] + ln["r"]) / 2), int(_centre(ln))
    # With a name typed in the box the placeholder ("Search or start a new chat") is gone: the box is the line under the title.
    typed = [ln for ln in lines if 0.10 * size[1] <= ln["y"] < 0.18 * size[1] and 0.06 * size[0] <= ln["x"] < (pane_right or 0.4 * size[0])]
    if typed:
        ln = min(typed, key=lambda ln: ln["x"])
        return int((ln["x"] + ln["r"]) / 2), int(_centre(ln))
    return None


_SEARCH_SECTION = re.compile(r"^(?:contacts|groups in common|contacts and groups|messages|search results|chats in common)$", re.I)


def search_active(lines: list[dict], size: tuple[int, int], pane_right: int) -> bool:
    """True if something is typed in the chat list's search box: the list then shows search results (sections such as 'Contacts' and
    'Groups in common', or a second 'Chats' heading below the box), not C's own chats."""
    limit = pane_right or 0.42 * size[0]
    for ln in lines:
        if ln["x"] >= limit or ln["y"] < 0.15 * size[1]:
            continue
        text = _clean(ln["t"])
        if _SEARCH_SECTION.match(text) or (text.lower() == "chats" and ln["y"] > 0.18 * size[1]):
            return True
    return False


# ------------------------------------------------------------------ the open chat
_NOISE = re.compile(r"^(?:today|yesterday|type a message|search(?: or start a new chat)?|you|reply|forward|edited|delivered|read|"
                    r"(?:mon|tues?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|"
                    r"messages (?:and calls )?are end-to-end encrypted.*|\d+)$", re.I)
_DIVIDER = re.compile(r"^\d+\s+unread\s+messages?$", re.I)


_LINK = re.compile(r"https?://\S+|www\.\S+|\b[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.(?:com|in|org|net|co|io|me|app|ly|be|gl|link)\b(?:/\S*)?", re.I)


def link_summary(text: str) -> str:
    """A message that holds a web link is described, never read out letter by letter ("a link", "an Instagram reel"). The preview
    card WhatsApp draws under a link (its title, the site, the address) arrives as one message, so all of it is replaced."""
    if not _LINK.search(text or ""):
        return text
    low = text.lower()
    if "instagram" in low:
        return "an Instagram reel" if "/reel" in low or "reel" in low else "an Instagram link"
    if "youtube" in low or "youtu.be" in low:
        return "a YouTube link"
    for site, label in (("linkedin", "a LinkedIn link"), ("twitter", "a link to a tweet"), ("x.com", "a link to a post"),
                        ("facebook", "a Facebook link"), ("drive.google", "a Google Drive link"), ("docs.google", "a Google Docs link"),
                        ("meet.google", "a Google Meet link"), ("zoom", "a Zoom link"), ("github", "a GitHub link"), ("amazon", "an Amazon link"),
                        ("flipkart", "a Flipkart link"), ("maps", "a map link")):
        if site in low:
            return label
    return "a link"


def chat_view(lines: list[dict], size: tuple[int, int], pane_right: int) -> dict:
    """The open chat (the right-hand pane): {title, subtitle, group, messages: [{side, text}], unread_from, draft, composer}.
    A line sits on the right (side 'you') or on the left ('them') of the pane; the 'N unread messages' divider marks where the new
    ones start; the box at the bottom holds a message being typed (draft) and is where to click to type."""
    width, height = size
    left = (pane_right + 20) if pane_right else 0
    pane = [ln for ln in lines if ln["x"] >= left]
    pane_width = max(width - left, 1)
    head = sorted((ln for ln in pane if 0.04 * height <= ln["y"] < 0.14 * height), key=lambda ln: ln["y"])
    title = re.sub(r"^[^\w+(]+", "", _clean(head[0]["t"])) if head else ""
    subtitle = " ".join(_clean(ln["t"]) for ln in head[1:3])
    group = bool(re.search(r".+,.+,", subtitle)) and not re.search(r"\b(?:online|last seen|typing|click here)\b", subtitle, re.I)
    messages: list[list] = []                                   # [side, text, last_y, height]
    unread_from, after_divider = None, False
    for ln in pane:
        y, text = ln["y"], _clean(ln["t"])
        if y < 0.14 * height or y >= 0.92 * height or len(text) < 2:
            continue
        if _DIVIDER.match(text):
            unread_from, after_divider = len(messages), True    # (a message never runs on across the divider)
            continue
        if TIME_RE.match(text) or _NOISE.match(text):
            continue
        side = "you" if ((ln["x"] + ln["r"]) / 2 > left + 0.60 * pane_width or ln["r"] > left + 0.86 * pane_width) else "them"
        if messages and not after_divider and messages[-1][0] == side and 0 <= y - messages[-1][2] <= 2.4 * max(ln["h"], messages[-1][3], 8):
            messages[-1][1] += " " + text
            messages[-1][2], messages[-1][3] = y, ln["h"]
        else:
            messages.append([side, text, y, ln["h"]])
            after_divider = False
    bottom = [ln for ln in pane if ln["y"] >= 0.92 * height]
    box = next((ln for ln in bottom if re.match(r"type a message", _clean(ln["t"]), re.I)), None)
    draft = "" if box or not bottom else _clean(" ".join(ln["t"] for ln in sorted(bottom, key=lambda ln: (ln["y"], ln["x"]))))
    if box:
        composer = (int((box["x"] + box["r"]) / 2), int(_centre(box)))
    elif bottom:
        composer = (int(left + 0.5 * pane_width), int(statistics.median(_centre(ln) for ln in bottom)))
    else:
        composer = (int(left + 0.5 * pane_width), int(height - 0.045 * height)) if pane_right else None
    return {"title": title, "subtitle": subtitle, "group": group, "messages": [{"side": s, "text": link_summary(t)} for s, t, _y, _h in messages],
            "unread_from": unread_from, "draft": draft, "composer": composer}


def new_messages(view: dict, count: int | None = None, limit: int = 8) -> list[dict]:
    """The messages C has not read: those below the 'unread' divider, else the last `count` from the other side, else the run of
    messages from the other side at the end of the chat."""
    messages = view["messages"]
    if view["unread_from"] is not None:
        picked = [m for m in messages[view["unread_from"]:] if m["side"] == "them"]
    elif count:
        picked = [m for m in messages if m["side"] == "them"][-count:]
    else:
        picked = []
        for m in reversed(messages):
            if m["side"] == "you":
                break
            picked.append(m)
        picked.reverse()
        if not picked:
            picked = [m for m in messages if m["side"] == "them"][-3:]
    return picked[-limit:]


def parse(page: dict) -> dict:
    """Everything that can be read from one picture of the WhatsApp window."""
    lines, size, badges = page.get("raw", []), page.get("size", (0, 0)), page.get("badges", [])
    rows, pane_right = chat_rows(lines, size, badges)
    return {"rows": rows, "pane_right": pane_right, "rail": rail_unread(badges, size), "view": chat_view(lines, size, pane_right),
            "search": find_search_box(lines, size, pane_right), "search_active": search_active(lines, size, pane_right),
            "origin": tuple(page.get("origin", (0, 0))), "size": size, "lines": lines}


# ------------------------------------------------------------------ names
def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", (text or "").lower()).split())


def _skeleton(text: str) -> str:
    """The consonants of a word, doubled letters folded ('pooja' and 'puja' -> 'pj')."""
    letters = re.sub(r"[aeiouyh ]", "", text)
    return re.sub(r"(.)\1+", r"\1", letters)


def name_score(spoken: str, name: str) -> int:
    """How well a spoken name fits a chat's name (0 = not at all, 100 = the same)."""
    a, b = _norm(spoken), _norm(name)
    if not a or not b:
        return 0
    if a == b:
        return 100
    words = b.split()
    if a == words[0]:
        return 96
    if a in words:
        return 94
    if b.startswith(a) or a.startswith(b):
        return 90
    if all(w in words for w in a.split()):
        return 90
    best = max([fuzz.ratio(a, b)] + [fuzz.ratio(a, w) for w in words])
    if best >= 84:
        return int(best)
    skeleton = _skeleton(a)
    if len(skeleton) >= 2 and skeleton in {_skeleton(w) for w in words} | {_skeleton(b)}:
        return 86                                              # same consonants: how speech recognition mixes names up
    return 0


def match_name(spoken: str, names: list[str]) -> list[str]:
    """The chats a spoken name could mean, best first: one entry when it is clear, several when it is not ("Sam" with a Samir
    and a Samantha), none when nothing fits."""
    scored = sorted(((name_score(spoken, n), n) for n in names), reverse=True)
    scored = [s for s in scored if s[0] > 0]
    if not scored:
        return []
    top = scored[0][0]
    return [n for s, n in scored if s >= top - 2]


def split_name_and_text(rest: str, names: list[str]) -> tuple[str, str] | None:
    """'sam i will do it later' -> ('Sam', 'i will do it later'): the longest first few words that are a chat's name."""
    words = rest.split()
    for take in range(min(3, len(words) - 1), 0, -1):          # the longest start that is exactly a chat's name (or its first word)
        guess = " ".join(words[:take])
        if any(name_score(guess, n) >= 94 for n in names):
            return guess, " ".join(words[take:])
    for take in range(1, min(3, len(words) - 1) + 1):          # else the shortest start that is close to one
        guess = " ".join(words[:take])
        if match_name(guess, names):
            return guess, " ".join(words[take:])
    return None


def raw_message(raw: str, cleaned: str) -> str:
    """The message as she said it. The cleaned sentence has lost its capitals, punctuation and any closing 'now' or 'thanks';
    this takes the same words from what was heard, starting where the cleaned message starts."""
    words, target = raw.split(), cleaned.split()
    if not words or not target:
        return cleaned

    def plain(word: str) -> str:
        return re.sub(r"[^\w']", "", word.lower().replace("\u2019", "'"))

    key = [plain(w) for w in target[:2]]
    for i in range(len(words)):
        if [plain(w) for w in words[i:i + len(key)]] == key and len(words) - i >= len(target) - 1:
            tail = words[i:]
            while tail and plain(tail[-1]) in ("please", "instead"):
                tail.pop()
            return " ".join(tail) or cleaned
    return cleaned


def tidy_message(text: str) -> str:
    """What gets typed: her words, with a capital at the start (no other changes: she can hear and correct it)."""
    text = _clean(text)
    text = re.sub(r"^(?:that |to say |saying |and say |and tell (?:him|her|them) )", "", text)
    text = re.sub(r"(?<!\.)\.$", "", text)                                 # (speech adds a full stop; a chat message rarely wants one)
    words = text.split()                                                # "It's Going Good" (title case from the speech model) -> "It's going good"
    if len(words) >= 3 and all(w[0].isupper() for w in words if w[0].isalpha()):
        text = " ".join([words[0]] + [w if re.fullmatch(r"I(?:'\w+)?", w) else w.lower() for w in words[1:]])
    text = re.sub(r"\b(" + "|".join(_CONTRACTIONS) + r")\b", lambda m: _CONTRACTIONS[m.group(1).lower()], text, flags=re.I)
    text = re.sub(r"\bits (?=(?:going|been|not|a|an|the|time|ok|okay|good|fine|raining|late|too|so|very|just|about|all|really|getting|still)\b)", "it's ", text,
                  flags=re.I)
    text = re.sub(r"\bi\b(?=$|[\s,.!?']|\u2019)", "I", text)                  # "i will" -> "I will", "i'm" -> "I'm"
    return (text[:1].upper() + text[1:]) if text else text


_CONTRACTIONS = {"im": "I'm", "ive": "I've", "dont": "don't", "cant": "can't", "wont": "won't", "didnt": "didn't", "doesnt": "doesn't",
                 "isnt": "isn't", "arent": "aren't", "wasnt": "wasn't", "youre": "you're", "thats": "that's", "theres": "there's",
                 "couldnt": "couldn't", "wouldnt": "wouldn't", "shouldnt": "shouldn't", "havent": "haven't", "hasnt": "hasn't", "weve": "we've",
                 "theyre": "they're"}


def peel_recipient(text: str, names: list[str]) -> tuple[str, str | None]:
    """"it's going good to Sam on WhatsApp" -> ("it's going good", "Sam") when the last words after "to" are a chat's name; else the
    text unchanged and None."""
    words = re.sub(r"\s+(?:on|in) whatsapp$", "", text.strip().rstrip(".!?, "), flags=re.I).split()
    for k in (3, 2, 1):
        if len(words) > k + 1 and words[-k - 1].lower() in ("to", "for"):
            found = match_name(" ".join(words[-k:]).strip(".,"), names)
            if len(found) == 1:
                return " ".join(words[:-k - 1]).strip(" ,"), found[0]
    return text, None


# ------------------------------------------------------------------ the messenger
class _GuardedHands:
    """The hands, with one rule added: if WhatsApp stops having the keyboard in the middle of an action, nothing more is sent and
    the action ends with a 'no_front' error (never typing into whatever else came to the front)."""

    def __init__(self, hands):
        self._hands = hands

    def __getattr__(self, name):
        attribute = getattr(self._hands, name)
        if not callable(attribute):
            return attribute

        def call(*args, **kwargs):
            try:
                return attribute(*args, **kwargs)
            except hands_module.FocusLost as exc:
                raise WhatsAppError("no_front", str(exc)) from exc

        return call


class Messenger:
    """Looks at WhatsApp, and (only when asked) opens a chat, types into it and sends. Everything that touches the keyboard or
    mouse first brings WhatsApp to the front and checks it is there, and every single click or key checks it again."""

    def __init__(self, system, read, hands, front, origin, sleep=time.sleep, pages: int = 3, notches: int = 8, dry: bool = False):
        self.system, self.read, self.hands, self.front, self.origin = system, read, _GuardedHands(hands), front, origin
        self.sleep, self.pages, self.notches, self.dry = sleep, pages, notches, dry
        self.pid = 0

    # -- the window
    def window(self) -> int:
        apps = [a for a in self.system.apps() if a["exe"] in APP_EXES and not a["protected"]]
        if not apps:
            if self.dry and not self.system.apps():              # (a dry run with no windows at all: use the made-up one)
                return 1
            raise WhatsAppError("not_open")
        self.pid = (apps[0].get("pids") or [0])[0]
        return apps[0]["hwnds"][0]

    def look(self, hwnd: int) -> dict:
        from . import screen

        try:
            page = self.read(hwnd, badges=True)
        except screen.ScreenError as exc:
            if exc.kind != "no_window":
                raise
            self.front(hwnd)                                     # minimised: open it again, then look
            self.sleep(0.6)
            page = self.read(hwnd, badges=True)
        return parse(page)

    def _ready(self, hwnd: int):
        """Before any click or key: WhatsApp is in front and has the keyboard."""
        if not self.front(hwnd):
            raise WhatsAppError("no_front")
        self.sleep(0.15)
        if self.pid and self.hands.foreground_pid() not in (0, self.pid):
            raise WhatsAppError("no_front")
        self.hands.expect(self.pid)                              # from here on, every click and key re-checks this

    def _click(self, hwnd: int, point: tuple[int, int]):
        self._ready(hwnd)
        left, top = self.origin(hwnd)
        self.hands.click(left + point[0], top + point[1])

    def chat_names(self) -> list[str]:
        """The names of the chats in the list on screen."""
        return [row["name"] for row in self.look(self.window())["rows"]]

    def clear_search(self, hwnd: int, info: dict) -> dict:
        """If a name is still typed in the chat list's search box, the list shows search results instead of her chats (and the unread
        counts would be wrong). Click the box and press Escape (twice at most, then select-all and delete) and look again."""
        for attempt in range(3):
            if not info.get("search_active"):
                break
            point = info.get("search") or (max(info["pane_right"], 200) // 2, int(info["size"][1] * 0.13))
            self._click(hwnd, point)
            if attempt == 2:
                self.hands.press("ctrl+a")
                self.hands.press("backspace")
            self.hands.press("escape")
            self.sleep(0.6)
            info = self.look(hwnd)
        return info

    # -- the unread overview
    def overview(self) -> dict:
        hwnd = self.window()
        info = self.clear_search(hwnd, self.look(hwnd))
        if not info["rows"]:
            raise WhatsAppError("no_list")
        seen: dict[str, dict] = {}

        def merge(rows):
            fresh = 0
            for row in rows:
                if _norm(row["name"]) not in seen:
                    seen[_norm(row["name"])] = row
                    fresh += 1
            return fresh

        merge(info["rows"])
        rail, scrolled = info["rail"], 0
        while rail and sum(1 for r in seen.values() if r["unread"]) < rail and scrolled < self.pages:
            self._ready(hwnd)
            left, top = self.origin(hwnd)
            x, y = left + info["pane_right"] // 2, top + int(info["size"][1] * 0.55)
            self.hands.scroll(x, y, -self.notches)
            scrolled += 1
            info = self.look(hwnd)
            if not merge(info["rows"]):
                break
        if scrolled:                                             # leave the list where it was
            self.hands.scroll(x, y, self.notches * scrolled)
        rows = list(seen.values())
        unread = [r for r in rows if r["unread"]]
        trimmed = 0
        if rail and len(unread) > rail:
            # The number on the Chats icon is how many chats are unread. More green badges than that means some were not badges
            # (a green dot, a ring, a tick): keep the ones that look most like a real badge (a number read, then the biggest).
            ranked = sorted(unread, key=lambda r: (not r["exact"], -((r.get("badge") or (0, 0))[0] * (r.get("badge") or (0, 0))[1])))
            for r in ranked[rail:]:
                r["unread"], r["exact"] = 0, True
            trimmed = len(unread) - rail
            unread = [r for r in rows if r["unread"]]
        return {"rows": rows, "unread": unread, "total": sum(r["unread"] for r in unread), "people": sum(1 for r in unread if not r["group"]),
                "groups": sum(1 for r in unread if r["group"]), "rail": rail, "complete": not rail or len(unread) >= rail,
                "exact": all(r["exact"] for r in unread), "scrolled": scrolled, "trimmed": trimmed,
                "debug": [{"count": r["unread"], "exact": r["exact"], "badge": r.get("badge"), "group": r["group"]} for r in rows if r.get("badge")]}

    # -- opening a chat
    def open_chat(self, hwnd: int, name: str | None) -> dict:
        """Make `name` the open chat (None = whichever is open) and return what the window shows then."""
        info = self.look(hwnd)
        if not name:
            return info
        info = self.clear_search(hwnd, info)
        if match_name(name, [info["view"]["title"]]) and info["view"]["title"]:
            return info
        names = [r["name"] for r in info["rows"]]
        options = match_name(name, names)
        if len(options) > 1:
            raise WhatsAppError("ambiguous", options=options)
        if options:
            row = next(r for r in info["rows"] if r["name"] == options[0])
            self._click(hwnd, row["click"])
            self.sleep(0.9)
            opened = self.look(hwnd)
            if match_name(name, [opened["view"]["title"]]):
                return opened
        if info["search"]:                                       # not in the visible list: search for it
            self._click(hwnd, info["search"])
            self.hands.press("ctrl+a")
            self.hands.type_text(name)
            self.sleep(1.2)
            result = search_result(self.look(hwnd), name, info["search"][1])
            if result:
                self._click(hwnd, result)
                self.sleep(0.9)
                opened = self.look(hwnd)
                if match_name(name, [opened["view"]["title"]]):
                    return opened
            self.hands.press("escape")
        raise WhatsAppError("not_found")

    # -- reading a chat
    def read_chat(self, name: str | None, count: int | None = None) -> dict:
        hwnd = self.window()
        info = self.open_chat(hwnd, name)
        view = info["view"]
        return {"title": view["title"] or (name or ""), "group": view["group"], "messages": new_messages(view, count),
                "all": view["messages"], "subtitle": view["subtitle"]}

    # -- writing and sending
    def type_draft(self, name: str | None, text: str) -> dict:
        """Open the chat, put `text` in its message box and leave it there, unsent."""
        hwnd = self.window()
        info = self.open_chat(hwnd, name)
        if not info["view"]["composer"]:
            raise WhatsAppError("no_composer")
        self._click(hwnd, info["view"]["composer"])
        self.hands.press("ctrl+a")                               # (an older draft in the box is replaced, not added to)
        self.hands.press("backspace")
        self.hands.type_text(text)
        self.sleep(0.5)
        shown = self.look(hwnd)["view"]
        seen = shown["draft"]
        verified = bool(seen) and fuzz.partial_ratio(_norm(text)[:40], _norm(seen)) >= 60
        return {"title": info["view"]["title"] or (name or ""), "verified": verified, "seen": seen}

    def clear_draft(self, name: str | None = None):
        hwnd = self.window()
        info = self.look(hwnd)
        if name and info["view"]["title"] and not match_name(name, [info["view"]["title"]]):
            raise WhatsAppError("changed")
        if info["view"]["composer"]:
            self._click(hwnd, info["view"]["composer"])
            self.hands.press("ctrl+a")
            self.hands.press("backspace")

    def send(self, name: str | None) -> dict:
        """Press Enter in the open chat, only if that chat is still the one the message was typed for."""
        hwnd = self.window()
        self._ready(hwnd)
        info = self.look(hwnd)
        title = info["view"]["title"]
        if name and (not title or not match_name(name, [title])):
            raise WhatsAppError("changed")
        self.hands.press("enter")
        self.sleep(0.8)
        after = self.look(hwnd)["view"]
        return {"title": title, "cleared": not after["draft"]}


def search_result(info: dict, name: str, search_y: int) -> tuple[int, int] | None:
    """After typing a name in the search box: where to click on the result that is that chat (below the box). Results are found
    as chat rows when they show a time, else as the line of text that is the name."""
    for row in info["rows"]:
        if row["click"][1] > search_y + 30 and match_name(name, [row["name"]]):
            return row["click"]
    for ln in info.get("lines", []):
        if ln["y"] > search_y + 40 and ln["x"] < (info["pane_right"] or 600) and name_score(name, _clean(ln["t"])) >= 90:
            return int(ln["x"] + 30), int(_centre(ln))
    return None


# ------------------------------------------------------------------ a made-up window (dry run and tests)
def build_page(chats: list[dict], open_chat: dict | None = None, size: tuple[int, int] = (1920, 1140), rail: int | None = None,
               unreadable: set[int] | None = None, searching: str | None = None) -> dict:
    """A WhatsApp window as the screen reader would report it, with the layout measured on C's laptop. `chats`: [{name, preview,
    time, unread, group}] (preview is used as given: put 'Sender: text' for a group). `open_chat`: {title, subtitle, messages:
    [(side, text)], draft, divider (index of the first new message)}."""
    def line(text, x, y, h=18, width=None):
        return {"t": text, "x": x, "y": y, "r": x + (width or int(h * 0.55 * len(text))), "h": h}

    lines = [line("WhatsApp", 65, 25, 15), line("Chats", 117, 86, 21), line("Search or start a new chat", 176, 157, 14)]
    if searching:                                            # a name is typed in the box: its text, and the result sections
        lines = [line("WhatsApp", 65, 25, 15), line("Chats", 117, 86, 21), line(searching, 176, 157, 14), line("Groups in common", 114, 240, 16)]
    badges = []
    if rail:
        badges.append({"x0": 55, "y0": 64, "x1": 80, "y1": 89, "count": rail, "plus": False})
    for i, chat in enumerate(chats):
        y = 282 + 95 * i
        lines += [line(chat["name"], 198, y, 18), {**line(chat.get("time", "9:41 pm"), 500, y + 3, 11), "r": 562},
                  line(chat.get("preview", "ok"), 199, y + 30, 17)]
        if chat.get("unread"):
            known = not (unreadable and i in unreadable)
            badges.append({"x0": 538, "y0": y + 26, "x1": 563, "y1": y + 51, "count": chat["unread"] if known else None, "plus": False})
    if open_chat is not None:
        lines.append(line(open_chat.get("title", ""), 734, 88, 15))
        if open_chat.get("subtitle"):
            lines.append(line(open_chat["subtitle"], 734, 116, 13))
        y = 200
        for i, (side, text) in enumerate(open_chat.get("messages", [])):
            if open_chat.get("divider") == i:
                lines.append(line(f"{len(open_chat['messages']) - i} UNREAD MESSAGES", 1100, y, 13))
                y += 50
            x = 700 if side == "them" else 1850 - int(14 * 0.55 * len(text))
            lines.append(line(text, x, y, 14))
            lines.append({**line("10:03 pm", x + 160, y + 26, 11), "x": 1780, "r": 1840})
            y += 85
        draft = open_chat.get("draft") or ""
        lines.append(line(draft or "Type a message", 736, 1094, 18))
    else:
        lines.append(line("Type a message", 736, 1094, 18))
    return {"text": "", "words": 0, "lines": len(lines), "raw": sorted(lines, key=lambda ln: (ln["y"], ln["x"])), "size": size,
            "origin": (0, 0), "badges": badges}


_DRY_CHATS = [
    {"name": "Sam", "preview": "Can you send the notes today?", "time": "9:41 pm", "unread": 2},
    {"name": "Study group", "preview": "Priya: lab moved to Friday", "time": "9:12 pm", "unread": 3},
    {"name": "Mom", "preview": "Call me when free", "time": "Yesterday", "unread": 0},
]


def dry_read(hwnd: int, browser: bool = False, badges: bool = False) -> dict:
    """What a dry run "sees" in WhatsApp: a fixed made-up window, never the real one."""
    return build_page(_DRY_CHATS, {"title": "Sam", "messages": [("them", "Hey, are you free?"), ("them", "Can you send the notes today?")],
                                   "divider": 0}, rail=2)
