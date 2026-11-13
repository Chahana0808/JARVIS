"""System control (Phase 4): what is open, closing apps, the state of the laptop, Bluetooth, locking, volume.

Everything that touches Windows lives in `WinApi`, so the logic can be tested with a pretend one and the real one
can be swapped in with a single line. Rules that keep this safe:

  * Windows are closed the polite way (WM_CLOSE, like pressing the x), so an app with unsaved work asks you first.
    Nothing is killed. An app that does not close is reported, not forced.
  * A protected list (the terminal JARVIS runs in, the JARVIS screen, File Explorer, Claude, your editor) is never
    closed by a "close everything" and asks for confirmation if named directly.
  * "Close everything" and closing a browser always list what will happen and wait for a spoken yes.
"""
import base64
import ctypes
import re
import subprocess
import sys
import time
from pathlib import Path

import psutil

HUD_TITLE = "J.A.R.V.I.S"

# What an executable's name is called aloud (anything not listed is its file name, tidied)
FRIENDLY = {
    "chrome": "Google Chrome", "msedge": "Edge", "firefox": "Firefox", "code": "VS Code", "spotify": "Spotify",
    "whatsapp": "WhatsApp", "whatsapproot": "WhatsApp", "notepad": "Notepad", "winword": "Word", "excel": "Excel",
    "powerpnt": "PowerPoint", "zoom": "Zoom", "teams": "Teams", "ms-teams": "Teams", "slack": "Slack",
    "discord": "Discord", "vlc": "VLC", "obs64": "OBS", "onenote": "OneNote", "outlook": "Outlook", "mspaint": "Paint",
    "snippingtool": "Snipping Tool", "telegram": "Telegram", "figma": "Figma", "postman": "Postman",
    "windowsterminal": "Windows Terminal", "wt": "Windows Terminal", "cmd": "Command Prompt", "powershell": "PowerShell",
    "pwsh": "PowerShell", "explorer": "File Explorer", "taskmgr": "Task Manager", "claude": "Claude",
}
# Programs that host other programs' windows: the window's own title is the better name
HOSTS = {"applicationframehost", "wwahost"}
# Never closed by "close everything" (names without .exe)
DEFAULT_PROTECTED = {
    "explorer", "python", "pythonw", "py", "windowsterminal", "wt", "cmd", "powershell", "pwsh", "conhost",
    "claude", "code", "ollama", "taskmgr", "searchhost", "startmenuexperiencehost", "shellexperiencehost",
    "textinputhost", "systemsettings", "lockapp",
}
# Closing these can lose several tabs or windows at once, so they are confirmed even when named
BROWSERS = {"chrome", "msedge", "firefox", "brave", "opera"}
SKIP_TITLES = {"program manager", "windows input experience", "microsoft text input application", "settings"}

WM_CLOSE, WM_SYSCOMMAND = 0x0010, 0x0112
SC_SCREENSAVE, SC_MONITORPOWER = 0xF140, 0xF170
HWND_BROADCAST = 0xFFFF
VK_VOLUME_MUTE, VK_VOLUME_DOWN, VK_VOLUME_UP, KEYEVENTF_KEYUP = 0xAD, 0xAE, 0xAF, 0x0002


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", text.lower().replace(".exe", "")).strip()


class WinApi:
    """The real Windows calls (ctypes only, no extra packages). Tests replace this whole class."""

    def available(self) -> bool:
        return sys.platform == "win32"

    def windows(self) -> list[dict]:
        """Visible top-level windows that are real apps, front to back: [{hwnd, title, exe}]."""
        user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
        found: list[dict] = []
        callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def visit(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):             # hidden, or owned (a dialog)
                return True
            style = user32.GetWindowLongW(hwnd, -20)
            if style & 0x80 and not style & 0x40000:                                     # a tool window
                return True
            cloaked = ctypes.c_int(0)
            dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)                # hidden UWP shells
            length = user32.GetWindowTextLengthW(hwnd)
            if cloaked.value or not length:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if buffer.value.lower() in SKIP_TITLES:
                return True
            pid = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            try:
                exe = Path(psutil.Process(pid.value).name()).stem
            except (psutil.Error, OSError):
                exe = ""
            found.append({"hwnd": int(hwnd), "title": buffer.value, "exe": exe})
            return True

        user32.EnumWindows(callback_type(visit), 0)
        return found

    def foreground(self) -> int:
        return int(ctypes.windll.user32.GetForegroundWindow() or 0)

    def close(self, hwnd: int):
        ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)

    def alive(self, hwnd: int) -> bool:
        return bool(ctypes.windll.user32.IsWindow(hwnd)) and bool(ctypes.windll.user32.IsWindowVisible(hwnd))

    def lock(self):
        ctypes.windll.user32.LockWorkStation()

    def display_off(self):
        ctypes.windll.user32.SendMessageTimeoutW(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, 2, 2, 1000, None)

    def screensaver_set(self) -> bool:
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop") as key:
                return bool(str(winreg.QueryValueEx(key, "SCRNSAVE.EXE")[0]).strip())
        except OSError:
            return False

    def screensaver(self):
        ctypes.windll.user32.SendMessageTimeoutW(ctypes.windll.user32.GetDesktopWindow(), WM_SYSCOMMAND,
                                                 SC_SCREENSAVE, 0, 2, 1000, None)

    def key(self, vk: int, times: int = 1):
        for _ in range(times):
            ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
            ctypes.windll.user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
            time.sleep(0.005)

    def bluetooth(self, state: str | None) -> str:
        """'on', 'off' or 'none' (no Bluetooth radio). With state 'on'/'off' it switches first, then reads it back."""
        return run_bluetooth(state)


class DryApi:
    """A pretend Windows for dry runs and tests: no windows, and nothing is closed, locked, switched or turned."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.radio = "off"

    def available(self) -> bool:
        return True

    def windows(self) -> list[dict]:
        return []

    def foreground(self) -> int:
        return 0

    def close(self, hwnd: int):
        self.calls.append(("close", hwnd))

    def alive(self, hwnd: int) -> bool:
        return False

    def lock(self):
        self.calls.append(("lock",))

    def display_off(self):
        self.calls.append(("display_off",))

    def screensaver_set(self) -> bool:
        return False

    def screensaver(self):
        self.calls.append(("screensaver",))

    def key(self, vk: int, times: int = 1):
        self.calls.append(("key", vk, times))

    def bluetooth(self, state: str | None) -> str:
        if state in ("on", "off"):
            self.calls.append(("bluetooth", state))
            self.radio = state
        return self.radio


# ------------------------------------------------------------------ Bluetooth (Windows' own radio API, through PowerShell)
_BT_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
[Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
[Windows.Devices.Radios.RadioAccessStatus, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
Await ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null
$radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
$bt = $radios | Where-Object { $_.Kind -eq 'Bluetooth' } | Select-Object -First 1
if (-not $bt) { Write-Output 'none'; exit 0 }
$want = '__WANT__'
if ($want -ne '') {
  Await ($bt.SetStateAsync($want)) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null
  Start-Sleep -Milliseconds 700
  $radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
  $bt = $radios | Where-Object { $_.Kind -eq 'Bluetooth' } | Select-Object -First 1
}
Write-Output ([string]$bt.State).ToLower()
"""


def run_bluetooth(state: str | None, timeout: float = 25.0) -> str:
    want = {"on": "On", "off": "Off"}.get(state or "", "")
    script = _BT_SCRIPT.replace("__WANT__", want)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode()
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                           "-EncodedCommand", encoded], capture_output=True, text=True, timeout=timeout,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    answer = (done.stdout or "").strip().lower().splitlines()
    if done.returncode != 0 or not answer or answer[-1] not in ("on", "off", "disabled", "none"):
        raise OSError((done.stderr or done.stdout or "Bluetooth query failed").strip()[:200])
    return {"disabled": "off"}.get(answer[-1], answer[-1])


# ------------------------------------------------------------------ the logic
class SystemControl:
    def __init__(self, cfg: dict | None = None, api=None, sleep=time.sleep):
        self.cfg = cfg or {}
        self.api = api or WinApi()
        self.sleep = sleep
        extra = {_norm(str(x)) for x in (self.cfg.get("protected") or [])}
        self.protected = {_norm(x) for x in DEFAULT_PROTECTED} | extra
        self.close_wait = float(self.cfg.get("close_wait_s", 3.0))

    # -------------------------------------------------- what is open
    def _name(self, w: dict) -> str:
        exe = _norm(w["exe"])
        if exe in HOSTS or not exe:
            return re.sub(r"\s+[-–—]\s+.*$", "", w["title"]).strip() or w["title"]
        raw = w["exe"]
        if exe in FRIENDLY:
            return FRIENDLY[exe]
        return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", raw) if not raw.islower() else raw.replace("-", " ").title()

    def apps(self) -> list[dict]:
        """The open apps, front-most first: [{name, exe, titles, hwnds, protected, front}]. The JARVIS screen is listed
        but always protected."""
        front = self.api.foreground()
        grouped: dict[str, dict] = {}
        for w in self.api.windows():
            name = self._name(w)
            exe = _norm(w["exe"]) or _norm(name)
            hud = w["title"].startswith(HUD_TITLE)
            key = "jarvis-screen" if hud else (name.lower() if _norm(w["exe"]) in HOSTS else exe)
            app = grouped.setdefault(key, {"name": "The JARVIS screen" if hud else name, "exe": exe, "titles": [],
                                           "hwnds": [], "protected": hud or exe in self.protected, "front": False})
            app["titles"].append(w["title"])
            app["hwnds"].append(w["hwnd"])
            app["front"] = app["front"] or w["hwnd"] == front
        return list(grouped.values())

    def foreground(self) -> dict | None:
        return next((a for a in self.apps() if a["front"]), None)

    def now_playing(self) -> dict | None:
        """What is playing or being watched, read from window titles: YouTube in a browser, or Spotify."""
        for app in self.apps():
            for title in app["titles"]:
                if app["exe"] in BROWSERS and re.search(r"\byoutube\b", title, re.I):
                    clean = re.sub(r"\s*[-–—]\s*(?:YouTube|Google Chrome|Microsoft.? Edge|Mozilla Firefox|Brave).*$", "", title,
                                   flags=re.I)
                    clean = re.sub(r"^\(\d+\)\s*", "", clean).strip()          # YouTube's "(3) " notification count
                    if clean and clean.lower() != "youtube":
                        return {"service": "YouTube", "title": clean, "app": app["name"]}
                if app["exe"] == "spotify" and " - " in title:
                    return {"service": "Spotify", "title": title, "app": app["name"]}
        return None

    # -------------------------------------------------- closing
    def match(self, spoken: str) -> list[dict]:
        """Open apps that the spoken name refers to ("calculator", "chrome", "spotify and zoom" is split by the caller)."""
        want = _norm(spoken)
        want = re.sub(r"^(?:the |my |a )+", "", want).strip()
        want = re.sub(r"\s+(?:app|application|program|window|windows)$", "", want).strip()
        if len(want) < 2:
            return []
        hits = []
        for app in self.apps():
            if app["name"] == "The JARVIS screen" and "jarvis" not in want:
                continue                                                  # "close chrome" is never about JARVIS's own window
            forms = {_norm(app["name"]), app["exe"], *(_norm(t) for t in app["titles"])}
            if any(want == f or re.search(rf"\b{re.escape(want)}\b", f) for f in forms if f):
                hits.append(app)
        exact = [a for a in hits if want in (_norm(a["name"]), a["exe"])]
        return exact or hits

    def closable(self, apps: list[dict]) -> tuple[list[dict], list[dict]]:
        """(apps that may be closed, apps left alone because they are protected)."""
        return [a for a in apps if not a["protected"]], [a for a in apps if a["protected"]]

    def needs_confirmation(self, apps: list[dict], everything: bool) -> bool:
        return everything or any(a["exe"] in BROWSERS or len(a["hwnds"]) >= 4 for a in apps)

    def close(self, apps: list[dict]) -> dict:
        """Ask each app's windows to close (like the x). Returns {'closed': [names], 'left': [names]}; an app that is
        still open afterwards (for example asking "save changes?") is reported, never forced."""
        for app in apps:
            for hwnd in app["hwnds"]:
                self.api.close(hwnd)
        end = time.monotonic() + self.close_wait
        while time.monotonic() < end and any(self.api.alive(h) for a in apps for h in a["hwnds"]):
            self.sleep(0.2)
        closed = [a["name"] for a in apps if not any(self.api.alive(h) for h in a["hwnds"])]
        return {"closed": closed, "left": [a["name"] for a in apps if a["name"] not in closed]}

    # -------------------------------------------------- the laptop
    def status(self) -> dict:
        memory = psutil.virtual_memory()
        root = Path(sys.executable).anchor or "C:\\"
        disk = psutil.disk_usage(root)
        battery = psutil.sensors_battery()
        gb = 1024 ** 3
        return {
            "cpu": round(psutil.cpu_percent(interval=0.4)),
            "ram": {"percent": round(memory.percent), "used": round(memory.used / gb, 1), "total": round(memory.total / gb, 1),
                    "free": round(memory.available / gb, 1)},
            "disk": {"percent": round(disk.percent), "free": round(disk.free / gb), "total": round(disk.total / gb)},
            "battery": None if battery is None else {"percent": round(battery.percent), "plugged": bool(battery.power_plugged)},
            "uptime_h": round((time.time() - psutil.boot_time()) / 3600, 1),
        }

    def bluetooth(self, state: str | None) -> dict:
        """Read (state None) or switch Bluetooth, then report what it is NOW (it is read back before anything is claimed)."""
        before = self.api.bluetooth(None)
        if state is None or before == "none":
            return {"state": before, "changed": False}
        if before == state:
            return {"state": before, "changed": False, "already": True}
        after = self.api.bluetooth(state)
        return {"state": after, "changed": after == state, "failed": after != state}

    def screen(self, kind: str) -> dict:
        """lock | display_off | screensaver (with no screen saver set, the display is turned off instead)."""
        if kind == "lock":
            self.api.lock()
            return {"kind": "lock"}
        if kind == "screensaver" and self.api.screensaver_set():
            self.api.screensaver()
            return {"kind": "screensaver"}
        self.api.display_off()
        return {"kind": "display_off", "no_saver": kind == "screensaver"}

    def volume(self, action: str, steps: int = 5, level: int | None = None) -> dict:
        """Volume by the keyboard's own volume keys (each press is 2 percent). 'set' goes to the bottom first, then up."""
        if action == "mute":
            self.api.key(VK_VOLUME_MUTE)
            return {"action": "mute"}
        if action == "set" and level is not None:
            level = max(0, min(100, int(level)))
            self.api.key(VK_VOLUME_DOWN, 50)
            self.api.key(VK_VOLUME_UP, level // 2)
            return {"action": "set", "level": level}
        steps = max(1, min(25, int(steps)))
        self.api.key(VK_VOLUME_UP if action == "up" else VK_VOLUME_DOWN, steps)
        return {"action": action, "steps": steps}
