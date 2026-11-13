"""Google Chrome and its profiles.

Chrome keeps a list of profiles in its "Local State" file. We read it each time JARVIS
starts, so it is always up to date. Nothing about your profiles is saved by JARVIS
except the nicknames you choose in config/local_chrome.yaml (that file is private: it is
never committed to git).
"""
import json
import os
import re
import subprocess
import webbrowser
from dataclasses import dataclass
from pathlib import Path

from rapidfuzz import fuzz

from ..settings import load_yaml

_FILLER = re.compile(r"\b(?:my|the|a|chrome|google|profile|account|one|please)\b")

# Choosing by position: "first", "second one", "number five", "5th", "the sixth profile"
_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
            "ten": 10, "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7,
            "eighth": 8, "ninth": 9, "tenth": 10}
_NUMBER_FILLER = {"the", "number", "no", "option", "profile", "account", "chrome", "please", "my", "a", "choice",
                  "item", "pick", "use", "open", "it", "on", "in", "that", "st", "nd", "rd", "th"}


def ordinal(spoken: str) -> int | None:
    """'second one' -> 2, 'number five' -> 5, '5th' -> 5, 'the first profile' -> 1.
    None when the words are not just a number (so a profile NAME is never mistaken for one)."""
    values, leftover = [], []
    for token in re.findall(r"[a-z]+|\d+", spoken.lower()):
        if token in _NUMBER_FILLER:
            continue
        if token.isdigit():
            values.append((int(token), token))
        elif token in _NUMBERS:
            values.append((_NUMBERS[token], token))
        else:
            leftover.append(token)
    if leftover or not values:
        return None
    if len(values) == 1:
        return values[0][0]
    if len(values) == 2:                      # "fifth one", "sixth one": the "one" is just a filler word
        others = [v for v, word in values if word != "one"]
        return others[0] if len(others) == 1 else None
    return None


@dataclass
class Profile:
    dir: str     # the folder name Chrome uses, e.g. "Profile 3"
    name: str    # the name you see in Chrome, e.g. "Work"


def chrome_exe() -> str | None:
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
        if base:
            path = Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"
            if path.exists():
                return str(path)
    return None


def list_profiles(local_state: Path | None = None) -> list[Profile]:
    """Every Chrome profile: [Profile('Default', 'Chahana'), Profile('Profile 3', 'Work'), ...]"""
    path = local_state or Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "User Data" / "Local State"
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))["profile"]["info_cache"]
    except (OSError, ValueError, KeyError):
        return []
    profiles = [Profile(directory, (info.get("name") or directory).strip()) for directory, info in cache.items()]
    # "Default" first, then Profile 1, Profile 2, ... in numeric order
    return sorted(profiles, key=lambda p: (p.dir != "Default", int(re.sub(r"\D", "", p.dir) or 0)))


def load_chrome_settings() -> dict:
    """config/chrome.yaml (shared) with config/local_chrome.yaml (private nicknames) on top."""
    settings = dict(load_yaml("chrome") or {})
    local = load_yaml("local_chrome") or {}
    settings["aliases"] = {**(settings.get("aliases") or {}), **(local.get("aliases") or {})}
    if local.get("default_profile"):
        settings["default_profile"] = local["default_profile"]
    settings["order"] = local.get("order") or settings.get("order") or []
    # Websites that always open in one profile, e.g. {portal: GSFC University}: no question asked.
    settings["site_profiles"] = {**(settings.get("site_profiles") or {}), **(local.get("site_profiles") or {})}
    return settings


def _key(text: str) -> str:
    text = text.lower().replace("'", "")
    return re.sub(r"\s+", " ", _FILLER.sub(" ", re.sub(r"[^a-z0-9@. ]", " ", text))).strip()


def ordered(profiles: list[Profile], order: list | None = None, aliases: dict | None = None) -> list[Profile]:
    """The numbering shown on screen and used for "second one": the profiles named in your
    `order:` list first (by name or nickname), then any others in Chrome's own order."""
    result: list[Profile] = []
    for entry in order or []:
        found = match(str(entry), profiles, aliases)
        if found and found[0] not in result:
            result.append(found[0])
    return result + [p for p in profiles if p not in result]


_COMMAND_WORDS = re.compile(r"\b(?:open|use|take|pick|choose|select|go|with|on|in|then|just|lets|let|it|that|this|"
                            r"for|me|as|please|to|from|switch|launch)\b")


def match(spoken: str, profiles: list[Profile], aliases: dict | None = None,
          numbered: list[Profile] | None = None, _retry: bool = False) -> list[Profile]:
    """Which profile(s) did you mean? One result = clear. Several = ask again. None = unknown.

    numbered: the on-screen list. If given, "first", "second one", "number 5" pick by position.
    """
    if numbered:
        position = ordinal(spoken)
        if position is not None:
            return [numbered[position - 1]] if 1 <= position <= len(numbered) else []
    raw = spoken.lower().strip(" .,!?")
    folder = [p for p in profiles if p.dir.lower() == raw]       # "profile 9" names the folder exactly
    if folder:
        return folder
    q = _key(spoken)
    if not q:
        return []
    aliases = {_key(k): v for k, v in (aliases or {}).items()}
    wanted = aliases.get(q)                       # a nickname you set up: "personal" -> "Profile 15"
    if not wanted and len(q) >= 4 and aliases:    # a near miss of a nickname: "person" -> "personal"
        close = sorted(((fuzz.ratio(q, key), key) for key in aliases if key), reverse=True)
        if close and close[0][0] >= 82 and (len(close) == 1 or close[1][0] < close[0][0]):
            wanted = aliases[close[0][1]]
    if wanted:
        w = _key(str(wanted))
        hits = [p for p in profiles if p.dir.lower() == str(wanted).lower() or _key(p.name) == w]
        if hits:
            return hits[:1] if hits[0].dir.lower() == str(wanted).lower() else hits
    exact = [p for p in profiles if _key(p.name) == q or p.dir.lower() == q]
    if exact:
        return exact
    contains = [p for p in profiles if q in _key(p.name).split() or (len(q) >= 3 and _key(p.name).startswith(q))]
    if contains:
        return contains
    if len(q) >= 4:
        scored = sorted(((fuzz.ratio(q, _key(p.name)), p) for p in profiles), key=lambda s: -s[0])
        if scored and scored[0][0] >= 70 and (len(scored) == 1 or scored[1][0] < scored[0][0]):
            return [scored[0][1]]
    if not _retry:                       # "open the main profile": try again without the command words
        stripped = re.sub(r"\s+", " ", _COMMAND_WORDS.sub(" ", q)).strip()
        if stripped and stripped != q:
            return match(stripped, profiles, aliases, numbered, _retry=True)
    return []


def spoken_options(profiles: list[Profile], aliases: dict | None = None, limit: int = 5) -> str:
    """What to say when asking which profile: your nicknames if you set any, else the names."""
    nicknames, seen = [], set()
    for key in (aliases or {}):               # one nickname per profile: "personal" and "main" are one choice
        found = match(key, profiles, aliases)
        if len(found) == 1 and found[0].dir not in seen:
            seen.add(found[0].dir)
            nicknames.append(key)
    names = nicknames or list(dict.fromkeys(p.name for p in profiles))
    names = [" ".join(w[:1].upper() + w[1:] for w in n.split()) if n.islower() else n for n in names[:limit]]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " or " + names[-1]


def open_url(url: str, profile_dir: str | None = None, dry_run: bool = False) -> bool:
    """Open a page in Chrome, in the chosen profile (or the one used last if None)."""
    if dry_run:
        return True
    exe = chrome_exe()
    try:
        if not exe:
            return webbrowser.open(url)
        args = [exe] + ([f"--profile-directory={profile_dir}"] if profile_dir else []) + [url]
        subprocess.Popen(args)
        return True
    except OSError:
        return False
