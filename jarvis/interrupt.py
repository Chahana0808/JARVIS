"""Saying "stop" while JARVIS is talking.

While he speaks, a small listener runs beside him. It has to tell YOUR voice from his own voice coming back
into the microphone (his echo), and it must do so cheaply, because the processor is busy making his speech:

  1. His own loudness is known exactly (he is the one playing it). While he talks, the listener keeps an
     estimate of how much of it reaches the microphone ("coupling": about zero with a headset, noticeable with
     laptop speakers). Your voice has to be clearly louder than that expected echo, and be speech to the voice
     detector, before anything else is done.
  2. Only then is that short piece of audio transcribed (the small, quick Whisper model).
  3. If it is a "stop" word and is not just his own words coming back, he stops at once.
"""
import re
import threading
import time
from collections import deque

import numpy as np

from .settings import FRAME, FRAME_S

STOP_WORDS = {"stop", "enough", "quiet", "silence", "pause", "cancel", "shush", "hush"}
_FILLER = {"hey", "ok", "okay", "jarvis", "please", "now", "it", "talking", "already", "right", "just", "there", "thank",
           "thanks", "you", "that", "this", "j", "jay", "alright", "all"}
STOP_PHRASES = ("shut up", "that's enough", "thats enough", "be quiet", "hold on", "hang on", "never mind",
                "nevermind", "that will do", "that'll do", "okay okay", "all right all right")
WAIT_ONLY = {"wait", "wait wait", "hold it", "hold up", "one second", "one moment"}


def _tokens(text: str) -> list[str]:
    text = re.sub(r"(?<=\d),(?=\d)", "", text.lower())            # 25,144 -> 25144
    return re.sub(r"[^a-z0-9' ]", " ", text).replace("'", "").split()


def is_stop(text: str) -> bool:
    """True if a short utterance means "be quiet": stop, enough, that's enough, Jarvis stop, be quiet..."""
    words = _tokens(text)
    if not words or len(words) > 6:
        return False
    joined = " ".join(words)
    if any(p.replace("'", "") in joined for p in STOP_PHRASES):
        return True
    core = [w for w in words if w not in _FILLER]              # "okay Jarvis stop it now" -> ["stop"]
    if len(core) <= 3 and any(w in STOP_WORDS for w in core):
        return True
    return joined in WAIT_ONLY


def is_echo(heard: str, recent: list[str]) -> bool:
    """True if `heard` is mostly words JARVIS himself has just said (his own voice coming back in).
    One or two words are never judged this way: "stop" is short, and the loudness check covers those."""
    words = _tokens(heard)
    if len(words) < 3:
        return False
    pool = set(_tokens(" ".join(recent)))
    return sum(w in pool for w in words) / len(words) >= 0.75


class BargeIn:
    """Listens for "stop" in a background thread while JARVIS speaks. Create, start(), speak, stop()."""

    def __init__(self, source, vad, transcribe, on_stop, recent_text, out_level, gain=lambda: 1.0,
                 floor: float = 0.02, margin: float = 2.2, vad_threshold: float = 0.5):
        self.source, self.vad, self.transcribe, self.on_stop = source, vad, transcribe, on_stop
        self.recent_text, self.out_level, self.gain = recent_text, out_level, gain
        self.floor, self.margin, self.vad_threshold = floor, margin, vad_threshold
        self._halt = threading.Event()
        self._thread: threading.Thread | None = None
        self.heard: list[str] = []                  # what it transcribed (handy in tests and logs)
        self.fired = False

    def start(self):
        self._halt.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="barge-in")
        self._thread.start()

    def stop(self):
        self._halt.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    # ------------------------------------------------------------------ the listener
    def _run(self):
        try:
            self.vad.reset_states()
        except Exception:
            pass
        lead_in: deque = deque(maxlen=3)             # the moment before the voice, so the first sound isn't clipped
        segment: list[np.ndarray] = []
        ratios: list[float] = []                     # level / his loudness, for the frames of the segment being heard
        coupling: deque = deque(maxlen=60)           # how much of his loudness comes back through the microphone
        misses: deque = deque()                      # when loud speech turned out not to be "stop"
        loud_run = quiet_run = 0
        while not self._halt.is_set():
            frame = self.source.read(0.1)
            if frame is None or len(frame) != FRAME:
                continue
            gain = max(float(self.gain()), 1.0)
            level = float(np.sqrt(np.mean((frame.astype(np.float32) / 32768.0 * gain) ** 2)))
            out = float(self.out_level())
            # his echo as it should arrive; until it has been measured, assume a modest amount
            expected = (float(np.median(coupling)) if len(coupling) >= 8 else 0.15) * out
            # every false alarm in the last 15 seconds (loud speech that was not "stop") makes the gate a little
            # higher, so a loud echo quietens itself, while your voice, which is louder still, keeps getting through
            now = time.monotonic()
            while misses and now - misses[0] > 15:
                misses.popleft()
            gate = max(self.floor, self.margin * (1 + 0.2 * min(len(misses), 8)) * expected)
            try:
                boosted = np.clip(frame.astype(np.float32) * gain, -32768, 32767).astype(np.int16)
                speech = float(self.vad.predict(boosted, frame_size=FRAME // 2)) >= self.vad_threshold
            except Exception:
                speech = False
            loud = speech and level > gate
            if not segment and out > 0.01 and not loud:
                coupling.append(level / out)         # nobody else speaking: this is purely his echo
            if segment:
                segment.append(frame)
                if out > 0.01:
                    ratios.append(level / out)
                quiet_run = 0 if loud else quiet_run + 1
                if quiet_run >= 3 or len(segment) >= 26:         # about a quarter second of quiet, or two seconds
                    audio, segment, loud_run, quiet_run = np.concatenate(segment), [], 0, 0
                    verdict = self._judge(audio)
                    if verdict is True:
                        return
                    if out > 0.01:
                        misses.append(time.monotonic())
                    if verdict is None and ratios:               # it was his own voice: remember how loud that came back
                        coupling.extend([float(np.median(ratios))] * 30)
                    ratios = []
                continue
            lead_in.append(frame)
            loud_run = loud_run + 1 if loud else 0
            if loud_run >= 2:                         # two loud speech chunks in a row: that is a voice
                segment = list(lead_in)
                quiet_run = 0
                ratios = [level / out] if out > 0.01 else []

    def _judge(self, audio: np.ndarray):
        """Transcribe a piece of loud speech. True = it was you saying stop (JARVIS is stopped now);
        False = something else; None = it was JARVIS's own voice coming back (so the caller learns from it)."""
        if self._halt.is_set():
            return False
        try:
            text = self.transcribe(audio.astype(np.float32) / 32768.0)
        except Exception:
            return False
        self.heard.append(text)
        if self._halt.is_set():
            return False
        if is_echo(text, list(self.recent_text())):
            return None
        if not is_stop(text):
            return False
        self.fired = True
        self.on_stop(text)
        return True
