"""Hands (Phase 6, part 3): the keyboard and the mouse, through Windows' own SendInput (nothing is installed).

JARVIS uses them only inside one app he has brought to the front (WhatsApp), and only for what C asked: click a chat, type a
message, press Enter after her spoken yes. Every method sends to whatever window is in front, so the caller must check that
(`foreground_pid`) before using them. A dry run uses DryHands, which only writes down what it would have done.
"""
import contextlib
import ctypes
import sys
import time
from ctypes import wintypes

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0002, 0x0004
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, MOUSEEVENTF_WHEEL = 0x0002, 0x0004, 0x0800
VK = {"enter": 0x0D, "backspace": 0x08, "escape": 0x1B, "esc": 0x1B, "tab": 0x09, "delete": 0x2E, "down": 0x28, "up": 0x26,
      "end": 0x23, "home": 0x24, "ctrl": 0x11, "shift": 0x10, "alt": 0x12, "a": 0x41, "f": 0x46, "n": 0x4E, "v": 0x56}


class _MouseInput(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _KeyInput(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _HardwareInput(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _Union(ctypes.Union):
    _fields_ = [("mi", _MouseInput), ("ki", _KeyInput), ("hi", _HardwareInput)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _Union)]


@contextlib.contextmanager
def real_pixels():
    """For the length of the block this thread works in real screen pixels (the display may be scaled), the same unit the
    screen reader measures in."""
    user32, previous = ctypes.windll.user32, None
    try:
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        previous = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass
    try:
        yield
    finally:
        if previous:
            try:
                user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(previous))
            except (AttributeError, OSError):
                pass


class FocusLost(OSError):
    """The program that was supposed to have the keyboard no longer has it: nothing more is typed or clicked."""


def key_codes(combo: str) -> list[int]:
    """'ctrl+a' -> [0x11, 0x41]; 'enter' -> [0x0D]. Raises ValueError for a key that is not known."""
    codes = []
    for part in combo.lower().split("+"):
        if part not in VK:
            raise ValueError(f"unknown key {part!r}")
        codes.append(VK[part])
    return codes


def clean_for_typing(text: str) -> str:
    """One line only: a new line would press Enter, which sends the message."""
    return " ".join(str(text).split())


class Hands:
    def __init__(self, sleep=time.sleep):
        self.sleep = sleep
        self.guard_pid = None                              # the only program that may be typed into (see expect)

    def expect(self, pid: int | None):
        """From now on every click, key and scroll first checks that this process owns the window in front; if not it raises
        FocusLost instead of typing into whatever else is there."""
        self.guard_pid = pid or None

    def _check(self):
        if self.guard_pid and self.foreground_pid() != self.guard_pid:
            raise FocusLost("another program has the keyboard")

    def _send(self, *items: _Input):
        user32 = ctypes.windll.user32
        user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int]
        array = (_Input * len(items))(*items)
        if user32.SendInput(len(items), array, ctypes.sizeof(_Input)) != len(items):
            raise OSError("Windows refused the keyboard or mouse input (an app running as administrator?)")

    @staticmethod
    def _key(vk: int = 0, scan: int = 0, flags: int = 0) -> _Input:
        item = _Input(type=INPUT_KEYBOARD)
        item.u.ki = _KeyInput(vk, scan, flags, 0, 0)
        return item

    @staticmethod
    def _mouse(flags: int, data: int = 0) -> _Input:
        item = _Input(type=INPUT_MOUSE)
        item.u.mi = _MouseInput(0, 0, data & 0xFFFFFFFF, flags, 0, 0)
        return item

    def foreground_pid(self) -> int:
        """The process that owns the window in front (0 if none)."""
        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        hwnd = user32.GetForegroundWindow()
        pid = wintypes.DWORD(0)
        if hwnd:
            user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        return int(pid.value)

    def move(self, x: int, y: int):
        self._check()
        with real_pixels():
            ctypes.windll.user32.SetCursorPos(int(x), int(y))
        self.sleep(0.05)

    def click(self, x: int, y: int):
        self.move(x, y)
        self._check()
        self._send(self._mouse(MOUSEEVENTF_LEFTDOWN))
        self.sleep(0.04)
        self._send(self._mouse(MOUSEEVENTF_LEFTUP))
        self.sleep(0.25)

    def scroll(self, x: int, y: int, notches: int):
        """The mouse wheel over (x, y): negative notches scroll down."""
        self.move(x, y)
        for _ in range(abs(int(notches))):
            self._check()
            self._send(self._mouse(MOUSEEVENTF_WHEEL, 120 if notches > 0 else -120))
            self.sleep(0.04)
        self.sleep(0.4)

    def type_text(self, text: str):
        """Type the characters as a keyboard would (any language, emoji too). One line."""
        units = clean_for_typing(text).encode("utf-16-le")
        for i in range(0, len(units), 2):
            if i % 12 == 0:                                # (every few characters: focus can move while typing)
                self._check()
            scan = units[i] | (units[i + 1] << 8)
            self._send(self._key(0, scan, KEYEVENTF_UNICODE), self._key(0, scan, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
            self.sleep(0.008)
        self.sleep(0.15)

    def press(self, combo: str):
        """A key or a shortcut: 'enter', 'ctrl+a', 'backspace'."""
        codes = key_codes(combo)
        self._check()
        self._send(*[self._key(code) for code in codes], *[self._key(code, 0, KEYEVENTF_KEYUP) for code in reversed(codes)])
        self.sleep(0.12)


class DryHands:
    """The same hands for a dry run and for tests: nothing moves, every action is written down in `calls`."""

    def __init__(self, pid: int = 0):
        self.calls: list[tuple] = []
        self.pid = pid
        self.guard_pid = None

    def foreground_pid(self) -> int:
        return self.pid

    def expect(self, pid):
        self.guard_pid = pid or None

    def _check(self):
        if self.guard_pid and self.pid not in (0, self.guard_pid):       # (pid 0 = "whoever": a plain dry run)
            raise FocusLost("another program has the keyboard")

    def move(self, x, y):
        self._check()
        self.calls.append(("move", int(x), int(y)))

    def click(self, x, y):
        self._check()
        self.calls.append(("click", int(x), int(y)))

    def scroll(self, x, y, notches):
        self._check()
        self.calls.append(("scroll", int(x), int(y), int(notches)))

    def type_text(self, text):
        self._check()
        self.calls.append(("type", clean_for_typing(text)))

    def press(self, combo):
        key_codes(combo)                                   # an unknown key is an error here too
        self._check()
        self.calls.append(("press", combo.lower()))


def available() -> bool:
    return sys.platform == "win32"
