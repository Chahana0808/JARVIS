"""Finding the JARVIS screen's window and bringing it to the front (Windows only, no extra packages).

Windows normally refuses to let a background program steal focus, so a plain SetForegroundWindow does
nothing while other apps are in front. The usual remedy is used here: tap the Alt key first (which
lets the next focus request through), un-minimise, and pulse the window to the top of the stack.
"""
import ctypes
import sys
import time

TITLE = "J.A.R.V.I.S"
SW_RESTORE, SW_SHOW = 9, 5
HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
SWP_NOMOVE, SWP_NOSIZE, SWP_SHOWWINDOW = 0x0002, 0x0001, 0x0040
VK_MENU, KEYEVENTF_KEYUP = 0x12, 0x0002


def available() -> bool:
    return sys.platform == "win32"


def find_window(title: str = TITLE) -> int | None:
    """The handle of the visible window whose title starts with `title` (Chrome's app window), or None."""
    if not available():
        return None
    user32 = ctypes.windll.user32
    found: list[int] = []
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def visit(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buffer = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buffer, length + 1)
                if buffer.value.startswith(title):
                    found.append(hwnd)
        return True

    user32.EnumWindows(callback_type(visit), 0)
    return found[0] if found else None


def bring_to_front(hwnd: int | None = None) -> bool:
    """Show the window above everything else and give it the keyboard focus. True if it is now in front."""
    if not available():
        return False
    hwnd = hwnd or find_window()
    if not hwnd:
        return False
    user32 = ctypes.windll.user32
    if user32.IsIconic(hwnd):                          # minimised: open it again
        user32.ShowWindow(hwnd, SW_RESTORE)
    else:
        user32.ShowWindow(hwnd, SW_SHOW)
    user32.keybd_event(VK_MENU, 0, 0, 0)               # a tap of Alt lets the focus request through
    user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
    user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.05)
    return user32.GetForegroundWindow() == hwnd


def wait_for_window(seconds: float = 8.0, title: str = TITLE) -> int | None:
    """Wait for the window to appear (after launching it) and return its handle."""
    end = time.time() + seconds
    while time.time() < end:
        hwnd = find_window(title)
        if hwnd:
            return hwnd
        time.sleep(0.2)
    return None
