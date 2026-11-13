"""Opening apps and websites by name.

Windows keeps a list of everything in the Start Menu (PowerShell: Get-StartApps).
We read that list once, remember it in cache/apps.json, and match what you said
against it. Extra nicknames and websites come from config/apps.yaml.
"""
import json
import re
import subprocess
import threading
import time
import webbrowser
from dataclasses import dataclass

from rapidfuzz import fuzz

from ..settings import CACHE, load_yaml

CACHE_FILE = CACHE / "apps.json"
MATCH_CUTOFF = 80          # 0-100: how close a name must be to count as a match

# Start Menu entries that are never what "open X" means.
_SKIP = re.compile(r"^(?:uninstall|remove)\b|\b(?:readme|release notes|documentation|help|license|website|manual)\b", re.IGNORECASE)


# How to write a few site names properly (only affects what is printed and shown).
_SITE_NAMES = {"youtube": "YouTube", "you tube": "YouTube", "github": "GitHub", "chatgpt": "ChatGPT",
               "gmail": "Gmail", "google maps": "Google Maps", "insta": "Instagram"}


@dataclass
class Match:
    kind: str      # "app" or "web"
    name: str      # display name, spoken back to you
    target: str    # Windows app id, or a URL


def norm(text: str) -> str:
    """Lower-case and keep only letters, digits and single spaces."""
    text = text.lower().replace("'", "").replace("’", "")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9+ ]", " ", text)).strip()


def similarity(spoken: str, name: str) -> float:
    """How well a spoken name fits an app name, 0-100. Exact beats 'contains' beats 'similar'."""
    q, n = norm(spoken), norm(name)
    if not q or not n:
        return 0
    if q == n:
        return 100
    if q.replace(" ", "") == n.replace(" ", ""):      # "whats app" vs "whatsapp"
        return 98
    words = n.split()
    if len(q) >= 3 and (q in words or (" " in q and f" {q} " in f" {n} ")):
        return 95 - min(len(words), 6)                # "chrome" inside "google chrome"; shorter names win
    if len(q) < 4:                                    # too short to guess safely
        return 0
    return fuzz.ratio(q, n) * 0.9                     # spelling slips: "sportify" vs "spotify"


class AppIndex:
    def __init__(self, apps: list[dict] | None = None, aliases: dict | None = None, websites: dict | None = None):
        config = load_yaml("apps") if aliases is None and websites is None else {}
        self.aliases = {norm(k): v for k, v in (aliases if aliases is not None else config.get("aliases", {})).items()}
        self.websites = {norm(k): v for k, v in (websites if websites is not None else config.get("websites", {})).items()}
        self.apps: list[dict] = apps or []            # [{"name": ..., "id": ...}]

    # ---- building the list ----
    def load(self, max_age_hours: float = 12) -> "AppIndex":
        """Use the remembered list if it is fresh; otherwise ask Windows again."""
        try:
            fresh = (time.time() - CACHE_FILE.stat().st_mtime) < max_age_hours * 3600
            self.apps = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            if not fresh:
                threading.Thread(target=self.refresh, daemon=True).start()   # update quietly in the background
        except (OSError, ValueError):
            self.refresh()
        return self

    def refresh(self) -> int:
        """Ask Windows for the Start Menu list (takes a second or two)."""
        script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                  "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress")
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command", script],
                                 capture_output=True, text=True, encoding="utf-8", timeout=30).stdout
            rows = json.loads(out)
            rows = [rows] if isinstance(rows, dict) else rows
            apps = [{"name": r["Name"], "id": r["AppID"]} for r in rows
                    if r.get("Name") and r.get("AppID") and not _SKIP.search(r["Name"])]
        except (OSError, ValueError, subprocess.SubprocessError):
            return len(self.apps)
        if apps:
            self.apps = apps
            CACHE.mkdir(parents=True, exist_ok=True)
            CACHE_FILE.write_text(json.dumps(apps, ensure_ascii=False), encoding="utf-8")
        return len(self.apps)

    # ---- finding one ----
    def _best_app(self, spoken: str) -> tuple[dict | None, float]:
        best, best_score = None, 0.0
        for app in self.apps:
            s = similarity(spoken, app["name"])
            if s > best_score or (s == best_score and best and len(app["name"]) < len(best["name"])):
                best, best_score = app, s
        return best, best_score

    def find(self, spoken: str) -> Match | None:
        """Nickname -> exact app -> website -> closest app name."""
        q = norm(spoken)
        if not q:
            return None
        if q in self.aliases:                                   # a nickname from apps.yaml
            app, score = self._best_app(self.aliases[q])
            if app and score >= 95:
                return Match("app", app["name"], app["id"])
        app, score = self._best_app(q)
        if app and score >= 98:                                 # exact name
            return Match("app", app["name"], app["id"])
        if q in self.websites:
            return Match("web", _SITE_NAMES.get(q, spoken.strip().title()), self.websites[q])
        if app and score >= MATCH_CUTOFF:
            return Match("app", app["name"], app["id"])
        return None


def launch(match: Match, dry_run: bool = False) -> bool:
    """Open the app or site. dry_run=True only pretends (used by tests)."""
    if dry_run:
        return True
    try:
        if match.kind == "web":
            return webbrowser.open(match.target)
        # 'shell:AppsFolder\<id>' is how Windows itself starts a Start Menu entry.
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{match.target}"])
        return True
    except OSError:
        return False


def open_uri(uri: str, dry_run: bool = False) -> bool:
    """Hand a link such as spotify:search:cats to Windows, which gives it to the right app."""
    if dry_run:
        return True
    try:
        import os

        os.startfile(uri)                  # Windows only
        return True
    except (OSError, AttributeError):
        return False


def find_all(spoken: str, index: AppIndex) -> list[Match]:
    """Usually one app. But speech-to-text sometimes drops the commas, giving
    'whatsapp linkedin': then we look for a way to cut the words into known apps.
    """
    match = index.find(spoken)
    if match:
        return [match]
    words = spoken.split()
    if len(words) < 2:
        return []

    def cut(start: int) -> list[Match] | None:
        if start == len(words):
            return []
        for end in range(len(words), start, -1):          # longest name first
            piece = index.find(" ".join(words[start:end]))
            if piece:
                rest = cut(end)
                if rest is not None:
                    return [piece] + rest
        return None

    return cut(0) or []


def open_apps_split(names: list[str], index: AppIndex, dry_run: bool = False):
    """Open the installed apps now; hand back the WEBSITES unopened, so the caller can
    choose the Chrome profile first. Returns (apps opened, names not found, website matches)."""
    opened, missing, sites = [], [], []
    for spoken in names:
        matches = find_all(spoken, index)
        if not matches:
            missing.append(spoken)
        for match in matches:
            if match.kind == "web":
                sites.append(match)
            elif launch(match, dry_run) and match.name not in opened:
                opened.append(match.name)
    return opened, missing, sites


def open_apps(names: list[str], index: AppIndex, dry_run: bool = False) -> tuple[list[str], list[str]]:
    """Open each named app. Returns (names that opened, names not found)."""
    opened, missing = [], []
    for spoken in names:
        matches = find_all(spoken, index)
        if not matches:
            missing.append(spoken)
        for match in matches:
            if launch(match, dry_run) and match.name not in opened:
                opened.append(match.name)
    return opened, missing
