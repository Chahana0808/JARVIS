"""System control (Phase 4): what is open, closing apps, the state of the laptop, Bluetooth, volume, locking, and
read-only questions about settings (internet, Wi-Fi, energy saver, hotspot, night light, airplane mode).

Everything that touches Windows lives in `WinApi`, so the logic can be tested with a pretend one. Rules that keep this safe:

  * Windows are closed the polite way (WM_CLOSE, like pressing the x), so an app with unsaved work asks you first.
    Nothing is killed. An app that does not close is reported, not forced.
  * Only the terminal JARVIS runs in and the JARVIS screen are protected (C's rule). Anything else can be closed, but an app
    that looks busy (using the processor, running a command, not responding) is mentioned first and needs a second yes.
  * "Close everything" and closing a browser always list what will happen and wait for a spoken yes.
  * JARVIS can lock the screen. He does not turn the display off, start a screen saver or change settings it is not asked about.
"""
import base64
import ctypes
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import psutil

HUD_TITLE = "J.A.R.V.I.S"
MY_SCREEN = "The JARVIS screen"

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
# Never closed (names without .exe): the terminal JARVIS runs in, JARVIS's own process, and the parts of Windows that
# draw the taskbar and menus. (C's rule: everything else may be closed, with a warning when it looks busy.)
DEFAULT_PROTECTED = {
    "python", "pythonw", "py", "windowsterminal", "wt", "cmd", "powershell", "pwsh", "conhost", "openconsole",
    "searchhost", "startmenuexperiencehost", "shellexperiencehost", "textinputhost", "lockapp",
}
# Other names people use for apps (a spoken name is matched against these as well as the real names)
_BROWSER_NAMES = ("chrome", "edge", "firefox", "brave", "opera")
APP_ALIASES = {
    "browser": _BROWSER_NAMES, "web browser": _BROWSER_NAMES, "internet browser": _BROWSER_NAMES, "google": ("chrome",),
    "calc": ("calculator",), "calculater": ("calculator",), "calculators": ("calculator",),
    "files": ("file explorer",), "file manager": ("file explorer",), "windows explorer": ("file explorer",),
    "my files": ("file explorer",), "folders": ("file explorer",),
    "vscode": ("vs code", "code"), "visual studio code": ("vs code", "code"), "visual studio": ("vs code", "code"), "code": ("vs code",),
    "microsoft word": ("word",), "ms word": ("word",), "winword": ("word",), "word processor": ("word",),
    "microsoft excel": ("excel",), "ms excel": ("excel",), "spreadsheet": ("excel",),
    "powerpoint": ("powerpnt", "powerpoint"), "microsoft powerpoint": ("powerpoint",), "ppt": ("powerpoint",), "slides": ("powerpoint",),
    "microsoft teams": ("teams",), "ms teams": ("teams",),
    "whats app": ("whatsapp",), "what app": ("whatsapp",), "whatsapp web": ("whatsapp",),
    "notes": ("notepad",), "note pad": ("notepad",), "text editor": ("notepad",),
    "paint": ("mspaint", "paint"), "snipping": ("snipping tool",), "screenshot tool": ("snipping tool",),
    "music": ("spotify",), "music player": ("spotify",), "spotify app": ("spotify",),
    "claude code": ("claude",), "claude app": ("claude",), "claude desktop": ("claude",),
    "task manager": ("taskmgr", "task manager"),
}
# Closing these can lose several tabs or windows at once, so they are confirmed even when named
BROWSERS = {"chrome", "msedge", "firefox", "brave", "opera"}
# Programs a busy app may be running underneath (a command, a build, a script): seeing one means "a task is running"
TASK_PROGRAMS = {"node", "python", "pythonw", "powershell", "pwsh", "cmd", "bash", "git", "npm", "pip", "dotnet", "java",
                 "cargo", "rustc", "gcc", "make", "ffmpeg", "7z", "robocopy"}
# Launchers: their process tree holds everything started from them, so only the program itself is judged busy or not
NO_DESCEND = {"explorer", "applicationframehost", "searchhost", "startmenuexperiencehost"}
SKIP_TITLES = {"program manager", "windows input experience", "microsoft text input application"}   # ("settings" was here once: a parked Settings window is cloaked, so the
#                                                                                   cloak check skips it, and a real open Settings must be listed and closable)

WM_CLOSE = 0x0010
HWND_BROADCAST = 0xFFFF
VK_VOLUME_MUTE, VK_VOLUME_DOWN, VK_VOLUME_UP = 0xAD, 0xAE, 0xAF


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", text.lower().replace(".exe", "")).strip()


def _clean_error(text: str) -> str:
    """PowerShell run without a console wraps its errors in CLIXML (progress records first), which hid the real reason in
    the log. Pull the error text out of it."""
    if "#< CLIXML" not in text:
        return text.strip()
    errors = re.findall(r'<S S="Error">(.*?)</S>', text, flags=re.S)
    message = " ".join(errors).replace("_x000D__x000A_", " ").replace("&lt;", "<").replace("&gt;", ">")
    return re.sub(r"\s+", " ", message).strip() or "PowerShell failed (no error text)"


def _powershell(script: str, timeout: float = 25.0) -> str:
    script = "$ProgressPreference = 'SilentlyContinue'\n" + script          # no progress records in the output
    encoded = base64.b64encode(script.encode("utf-16-le")).decode()
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                           "-EncodedCommand", encoded], capture_output=True, text=True, timeout=timeout,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode != 0:
        raise OSError(_clean_error(done.stderr or done.stdout or "PowerShell failed")[:300])
    return (done.stdout or "").strip()


class WinApi:
    """The real Windows calls (ctypes, PowerShell, the registry). Tests replace this whole class."""

    def available(self) -> bool:
        return sys.platform == "win32"

    # -------------------------------------------------- windows
    def windows(self) -> list[dict]:
        """Visible top-level windows that are real apps, front to back: [{hwnd, title, exe, pid}]."""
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
            found.append({"hwnd": int(hwnd), "title": buffer.value, "exe": exe, "pid": int(pid.value)})
            return True

        user32.EnumWindows(callback_type(visit), 0)
        return found

    def foreground(self) -> int:
        return int(ctypes.windll.user32.GetForegroundWindow() or 0)

    def close(self, hwnd: int):
        ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)

    def alive(self, hwnd: int) -> bool:
        return bool(ctypes.windll.user32.IsWindow(hwnd)) and bool(ctypes.windll.user32.IsWindowVisible(hwnd))

    def hung(self, hwnd: int) -> bool:
        return bool(ctypes.windll.user32.IsHungAppWindow(hwnd))

    def probe(self, pids: list[int], seconds: float = 0.6, descend: bool = True) -> dict:
        """How busy are these programs and everything they started? {'cpu': percent of one core, 'tasks': [program names]}
        (descend=False looks at the programs themselves only: File Explorer is the parent of everything you ever launched
        from it, which says nothing about whether Explorer itself is busy.)"""
        procs: dict[int, psutil.Process] = {}
        for pid in pids:
            try:
                top = psutil.Process(pid)
                for p in [top, *(top.children(recursive=True) if descend else [])]:
                    procs[p.pid] = p
            except psutil.Error:
                continue
        for p in procs.values():
            try:
                p.cpu_percent(None)
            except psutil.Error:
                pass
        time.sleep(seconds)
        cpu, tasks = 0.0, set()
        for pid, p in procs.items():
            try:
                cpu += p.cpu_percent(None)
                if pid not in pids and _norm(p.name()) in TASK_PROGRAMS:
                    tasks.add(_norm(p.name()))
            except psutil.Error:
                continue
        return {"cpu": round(cpu), "tasks": sorted(tasks)}

    # -------------------------------------------------- the screen
    def lock(self):
        ctypes.windll.user32.LockWorkStation()

    # -------------------------------------------------- radios and settings (read-only unless stated)
    def bluetooth(self, state: str | None) -> str:
        """'on', 'off' or 'none' (no Bluetooth radio). With state 'on'/'off' it switches first, then reads it back."""
        return run_bluetooth(state)

    def wifi_radio(self, state: str | None) -> str:
        """'on', 'off' or 'none' (no Wi-Fi radio). With state 'on'/'off' it switches first, then reads it back."""
        return run_radio("WiFi", state)

    def wifi_profiles(self) -> list[str]:
        """The names of the Wi-Fi networks this laptop has joined before."""
        try:
            out = subprocess.run(["netsh", "wlan", "show", "profiles"], capture_output=True, text=True, timeout=6,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        except (OSError, subprocess.SubprocessError):
            return []
        return [line.split(":", 1)[1].strip() for line in out.splitlines() if "All User Profile" in line and ":" in line]

    def wifi_connect(self, name: str) -> bool:
        """Join one of the saved networks. True if Windows accepted the request (the caller checks the result)."""
        try:
            done = subprocess.run(["netsh", "wlan", "connect", f"name={name}"], capture_output=True, text=True, timeout=10,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            return False
        return done.returncode == 0

    def brightness(self, level: int | None = None) -> int | None:
        return run_brightness(level)

    def internet(self) -> bool:
        for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
            try:
                socket.create_connection((host, port), timeout=2).close()
                return True
            except OSError:
                continue
        return False

    def wifi(self) -> dict:
        """{'ssid': name or None, 'signal': percent or None, 'present': a Wi-Fi adapter exists}"""
        try:
            out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True, timeout=6,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        except (OSError, subprocess.SubprocessError):
            return {"ssid": None, "signal": None, "present": False}
        fields = {}
        for line in out.splitlines():
            key, _, value = line.partition(":")
            if value:
                fields.setdefault(key.strip().lower(), value.strip())
        connected = fields.get("state", "").lower() == "connected"
        signal = fields.get("signal", "").rstrip("%")
        return {"ssid": fields.get("ssid") if connected else None, "signal": int(signal) if signal.isdigit() else None,
                "present": bool(fields)}

    def energy_saver(self) -> bool | None:
        class Status(ctypes.Structure):
            _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte),
                        ("saver", ctypes.c_ubyte), ("life", ctypes.c_ulong), ("full", ctypes.c_ulong)]

        status = Status()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return None
        return bool(status.saver & 1)

    def airplane(self) -> bool | None:
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\RadioManagement") as key:
                return bool(winreg.QueryValueEx(key, "SystemRadioState")[0])
        except OSError:
            return None

    def night_light(self) -> bool | None:
        """Night light, read from the settings Windows keeps for it. None when that record is absent or unrecognised."""
        try:
            import winreg

            path = (r"Software\Microsoft\Windows\CurrentVersion\CloudStore\Store\DefaultAccount\Current"
                    r"\default$windows.data.bluelightreduction.bluelightreductionstate\windows.data.bluelightreduction.bluelightreductionstate")
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                data = bytes(winreg.QueryValueEx(key, "Data")[0])
        except OSError:
            return None
        if len(data) > 18 and data[18] == 0x15:
            return True
        if len(data) > 18 and data[18] == 0x13:
            return False
        return None

    def hotspot(self) -> str | None:
        """'on', 'off' or None (cannot tell, for instance with no connection to share)."""
        try:
            out = _powershell(_HOTSPOT_SCRIPT, 20).lower().splitlines()
        except (OSError, subprocess.SubprocessError):
            return None
        return out[-1] if out and out[-1] in ("on", "off") else None

    # -------------------------------------------------- sound
    def volume(self, action: str, level: float | None = None) -> dict:
        """Master volume through Windows' audio API. action: get | set (level 0 to 1) | mute | unmute."""
        script = _AUDIO_SCRIPT
        if action == "set":
            script += f"\n[Audio]::Volume = {max(0.0, min(1.0, float(level))):.3f}"
        elif action in ("mute", "unmute"):
            script += f"\n[Audio]::Mute = ${'true' if action == 'mute' else 'false'}"
        script += "\n$v = [Audio]::Volume\n$m = [Audio]::Mute\nif ($v -ne $null) { Write-Output ([string]::Format('{0:0.000} {1}', $v, $m)) }"
        lines = _powershell(script, 25).splitlines()
        parts = lines[-1].split() if lines else []
        if len(parts) != 2:
            raise OSError("Windows would not give the volume")        # (the audio service is out of reach: use the keys)
        return {"level": round(float(parts[0]) * 100), "muted": parts[1].lower() == "true"}

    def key(self, vk: int, times: int = 1):
        for _ in range(times):
            ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
            ctypes.windll.user32.keybd_event(vk, 0, 0x0002, 0)
            time.sleep(0.005)


# ------------------------------------------------------------------ PowerShell scripts (Windows' own APIs)
_BT_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
[Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
[Windows.Devices.Radios.RadioAccessStatus, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
Await ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null
$radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
$bt = $radios | Where-Object { $_.Kind -eq '__KIND__' } | Select-Object -First 1
if (-not $bt) { Write-Output 'none'; exit 0 }
$want = '__WANT__'
if ($want -ne '') {
  Await ($bt.SetStateAsync($want)) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null
  Start-Sleep -Milliseconds 700
  $radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
  $bt = $radios | Where-Object { $_.Kind -eq '__KIND__' } | Select-Object -First 1
}
Write-Output ([string]$bt.State).ToLower()
"""

_HOTSPOT_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
try {
  [Windows.Networking.Connectivity.NetworkInformation, Windows.Networking.Connectivity, ContentType = WindowsRuntime] | Out-Null
  [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager, Windows.Networking.NetworkOperators, ContentType = WindowsRuntime] | Out-Null
  $profile = [Windows.Networking.Connectivity.NetworkInformation]::GetInternetConnectionProfile()
  if (-not $profile) { Write-Output 'unknown'; exit 0 }
  $manager = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager]::CreateFromConnectionProfile($profile)
  Write-Output ([string]$manager.TetheringOperationalState).ToLower()
} catch { Write-Output 'unknown' }
"""

_AUDIO_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System.Runtime.InteropServices;
[Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IAudioEndpointVolume {
  int f(); int g(); int h(); int i();
  int SetMasterVolumeLevelScalar(float fLevel, System.Guid pguidEventContext);
  int j();
  int GetMasterVolumeLevelScalar(out float pfLevel);
  int k(); int l(); int m(); int n();
  int SetMute([MarshalAs(UnmanagedType.Bool)] bool bMute, System.Guid pguidEventContext);
  int GetMute(out bool pbMute);
}
[Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDevice { int Activate(ref System.Guid id, int clsCtx, int activationParams, out IAudioEndpointVolume aev); }
[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDeviceEnumerator { int f(); int GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice endpoint); }
[ComImport, Guid("BCDE0395-E52F-46C2-BA52-9E1E0E55B7E1")] class MMDeviceEnumeratorComObject { }
public class Audio {
  static IAudioEndpointVolume Vol() {
    var enumerator = new MMDeviceEnumeratorComObject() as IMMDeviceEnumerator;
    IMMDevice dev = null; Marshal.ThrowExceptionForHR(enumerator.GetDefaultAudioEndpoint(0, 1, out dev));
    IAudioEndpointVolume epv = null; var epvid = typeof(IAudioEndpointVolume).GUID;
    Marshal.ThrowExceptionForHR(dev.Activate(ref epvid, 23, 0, out epv)); return epv;
  }
  public static float Volume {
    get { float v = -1; Marshal.ThrowExceptionForHR(Vol().GetMasterVolumeLevelScalar(out v)); return v; }
    set { Marshal.ThrowExceptionForHR(Vol().SetMasterVolumeLevelScalar(value, System.Guid.Empty)); }
  }
  public static bool Mute {
    get { bool mute; Marshal.ThrowExceptionForHR(Vol().GetMute(out mute)); return mute; }
    set { Marshal.ThrowExceptionForHR(Vol().SetMute(value, System.Guid.Empty)); }
  }
}
'@
"""


def run_radio(kind: str, state: str | None, timeout: float = 25.0) -> str:
    """A radio's state ('on', 'off' or 'none' when there is no such radio); kind is Windows' name for it: Bluetooth or WiFi.
    With state 'on'/'off' it is switched first and then read back."""
    want = {"on": "On", "off": "Off"}.get(state or "", "")
    answer = _powershell(_BT_SCRIPT.replace("__WANT__", want).replace("__KIND__", kind), timeout).lower().splitlines()
    if not answer or answer[-1] not in ("on", "off", "disabled", "none"):
        raise OSError(f"{kind} query failed")
    return {"disabled": "off"}.get(answer[-1], answer[-1])


def run_bluetooth(state: str | None, timeout: float = 25.0) -> str:
    return run_radio("Bluetooth", state, timeout)


# ---- screen brightness (the laptop's own display, through Windows' WMI)
_BRIGHT_GET = "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Select-Object -First 1).CurrentBrightness"
_BRIGHT_SET = ("Invoke-CimMethod -InputObject (Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | "
               "Select-Object -First 1) -MethodName WmiSetBrightness -Arguments @{Timeout=1; Brightness=__LEVEL__} | Out-Null; "
               "Start-Sleep -Milliseconds 400; ")


def run_brightness(level: int | None, timeout: float = 20.0) -> int | None:
    """The display's brightness in percent (read, or set first when level is given). None if this display has no controls."""
    script = "$ErrorActionPreference = 'Stop'\n"
    if level is not None:
        script += _BRIGHT_SET.replace("__LEVEL__", str(max(0, min(100, int(level)))))
    try:
        out = _powershell(script + _BRIGHT_GET, timeout).strip().splitlines()
    except OSError:
        return None
    return int(out[-1]) if out and out[-1].strip().isdigit() else None


class DryApi:
    """A pretend Windows for dry runs and tests: no windows, and nothing is closed, locked, switched or turned."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.radio = "off"
        self.wifi_state = "on"
        self.ssid = "HomeNet"
        self.bright = 60
        self.sound = {"level": 30, "muted": False}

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

    def hung(self, hwnd: int) -> bool:
        return False

    def probe(self, pids, seconds: float = 0.6, descend: bool = True) -> dict:
        return {"cpu": 0, "tasks": []}

    def lock(self):
        self.calls.append(("lock",))

    def bluetooth(self, state: str | None) -> str:
        if state in ("on", "off"):
            self.calls.append(("bluetooth", state))
            self.radio = state
        return self.radio

    def internet(self) -> bool:
        return True

    def wifi(self) -> dict:
        return {"ssid": self.ssid, "signal": 80, "present": True}

    def wifi_radio(self, state: str | None) -> str:
        if state in ("on", "off"):
            self.calls.append(("wifi", state))
            self.wifi_state = state
            if state == "off":
                self.ssid = None
        return self.wifi_state

    def wifi_profiles(self) -> list[str]:
        return ["HomeNet", "Campus WiFi", "Cafe"]

    def wifi_connect(self, name: str) -> bool:
        self.calls.append(("connect", name))
        self.ssid = name
        return True

    def brightness(self, level: int | None = None) -> int | None:
        if level is not None:
            self.calls.append(("brightness", level))
            self.bright = max(0, min(100, int(level)))
        return self.bright

    def energy_saver(self):
        return False

    def airplane(self):
        return False

    def night_light(self):
        return False

    def hotspot(self):
        return "off"

    def key(self, vk: int, times: int = 1):
        self.calls.append(("key", vk, times))

    def volume(self, action: str, level: float | None = None) -> dict:
        self.calls.append(("volume", action, level))
        if action == "set":
            self.sound["level"] = round(max(0.0, min(1.0, level)) * 100)
        elif action in ("mute", "unmute"):
            self.sound["muted"] = action == "mute"
        return dict(self.sound)


# ------------------------------------------------------------------ the logic
class SystemControl:
    def __init__(self, cfg: dict | None = None, api=None, sleep=time.sleep):
        self.cfg = cfg or {}
        self.api = api or WinApi()
        self.sleep = sleep
        extra = {_norm(str(x)) for x in (self.cfg.get("protected") or [])}
        self.protected = {_norm(x) for x in DEFAULT_PROTECTED} | extra
        self.close_wait = float(self.cfg.get("close_wait_s", 3.0))
        self.busy_cpu = float(self.cfg.get("busy_cpu", 20))            # percent of one processor core
        self.last_error = ""                                           # why Windows' audio could not be used last time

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
        """The open apps, front-most first: [{name, exe, titles, hwnds, pids, protected, front}]. The JARVIS screen is
        listed but always protected."""
        front = self.api.foreground()
        grouped: dict[str, dict] = {}
        for w in self.api.windows():
            name = self._name(w)
            exe = _norm(w["exe"]) or _norm(name)
            hud = w["title"].startswith(HUD_TITLE)
            key = "jarvis-screen" if hud else (name.lower() if _norm(w["exe"]) in HOSTS else exe)
            app = grouped.setdefault(key, {"name": MY_SCREEN if hud else name, "exe": exe, "titles": [], "hwnds": [],
                                           "pids": [], "protected": hud or exe in self.protected, "front": False})
            app["titles"].append(w["title"])
            app["hwnds"].append(w["hwnd"])
            if w.get("pid") and w["pid"] not in app["pids"]:
                app["pids"].append(w["pid"])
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
        """Open apps that the spoken name refers to ("calculator", "chrome", "the browser", "file explorer"; the caller splits
        "a and b"). Common other names work too (see APP_ALIASES)."""
        want = _norm(spoken)
        want = re.sub(r"^(?:the |my |a |an |this |that )+", "", want).strip()
        want = re.sub(r"^(?:all|every)\s+(?:of\s+)?(?:the\s+|my\s+)?", "", want).strip()               # "close all chrome profiles"
        want = re.sub(r"\s+(?:app|application|program|window|windows|thing|profiles?|tabs?|instances?)$", "", want).strip()
        if len(want) < 2:
            return []
        wants = {want} | set(APP_ALIASES.get(want, ()))
        hits = []
        for app in self.apps():
            if app["name"] == MY_SCREEN and "jarvis" not in want:
                continue                                                  # "close chrome" is never about JARVIS's own window
            forms = {_norm(app["name"]), app["exe"], *(_norm(t) for t in app["titles"])}
            if any(w == f or re.search(rf"\b{re.escape(w)}\b", f) for w in wants for f in forms if f):
                hits.append(app)
        exact = [a for a in hits if any(w in (_norm(a["name"]), a["exe"]) for w in wants)]
        return exact or hits

    def closable(self, apps: list[dict]) -> tuple[list[dict], list[dict]]:
        """(apps that may be closed, apps left alone because they are protected)."""
        return [a for a in apps if not a["protected"]], [a for a in apps if a["protected"]]

    def needs_confirmation(self, apps: list[dict], everything: bool) -> bool:
        return everything or any(a["exe"] in BROWSERS or len(a["hwnds"]) >= 4 for a in apps)

    def busy(self, apps: list[dict]) -> dict[str, str]:
        """{app name: why} for apps that look as if a task is running: not responding, using the processor, or running
        a command underneath. It is a guess from what Windows shows, so it only ever triggers a question."""
        out = {}
        for app in apps:
            if any(self.api.hung(h) for h in app["hwnds"]):
                out[app["name"]] = "is not responding"
                continue
            probe = self.api.probe(app.get("pids") or [], descend=app["exe"] not in NO_DESCEND)
            if probe["tasks"]:
                shown = ", ".join(probe["tasks"][:2])
                out[app["name"]] = f"is running {shown}"
            elif probe["cpu"] >= self.busy_cpu:
                out[app["name"]] = f"is working hard (using {probe['cpu']} percent of a processor core)"
        return out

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

    def setting(self, name: str) -> dict:
        """Read-only questions about the laptop's settings. Returns {'name', 'known', 'on' (True/False/None), 'detail'}.
        Nothing is ever changed here."""
        api = self.api
        if name == "internet":
            up = api.internet()
            wifi = api.wifi()
            return {"name": name, "known": True, "on": up,
                    "detail": wifi["ssid"] if up and wifi.get("ssid") else None, "signal": wifi.get("signal")}
        if name in ("wifi", "network"):
            wifi = api.wifi()
            if not wifi.get("present"):
                return {"name": "wifi", "known": False, "on": None, "detail": None, "absent": True}
            return {"name": "wifi", "known": True, "on": wifi["ssid"] is not None, "detail": wifi["ssid"], "signal": wifi.get("signal")}
        if name == "energy_saver":
            value = api.energy_saver()
        elif name == "airplane":
            value = api.airplane()
        elif name == "night_light":
            value = api.night_light()
        elif name == "hotspot":
            state = api.hotspot()
            value = None if state is None else state == "on"
        else:
            return {"name": name, "known": False, "on": None, "detail": None}
        return {"name": name, "known": value is not None, "on": value, "detail": None}

    def bluetooth(self, state: str | None) -> dict:
        """Read (state None) or switch Bluetooth, then report what it is NOW (it is read back before anything is claimed)."""
        before = self.api.bluetooth(None)
        if state is None or before == "none":
            return {"state": before, "changed": False}
        if before == state:
            return {"state": before, "changed": False, "already": True}
        after = self.api.bluetooth(state)
        return {"state": after, "changed": after == state, "failed": after != state}

    def wifi_power(self, state: str | None) -> dict:
        """Read (state None) or switch the Wi-Fi radio, then report what it is NOW (read back, like Bluetooth)."""
        before = self.api.wifi_radio(None)
        if state is None or before == "none":
            return {"state": before, "changed": False}
        if before == state:
            return {"state": before, "changed": False, "already": True}
        after = self.api.wifi_radio(state)
        return {"state": after, "changed": after == state, "failed": after != state}

    def connect_wifi(self, spoken: str) -> dict:
        """Join a network the laptop already knows, by the name it was said as. Returns {'found', 'name', 'connected'}."""
        from rapidfuzz import fuzz

        want = _norm(spoken)
        want = re.sub(r"^(?:the |my )+|(?: wifi| wi fi| network| connection)$", "", want).strip()
        best, score = None, 0
        for name in self.api.wifi_profiles():
            got = _norm(name)
            ratio = 100 if got == want else fuzz.ratio(got, want)
            if want and (want in got or got in want):
                ratio = max(ratio, 90)
            if ratio > score:
                best, score = name, ratio
        if best is None or score < 75:
            return {"found": False, "name": spoken}
        if not self.api.wifi_connect(best):
            return {"found": True, "name": best, "connected": False}
        for _ in range(8):                                                 # joining takes a few seconds: wait, then check
            if (self.api.wifi() or {}).get("ssid") == best:
                return {"found": True, "name": best, "connected": True}
            self.sleep(1.0)
        return {"found": True, "name": best, "connected": (self.api.wifi() or {}).get("ssid") == best}

    def brightness(self, action: str, steps: int = 5, level: int | None = None) -> dict:
        """The brightness of the laptop's own screen: up, down (about 5 percent per step), set, or just read it."""
        now = self.api.brightness(None)
        if now is None:
            return {"error": "none"}
        if action == "get":
            return {"action": "get", "level": now}
        if action == "set" and level is not None:
            target = max(0, min(100, int(level)))
        else:
            step = 5 * max(1, min(20, int(steps)))
            target = max(0, min(100, now + (step if action == "up" else -step)))
        after = self.api.brightness(target)
        if after is None:
            return {"error": "failed", "level": now}
        return {"action": action, "level": after, "was": now, "failed": after != target}

    def screen(self, kind: str = "lock") -> dict:
        """Lock the screen. That is all JARVIS does to the display: no turning it off, no screen saver."""
        self.api.lock()
        return {"kind": "lock"}

    def volume(self, action: str, steps: int = 5, level: int | None = None) -> dict:
        """Volume through Windows' audio API, so the real level is known and reported. 'up'/'down' move 2 percent per
        step. If Windows will not hand over the audio controls, the keyboard's volume keys are used instead (the level
        is then unknown)."""
        if self._audio_dead:                                  # known not to work on this laptop: no slow PowerShell try each time
            if action == "get":
                return {"action": "get", "level": None, "muted": None, "unreadable": True}
            return self._volume_keys(action, max(1, min(25, int(steps))), level)
        if action == "get":                                   # "what's my volume": never touch the keys just to look
            try:
                return {"action": "get", **self.api.volume("get")}
            except (OSError, subprocess.SubprocessError, ValueError, IndexError) as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"[:200]
                self._note_audio_failure(exc)
                return {"action": "get", "level": None, "muted": None, "unreadable": True}
        try:
            if action in ("mute", "unmute"):
                return {"action": action, **self.api.volume(action)}
            if action == "set" and level is not None:
                return {"action": "set", **self.api.volume("set", max(0, min(100, int(level))) / 100)}
            steps = max(1, min(25, int(steps)))
            now = self.api.volume("get")["level"]
            target = max(0, min(100, now + (2 * steps if action == "up" else -2 * steps)))
            return {"action": action, "steps": steps, **self.api.volume("set", target / 100)}
        except (OSError, subprocess.SubprocessError, ValueError, IndexError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"[:160]
            self._note_audio_failure(exc)
            return self._volume_keys(action, steps, level)

    _audio_dead = False

    def _note_audio_failure(self, exc: Exception):
        """On C's laptop Windows' audio class (MMDeviceEnumerator, 0x80040154 'class not registered') is missing, so reading or setting the
        exact level can never work. Remember that and go straight to the volume keys."""
        if "80040154" in str(exc) or "not registered" in str(exc).lower():
            self._audio_dead = True

    def _volume_keys(self, action: str, steps: int, level: int | None) -> dict:
        if action in ("mute", "unmute"):
            self.api.key(VK_VOLUME_MUTE)                                  # a toggle: the key cannot say which it was
            return {"action": action, "level": None, "muted": None, "keys": True}
        if action == "set" and level is not None:
            level = max(0, min(100, int(level)))
            self.api.key(VK_VOLUME_DOWN, 50)
            self.api.key(VK_VOLUME_UP, level // 2)
            return {"action": "set", "level": level, "muted": False, "keys": True}
        steps = max(1, min(25, int(steps)))
        self.api.key(VK_VOLUME_UP if action == "up" else VK_VOLUME_DOWN, steps)
        return {"action": action, "steps": steps, "level": None, "muted": None, "keys": True}


def runs_on_windows() -> bool:
    return sys.platform == "win32"
