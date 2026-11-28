"""Standby: "Jarvis, go to sleep" or the space bar.

Standby ends whatever he is doing (talking, listening, the follow-up window) at once. After that, background talk is NOT
transcribed: only the dedicated "Hey Jarvis" wake-word model, which recognises one sound pattern on this laptop and understands
nothing else, can wake him. Plain "Jarvis" or "J" (those need the speech model to write down what was said) do not, until he is woken.

The space bar is watched only while he is awake (listening, thinking or talking), so typing a space in a document while he is
asleep does nothing. His own typing into WhatsApp sends characters, not the space key, so it never puts him to sleep.
"""
import sys
import threading
import time

VK_SPACE = 0x20
VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN = 0x11, 0x12, 0x5B, 0x5C


def _key_down_windows(vk: int) -> bool:
    import ctypes

    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


class SpaceWatcher:
    """Calls on_press() when the space bar is pressed (a fresh press, alone: not Ctrl/Alt/Win+Space) while active() is True."""

    def __init__(self, on_press, active, key_down=None, interval: float = 0.04):
        self.on_press, self.active = on_press, active
        self.key_down = key_down or (_key_down_windows if sys.platform == "win32" else (lambda vk: False))
        self.interval = interval
        self._was_down = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def poll(self) -> bool:
        """One check. True if it fired."""
        down = self.key_down(VK_SPACE)
        fresh = down and not self._was_down
        self._was_down = down
        if not fresh or not self.active():
            return False
        if any(self.key_down(vk) for vk in (VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN)):
            return False                                          # a shortcut such as Win+Space, not "go to sleep"
        self.on_press()
        return True

    def start(self):
        def loop():
            while not self._stop.is_set():
                try:
                    self.poll()
                except Exception:
                    pass
                time.sleep(self.interval)

        self._thread = threading.Thread(target=loop, daemon=True, name="space-to-sleep")
        self._thread.start()

    def stop(self):
        self._stop.set()
