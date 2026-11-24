"""Reading the screen (Phase 6): a picture of one window is taken, Windows' own text reader (OCR) turns it into text,
and the picture is deleted at once. Nothing is installed for this and nothing leaves the laptop.

  capture(hwnd)        the window's pixels, written as a temporary .bmp (plain Windows calls through ctypes)
  ocr(path)            Windows.Media.Ocr through PowerShell: the lines of text and where each one sits
  main_text(lines)     the sentences worth reading, without menu words, tab titles and buttons
  read_window(hwnd)    the three together -> {'text', 'words', 'lines'}

JARVIS looks only when asked ("read this", "what does this say", "summarise this page") and keeps no copy: the text is
spoken, and the log records only how many words were read and from which app.
"""
import ctypes
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
from ctypes import wintypes


class ScreenError(Exception):
    """The window could not be captured or read. `.kind`: 'no_window', 'capture', 'ocr'."""

    def __init__(self, kind: str, detail: str = ""):
        super().__init__(detail or kind)
        self.kind = kind


# ------------------------------------------------------------------ taking the picture
class _Rect(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG), ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    """(left, top, width, height) of a window in real screen pixels (its visible frame, without the invisible border)."""
    rect = _Rect()
    if ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 9, ctypes.byref(rect), ctypes.sizeof(rect)) != 0:
        if not ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect)):
            raise ScreenError("no_window")
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def bmp_bytes(pixels: bytes, width: int, height: int) -> bytes:
    """A 32-bit .bmp file from bottom-up BGRA pixels (the layout Windows hands back)."""
    header = struct.pack("<2sIHHI", b"BM", 54 + len(pixels), 0, 0, 54)
    info = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 32, 0, len(pixels), 2835, 2835, 0, 0)
    return header + info + pixels


def picture_is_blank(raw: bytes) -> bool:
    """True if a captured picture is one flat colour (what a window that cannot paint itself returns: all black)."""
    return len(set(raw[::997])) <= 3


def capture(hwnd: int, path: str) -> tuple[int, int]:
    """Copy what the window shows into a .bmp at `path`. Returns (width, height)."""
    if sys.platform != "win32":
        raise ScreenError("capture", "Windows only")
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    previous = None
    try:                                     # work in real pixels for the length of the capture (the display may be scaled)
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        previous = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass
    try:
        left, top, width, height = window_rect(hwnd)
        if width < 50 or height < 50 or user32.IsIconic(wintypes.HWND(hwnd)):
            raise ScreenError("no_window", "the window is minimised or too small")
        user32.GetDC.restype = gdi32.CreateCompatibleDC.restype = gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
        gdi32.SelectObject.restype = ctypes.c_void_p
        screen = user32.GetDC(None)
        memory = gdi32.CreateCompatibleDC(ctypes.c_void_p(screen))
        bitmap = gdi32.CreateCompatibleBitmap(ctypes.c_void_p(screen), width, height)
        old = gdi32.SelectObject(ctypes.c_void_p(memory), ctypes.c_void_p(bitmap))
        try:
            info = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 32, 0, 0, 0, 0, 0, 0)
            buffer = ctypes.create_string_buffer(width * height * 4)
            # First ask the window to paint ITSELF (PrintWindow, "render full content"): another window lying over it, such as the
            # JARVIS screen, is then never in the picture. Some apps cannot do that and answer with a blank picture: for those
            # the pixels are copied from the screen instead.
            drawn = False
            try:
                drawn = bool(user32.PrintWindow(wintypes.HWND(hwnd), ctypes.c_void_p(memory), 2))
            except (AttributeError, OSError):
                drawn = False
            if drawn:
                drawn = bool(gdi32.GetDIBits(ctypes.c_void_p(memory), ctypes.c_void_p(bitmap), 0, height, buffer, info, 0)) \
                    and not picture_is_blank(buffer.raw)
            if not drawn:
                if not gdi32.BitBlt(ctypes.c_void_p(memory), 0, 0, width, height, ctypes.c_void_p(screen), left, top, 0x00CC0020 | 0x40000000):
                    raise ScreenError("capture", "Windows would not copy the window")
                if not gdi32.GetDIBits(ctypes.c_void_p(memory), ctypes.c_void_p(bitmap), 0, height, buffer, info, 0):
                    raise ScreenError("capture", "Windows would not hand over the pixels")
        finally:
            gdi32.SelectObject(ctypes.c_void_p(memory), ctypes.c_void_p(old))
            gdi32.DeleteObject(ctypes.c_void_p(bitmap))
            gdi32.DeleteDC(ctypes.c_void_p(memory))
            user32.ReleaseDC(None, ctypes.c_void_p(screen))
        with open(path, "wb") as out:
            out.write(bmp_bytes(buffer.raw, width, height))
        return width, height
    finally:
        if previous:
            try:
                user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(previous))
            except (AttributeError, OSError):
                pass


# ------------------------------------------------------------------ turning the picture into text
_OCR_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
[Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime] | Out-Null
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync('__PATH__')) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('en-US')) }
$result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$stream.Dispose()
$out = foreach ($line in $result.Lines) {
  $x = 100000; $y = 100000; $r = 0; $h = 0
  foreach ($w in $line.Words) { $b = $w.BoundingRect; if ($b.X -lt $x) { $x = $b.X }; if ($b.Y -lt $y) { $y = $b.Y }; if (($b.X + $b.Width) -gt $r) { $r = $b.X + $b.Width }; if ($b.Height -gt $h) { $h = $b.Height } }
  [pscustomobject]@{ t = $line.Text; x = [int]$x; y = [int]$y; r = [int]$r; h = [int]$h }
}
ConvertTo-Json @($out) -Compress
"""


def ocr(path: str, timeout: float = 40.0) -> list[dict]:
    """The lines of text in an image file, top to bottom: [{'t': text, 'x', 'y', 'r' (right edge), 'h' (letter height)}]."""
    import base64

    script = _OCR_SCRIPT.replace("__PATH__", os.path.abspath(path).replace("'", "''"))
    encoded = base64.b64encode(script.encode("utf-16-le")).decode()
    try:
        done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
                              capture_output=True, encoding="utf-8", errors="replace", timeout=timeout,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        raise ScreenError("ocr", repr(exc)) from exc
    if done.returncode != 0:
        raise ScreenError("ocr", (done.stderr or done.stdout or "").strip()[:200])
    text = (done.stdout or "").strip()
    if not text or text == "null":
        return []
    try:
        lines = json.loads(text[text.index("["):])
    except ValueError as exc:
        raise ScreenError("ocr", "unreadable answer from the text reader") from exc
    return sorted(lines, key=lambda line: (line["y"], line["x"]))


# ------------------------------------------------------------------ choosing what is worth reading
_SENTENCE_END = re.compile(r"[.!?:;,\"')\]]$")


def main_text(lines: list[dict], height: int = 0, top: float = 0.0) -> str:
    """The prose on the page as paragraphs: lines that read like sentences, joined in reading order. Menu words, tab
    titles, buttons and other one- or two-word scraps are left out (they are what makes a raw screen read sound like noise).
    `top` is the share of the window's height at the top that is skipped (a browser's tabs, address bar and bookmarks)."""
    kept: list[dict] = []
    for i, line in enumerate(lines):
        text = re.sub(r"\s+", " ", line["t"]).strip()
        words = text.split()
        letters = sum(ch.isalpha() for ch in text)
        if letters < max(6, len(text) * 0.5):                       # mostly symbols or digits: toolbar icons, clocks, counters
            continue
        if height and line["y"] < top * height:                     # the title bar, tabs and toolbars
            continue
        if re.search(r"\.\.\.|\u2026", text) and not re.search(r"[.!?]$", text.rstrip(". \u2026")):
            continue                                                # cut-off labels ("Learning & Educati...")
        prose = len(words) >= 5 or (len(words) >= 3 and _SENTENCE_END.search(text))
        if not prose and kept and (len(words) >= 2 or _SENTENCE_END.search(text)):   # the short last line of the paragraph above
            above = kept[-1]
            prose = 0 <= line["y"] - above["y"] <= 2.2 * max(above["h"], line["h"]) and abs(line["x"] - above["x"]) <= 3 * max(line["h"], 8)
        if prose:
            kept.append({**line, "t": text})
    paragraphs: list[str] = []
    previous = None
    for line in kept:
        new = (previous is None or line["y"] - previous["y"] > 2.4 * max(previous["h"], line["h"])
               or abs(line["x"] - previous["x"]) > 6 * max(line["h"], 8))
        if new:
            paragraphs.append(line["t"])
        else:
            joiner = "" if paragraphs[-1].endswith("-") else " "
            paragraphs[-1] = paragraphs[-1].rstrip("-") + joiner + line["t"] if joiner == "" else paragraphs[-1] + " " + line["t"]
        previous = line
    return "\n".join(paragraphs)


def passages(text: str, words_each: int = 45) -> list[str]:
    """The text cut into pieces of a few sentences each, for reading aloud (so "stop" and "continue" land between them)."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
    out, current = [], ""
    for sentence in sentences:
        if current and len((current + " " + sentence).split()) > words_each:
            out.append(current)
            current = sentence
        else:
            current = (current + " " + sentence).strip()
    if current:
        out.append(current)
    return out


def dry_read(hwnd: int, browser: bool = False, badges: bool = False) -> dict:
    """What a dry run "reads": a fixed sample, so nothing on the real screen is ever looked at in tests."""
    text = ("The meeting is moved to Thursday at ten. Please bring the quarterly figures.\n"
            "Lunch will be provided. Reply by Wednesday if you cannot attend.")
    return {"text": text, "words": len(text.split()), "lines": 4, "raw": [], "size": (0, 0), "origin": (0, 0), "badges": []}


# ------------------------------------------------------------------ understanding what is on the screen
CHAT_APPS = {"whatsapp", "telegram", "discord", "slack", "teams", "signal", "messenger"}
_BROWSER_EXES = {"chrome", "msedge", "firefox", "brave", "opera"}
_TIME_ONLY = re.compile(r"^\d{1,2}[:.]\d{2}\s?(?:am|pm)?$", re.I)
_CHAT_NOISE = re.compile(r"^(?:type a message|search or start a new chat|search|today|yesterday|edited|delivered|read|new chat|chats|status|"
                         r"calls|communities|unread|all|groups|favou?rites|you|message|reply|ok|\d+)$", re.I)


def chat_transcript(lines: list[dict], size: tuple[int, int]) -> str:
    """A chat window as 'Chat with: name' plus the messages labelled 'them:' (left side) and 'you:' (right side), from where each
    line of text sits. The list of other chats on the left of the window is left out."""
    width, height = size
    if not lines or not width or not height:
        return ""
    left_count = sum(1 for line in lines if line["x"] < 0.33 * width)
    right_count = sum(1 for line in lines if line["x"] >= 0.36 * width)
    pane_left = 0.35 * width if left_count >= 4 and right_count >= 3 else 0.0           # two columns: a list, then the open chat
    pane = [line for line in lines if line["x"] >= pane_left]
    head = [line for line in pane if line["y"] < 0.14 * height]
    title = re.sub(r"\s+", " ", head[0]["t"]).strip() if head else ""
    subtitle = " ".join(re.sub(r"\s+", " ", line["t"]).strip() for line in head[1:3])
    pane_width = max(width - pane_left, 1)
    messages: list[list] = []                                       # [side, text, last_y, height]
    for line in pane:
        text = re.sub(r"\s+", " ", line["t"]).strip()
        if line["y"] < 0.14 * height or line["y"] > 0.90 * height or _TIME_ONLY.match(text) or _CHAT_NOISE.match(text) or len(text) < 2:
            continue
        side = "you" if (line["x"] + line["r"]) / 2 > pane_left + 0.62 * pane_width else "them"
        if messages and messages[-1][0] == side and 0 <= line["y"] - messages[-1][2] <= 2.4 * max(line["h"], messages[-1][3], 8):
            messages[-1][1] += " " + text
            messages[-1][2], messages[-1][3] = line["y"], line["h"]
        else:
            messages.append([side, text, line["y"], line["h"]])
    body = "\n".join(f"{side}: {text}" for side, text, _y, _h in messages[-12:])
    return f"Chat with: {title}. {subtitle}\nMessages:\n{body}".strip()


def describe_input(name: str, exe: str, title: str, page: dict) -> dict:
    """What to hand to the language model so it can say what the screen is about: {'kind', 'title', 'hint', 'text'}.
    kind: chat | search | video | web | other. 'hint' is a topic worth offering to explain (a search's query)."""
    exe_key = re.sub(r"[^a-z]", "", (exe or name or "").lower())
    plain = re.sub(r"\s*[-–—]\s*(?:Google Chrome|Microsoft.? Edge|Mozilla Firefox|Brave|Opera).*$", "", title or "", flags=re.I).strip()
    prose = page.get("text", "")
    if any(key in exe_key or key in (name or "").lower() for key in CHAT_APPS):
        text = chat_transcript(page.get("raw", []), page.get("size", (0, 0))) or prose
        return {"kind": "chat", "title": name, "hint": "", "text": text[:1300]}
    if exe_key in _BROWSER_EXES:
        if m := re.match(r"^(?P<q>.+?)\s*-\s*Google Search$", plain, re.I):
            return {"kind": "search", "title": m.group("q").strip(), "hint": m.group("q").strip(), "text": prose[:1100]}
        if m := re.match(r"^(?:\(\d+\)\s*)?(?P<t>.+?)\s*-\s*YouTube$", plain, re.I):
            return {"kind": "video", "title": m.group("t").strip(), "hint": "", "text": prose[:900]}
        return {"kind": "web", "title": plain, "hint": "", "text": prose[:1100]}
    return {"kind": "other", "title": plain or name, "hint": "", "text": prose[:1100]}


def real_origin(hwnd: int) -> tuple[int, int]:
    """Where the window's top-left corner is on the screen, in real pixels (to turn a position in the picture into a click)."""
    from .hands import real_pixels

    with real_pixels():
        left, top, _w, _h = window_rect(hwnd)
    return left, top


def read_window(hwnd: int, browser: bool = False, badges: bool = False) -> dict:
    """Capture one window, read it, delete the picture. {'text': the prose, 'words': how many, 'lines': every line found,
    'raw': the lines with their positions, 'size', 'origin': the window's corner on the screen}. With `badges`, the green
    unread-count badges are found and read from the picture too (WhatsApp), as page['badges']."""
    handle, path = tempfile.mkstemp(suffix=".bmp", prefix="jarvis-screen-")
    os.close(handle)
    width = height = 0
    found = []
    try:
        width, height = capture(hwnd, path)
        origin = real_origin(hwnd)
        lines = ocr(path)
        if badges:
            from . import whatsapp

            with open(path, "rb") as picture:
                found = whatsapp.badges_in_bmp(picture.read(), width, height)
    finally:
        try:
            os.remove(path)                                        # the picture never outlives the reading
        except OSError:
            pass
    text = main_text(lines, height, 0.12 if browser else 0.05)
    return {"text": text, "words": len(text.split()), "lines": len(lines), "raw": lines, "size": (width, height),
            "origin": origin, "badges": found}
