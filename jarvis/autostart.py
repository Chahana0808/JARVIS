"""Starting JARVIS when she signs in to Windows (Phase 7).

One small file, JARVIS.cmd, in her own Startup folder (%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup). Windows runs
everything in that folder at sign-in. Nothing else is changed: no registry, no service, no admin rights. Deleting the file (or saying
"don't start with Windows") undoes it completely.

What it starts: a minimised terminal window running JARVIS with `--startup`: he waits a little for Windows to settle, starts the
JARVIS screen without opening it (C's rule: the screen comes forward only when asked; "show me your screen" opens it) and listens.
"""
import os
from pathlib import Path

from .settings import ROOT

FILE_NAME = "JARVIS.cmd"
MARK = "rem Made by JARVIS"


def startup_dir() -> Path:
    return Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def script(root: Path = ROOT) -> str:
    python = root / ".venv" / "Scripts" / "python.exe"
    return "\r\n".join([
        "@echo off",
        f"{MARK}: starts JARVIS when you sign in to Windows.",
        'rem To stop it: say "Jarvis, don\'t start with Windows", or delete this file.',
        f'cd /d "{root}"',
        f'start "JARVIS" /min cmd /k ""{python}" -m jarvis --hud --startup"',
        "",
    ])


def path(folder: Path | None = None) -> Path:
    return (folder or startup_dir()) / FILE_NAME


def is_on(folder: Path | None = None) -> bool:
    return path(folder).exists()


def turn_on(folder: Path | None = None, root: Path = ROOT) -> Path:
    target = path(folder)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(script(root), encoding="utf-8")
    return target


def turn_off(folder: Path | None = None) -> bool:
    """Remove the file, but only if JARVIS made it (never someone else's file of the same name)."""
    target = path(folder)
    if not target.exists():
        return False
    if MARK not in target.read_text(encoding="utf-8", errors="ignore"):
        return False
    target.unlink()
    return True


if __name__ == "__main__":                     # python -m jarvis.autostart on | off | status
    import sys

    action = (sys.argv[1:] or ["status"])[0]
    if action == "on":
        print(f"Auto-start ON: {turn_on()}")
    elif action == "off":
        print("Auto-start OFF." if turn_off() else "Auto-start was not on (or the file is not one JARVIS made).")
    else:
        print(f"Auto-start is {'ON' if is_on() else 'OFF'} ({path()})")
