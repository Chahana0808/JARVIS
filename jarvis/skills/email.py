"""Gmail, the email adapter for the generic composer (jarvis/compose.py).

Opening a draft: a Gmail compose link carries the recipient, subject and body, so nothing has to be typed. It is opened in the Chrome
profile she named, so the Gmail account that is signed in to that profile becomes the sender.
Sending: only after her spoken yes. Gmail's own shortcut Ctrl+Enter, pressed with the keyboard guard on (if another program takes the
keyboard, the action stops at once), and only in a Chrome window whose title says it is a Gmail compose page.
"""
import re
import time
from urllib.parse import quote

from . import hands as hands_module
from .system import BROWSERS

_COMPOSE_TITLE = re.compile(r"\b(?:compose|new message|gmail)\b", re.I)
_COMPOSE_STRICT = re.compile(r"\b(?:compose(?: mail)?|new message)\b", re.I)
MAX_URL = 7000                      # longer links are not reliable in Chrome


class EmailError(Exception):
    """kind: 'too_long' (the text will not fit a link), 'no_browser', 'not_found' (no compose window appeared), 'no_front' (another
    program took the keyboard), 'not_gmail' (the window in front is not a Gmail compose page)."""

    def __init__(self, kind: str, detail: str = ""):
        super().__init__(detail or kind)
        self.kind = kind


def compose_url(to: str, subject: str, body: str) -> str:
    url = ("https://mail.google.com/mail/?view=cm&fs=1&tf=1"
           f"&to={quote(to, safe='@')}&su={quote(subject, safe='')}&body={quote(body, safe='')}")
    if len(url) > MAX_URL:
        raise EmailError("too_long")
    return url


class _Guard:
    """The hands, with one rule added: if the keyboard is taken by another program mid-action, stop with 'no_front'."""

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
                raise EmailError("no_front", str(exc)) from exc

        return call


class Gmail:
    def __init__(self, system, hands, open_url, front, sleep=time.sleep, dry: bool = False, wait_s: float = 20.0):
        self.system, self.hands, self.open_url, self.front = system, _Guard(hands), open_url, front
        self.sleep, self.dry, self.wait_s = sleep, dry, wait_s

    def _compose_windows(self) -> list[dict]:
        """[{hwnd, pid, title}] for the Chrome windows whose title looks like a Gmail compose page."""
        found = []
        for app in self.system.apps():
            if app["exe"] not in BROWSERS:
                continue
            for hwnd, title in zip(app["hwnds"], app["titles"]):
                if _COMPOSE_TITLE.search(title or "") and not app["protected"]:
                    found.append({"hwnd": hwnd, "pid": (app.get("pids") or [0])[0], "title": title})
        return found

    def open_draft(self, to: str, subject: str, body: str, profile_dir: str | None) -> dict:
        """Open the filled-in compose page in her chosen profile and wait until its window is there."""
        url = compose_url(to, subject, body)
        before = {w["hwnd"]: w["title"] for w in self._compose_windows()}
        if not self.open_url(url, profile_dir):
            raise EmailError("no_browser")
        if self.dry:
            return {"hwnd": 0, "pid": 0, "title": "Compose - Gmail"}
        waited = 0.0
        while waited < self.wait_s:
            self.sleep(1.0)
            waited += 1.0
            windows = self._compose_windows()
            # A new window, or an open Chrome window whose front tab changed to a compose page (Chrome opens the link as a new tab
            # in a window that is already open, so its handle is not new: only its title changes).
            fresh = [w for w in windows if (w["hwnd"] not in before or before[w["hwnd"]] != w["title"]) and _COMPOSE_STRICT.search(w["title"])]
            fresh = fresh or [w for w in windows if w["hwnd"] not in before]
            if not fresh and waited >= 5:                             # the same compose title as before (a second compose tab)
                fresh = [w for w in windows if _COMPOSE_STRICT.search(w["title"])]
            if fresh:
                self.sleep(2.5)                                   # (the page is there; its boxes need a moment to fill)
                return fresh[0]
        raise EmailError("not_found")

    def still_open(self, window: dict | None) -> bool:
        """Is the compose page opened earlier ("open it in Gmail") still there, so "send it" can send that one?"""
        return bool(window) and any(w["hwnd"] == window["hwnd"] and _COMPOSE_STRICT.search(w["title"]) for w in self._compose_windows())

    def send(self, window: dict) -> dict:
        """Ctrl+Enter in that compose window, with the keyboard guard. {'cleared': True} when the compose page has gone afterwards."""
        if self.dry:
            return {"cleared": True}
        if not self.front(window["hwnd"]):
            raise EmailError("no_front")
        self.sleep(0.3)
        if self.hands.foreground_pid() not in (0, window["pid"]):
            raise EmailError("no_front")
        self.hands.expect(window["pid"])
        self.hands.press("ctrl+enter")
        self.sleep(3.0)
        return {"cleared": window["hwnd"] not in {w["hwnd"] for w in self._compose_windows()} or
                not any(w["hwnd"] == window["hwnd"] and re.search(r"compose|new message", w["title"], re.I) for w in self._compose_windows())}
