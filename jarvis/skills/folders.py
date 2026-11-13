"""Opening folders in File Explorer by name ("the pictures folder", "downloads", "C drive", a folder in your own files).

Windows' own shortcuts ("shell:Downloads") are used for the usual ones, so they work wherever Windows keeps them
(including OneDrive). Other names are looked for among the folders you keep close: your home folder, Desktop, Documents
and Downloads, plus any you list under `folders:` in config/system.yaml.
"""
import os
import re
from pathlib import Path

SHELL = {
    "pictures": "shell:My Pictures", "photos": "shell:My Pictures", "documents": "shell:Personal", "docs": "shell:Personal",
    "downloads": "shell:Downloads", "download": "shell:Downloads", "desktop": "shell:Desktop", "music": "shell:My Music",
    "videos": "shell:My Video", "movies": "shell:My Video", "this pc": "shell:MyComputerFolder",
    "my computer": "shell:MyComputerFolder", "recycle bin": "shell:RecycleBinFolder", "onedrive": "shell:OneDrive",
    "home": "shell:Profile",
}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", " ", text.lower().replace("_", " ")).strip()


def find(spoken: str, extra: dict | None = None, home: Path | None = None) -> tuple[str, str] | None:
    """(what to open, what to call it aloud) for a spoken folder name, or None if there is no such folder."""
    name = re.sub(r"\s+", " ", _norm(re.sub(r"^(?:the |my )+", "", spoken.lower())))
    if not name:
        return None
    for key, path in (extra or {}).items():                              # your own names win
        if _norm(str(key)) == name and Path(str(path)).expanduser().exists():
            return str(Path(str(path)).expanduser()), str(key)
    if name in SHELL:
        return SHELL[name], name
    if m := re.fullmatch(r"([a-z]) drive", name):
        drive = Path(f"{m.group(1).upper()}:\\")
        return (str(drive), f"{m.group(1).upper()} drive") if drive.exists() else None
    home = home or Path.home()
    for base in (home, home / "Desktop", home / "Documents", home / "Downloads"):
        try:
            for entry in base.iterdir():
                if entry.is_dir() and _norm(entry.name) == name:
                    return str(entry), entry.name
        except OSError:
            continue
    return None


def open_folder(target: str, dry_run: bool = False) -> bool:
    """Open it in File Explorer. dry_run only pretends."""
    if dry_run:
        return True
    try:
        os.startfile(target)                                              # noqa: S606 (a folder or a shell: shortcut)
        return True
    except OSError:
        return False
