"""Saying "stop" while JARVIS is talking.

While he speaks, a small listener runs beside him. It has to tell YOUR voice from his own voice coming back
into the microphone (his echo), and it must do so cheaply, because the processor is busy making his speech:

  1. His own loudness is known exactly (he is the one playing it). The listener learns how much of it reaches the
     microphone ("coupling": about zero with a headset, noticeable with laptop speakers) AND how late it arrives
     (the "lag": the sound card and the room take a fifth of a second or so). Your voice has to be louder than the
     echo expected at that moment, and be speech to the voice detector, before anything else is done.
  2. Only then is that short piece of audio transcribed (the small, quick Whisper model).
  3. If it MEANS stop ("stop", "that's enough", "I'm done", "thank you Jarvis"...) and is not just his own words
     coming back, he stops at once.

Two things made it need a shout in C's first test: the gate was set against his loudness NOW rather than the
loudness that is arriving now (the echo lags), and it demanded twice the echo's level. Both are fixed here, and a
word he has just said himself ("pause") is no longer taken for you.
"""
import re
import threading
import time
from collections import deque

import numpy as np

from .settings import FRAME, FRAME_S

STOP_WORDS = {"stop", "enough", "quiet", "silence", "pause", "cancel", "shush", "hush"}
_FILLER = {"hey", "ok", "okay", "jarvis", "please", "now", "it", "talking", "already", "right", "just", "there", "thank",
           "thanks", "you", "that", "this", "j", "jay", "alright", "all", "yes", "yeah", "so", "well", "um", "uh"}
# Phrases that mean "that's enough", however they are worded
STOP_PHRASES = ("shut up", "that's enough", "thats enough", "be quiet", "hold on", "hang on", "never mind", "nevermind",
                "that will do", "that'll do", "okay okay", "all right all right", "alright alright", "i'm done", "im done",
                "i am done", "that's all", "thats all", "that will be all", "thank you", "thanks", "got it", "i got it",
                "that's fine", "thats fine", "that's good", "thats good", "that's great", "that's okay", "no no",
                "i understand", "understood", "i get it", "i heard", "that is enough", "that is all", "enough said")
WAIT_ONLY = {"wait", "wait wait", "hold it", "hold up", "one second", "one moment"}
# Said for certain: contains the plain word, or addresses him by name. Everything else could be his own echo.
_SURE = re.compile(r"\bstop\b|\bshut up\b|\bjarvis\b")


def _tokens(text: str) -> list[str]:
    text = re.sub(r"(?<=\d),(?=\d)", "", text.lower())            # 25,144 -> 25144
    return re.sub(r"[^a-z0-9' ]", " ", text).replace("'", "").split()


def is_stop(text: str, recent=None) -> bool:
    """True if a short utterance means "be quiet": stop, enough, that's enough, I'm done, thank you Jarvis...
    `recent` is what JARVIS has just said: a stop word he said himself ("a pause or pullback") heard coming back
    through the microphone is not you, unless it is plainly "stop" or addressed to him."""
    words = _tokens(text)
    if not words or len(words) > 6:
        return False
    joined = " ".join(words)
    core = [w for w in words if w not in _FILLER]              # "okay Jarvis stop it now" -> ["stop"]
    hit = any(re.search(r"\b" + re.escape(p.replace("'", "")) + r"\b", joined) for p in STOP_PHRASES) or (
        len(core) <= 3 and any(w in STOP_WORDS for w in core)) or joined in WAIT_ONLY
    if not hit or recent is None:
        return hit
    if _SURE.search(text.lower()):
        return True
    said = set(_tokens(" ".join(recent)))
    triggers = [w for w in words if w in STOP_WORDS or w in {"thank", "thanks", "wait", "hold", "enough", "done", "fine", "good",
                                                              "great", "understood", "okay"}]
    return not (triggers and all(w in said for w in triggers))     # all of its key words are ones he just spoke: echo


def is_echo(heard: str, recent: list[str]) -> bool:
    """True if `heard` is mostly words JARVIS himself has just said (his own voice coming back in).
    One or two words are never judged this way: "stop" is short, and the loudness check covers those."""
    words = _tokens(heard)
    if len(words) < 3:
        return False
    pool = set(_tokens(" ".join(recent)))
    return sum(w in pool for w in words) / len(words) >= 0.75


class BargeIn:
    """Listens for "stop" in a background thread while JARVIS speaks. Create, start(), speak, stop().

    out_level()          how loud he is right now (used when out_window is not given)
    out_window(t0, t1)   how loud he was between two moments (time.monotonic() seconds): the echo model uses this
    report(text, what)   called with what was heard while he talked and what was done about it (for the log)
    """

    def __init__(self, source, vad, transcribe, on_stop, recent_text, out_level, gain=lambda: 1.0,
                 floor: float = 0.012, margin: float = 1.4, vad_threshold: float = 0.5, out_window=None,
                 report=None, clock=time.monotonic, min_gap: float = 0.0):
        self.source, self.vad, self.transcribe, self.on_stop = source, vad, transcribe, on_stop
        self.recent_text, self.out_level, self.gain = recent_text, out_level, gain
        self.floor, self.margin, self.vad_threshold = floor, margin, vad_threshold
        self.out_window, self.report, self.clock = out_window, report, clock
        self.min_gap = min_gap                      # seconds between two transcriptions: noisy rooms must not keep the processor busy
        self._last_judged = -1e9
        self._halt = threading.Event()
        self._thread: threading.Thread | None = None
        self.heard: list[str] = []                  # what it transcribed (handy in tests and logs)
        self.fired = False
        # the echo model
        self.lag, self.coupling = 0.25, 0.3         # seconds, and the fraction of his loudness that comes back
        self.fitted = False
        # the listening state
        self._lead_in: deque = deque(maxlen=3)      # the moment before the voice, so the first sound isn't clipped
        self._segment: list[np.ndarray] = []
        self._ratios: list[float] = []
        self._echo_frames: deque = deque(maxlen=50)  # (time, level) of frames that were only his echo and the room
        self._misses: deque = deque()               # when loud speech turned out not to be "stop"
        self._loud_run = self._quiet_run = self._frames = 0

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
        while not self._halt.is_set():
            frame = self.source.read(0.1)
            if frame is None or len(frame) != FRAME:
                continue
            try:
                if self.step(frame, getattr(self.source, "frame_wall", 0.0) or self.clock()):
                    return
            except Exception as exc:                  # one odd frame must never end the listening for the whole reply
                self._say(f"({type(exc).__name__})", "listener hiccup, carrying on")

    def _out_at(self, wall: float) -> float:
        """How loud his voice should be in this frame's echo: what he was playing `lag` seconds ago."""
        if self.out_window is not None:
            try:
                return float(self.out_window(wall - FRAME_S - self.lag, wall - self.lag))
            except Exception as exc:                  # (the sound card thread was writing: use the instant level this once)
                self._say(f"({type(exc).__name__})", "listener hiccup, carrying on")
        return float(self.out_level())

    def _fit(self):
        """Learn the echo's delay and strength from frames that held only echo: the delay is the one at which the
        microphone's loudness follows his loudness best; the strength is the usual ratio between them."""
        points = list(self._echo_frames)
        if self.out_window is None or len(points) < 15:
            return
        levels = np.array([lv for _, lv in points])
        if levels.std() < 1e-6:
            return
        best = None
        for lag in np.arange(0.0, 0.62, 0.04):
            outs = np.array([self.out_window(w - FRAME_S - lag, w - lag) for w, _ in points])
            if outs.std() < 1e-4:
                continue
            r = float(np.corrcoef(levels, outs)[0, 1])
            if best is None or r > best[0]:
                best = (r, float(lag), outs)
        if best is None or best[0] < 0.4:
            return
        _, lag, outs = best
        heard = outs > 0.01
        if heard.sum() >= 8:
            ratio = float(np.clip(np.median(levels[heard] / outs[heard]), 0.02, 3.0))
            self.lag = lag if not self.fitted else 0.5 * self.lag + 0.5 * lag
            self.coupling = ratio if not self.fitted else 0.5 * self.coupling + 0.5 * ratio
            self.fitted = True

    def step(self, frame: np.ndarray, wall: float) -> bool:
        """Look at one 80 ms frame. True when "stop" was heard (and acted on)."""
        gain = max(float(self.gain()), 1.0)
        level = float(np.sqrt(np.mean((frame.astype(np.float32) / 32768.0 * gain) ** 2)))
        out = self._out_at(wall)
        expected = self.coupling * out
        now = self.clock()
        while self._misses and now - self._misses[0] > 15:
            self._misses.popleft()
        # every recent false alarm raises the gate a little, but never by more than half again
        gate = max(self.floor, self.margin * (1 + 0.1 * min(len(self._misses), 5)) * expected)
        try:
            boosted = np.clip(frame.astype(np.float32) * gain, -32768, 32767).astype(np.int16)
            speech = float(self.vad.predict(boosted, frame_size=FRAME // 2)) >= self.vad_threshold
        except Exception:
            speech = False
        loud = speech and level > gate
        self._frames += 1
        if not self._segment and not loud:
            self._echo_frames.append((wall, level))        # nobody else speaking: this is his echo and the room
            if self._frames % 12 == 0:
                try:
                    self._fit()
                except Exception as exc:
                    self._say(f"({type(exc).__name__})", "listener hiccup, carrying on")
        if self._segment:
            self._segment.append(frame)
            if out > 0.01:
                self._ratios.append(level / out)
            self._quiet_run = 0 if loud else self._quiet_run + 1
            if self._quiet_run >= 3 or len(self._segment) >= 26:      # about a quarter second of quiet, or two seconds
                audio, self._segment, self._loud_run, self._quiet_run = np.concatenate(self._segment), [], 0, 0
                verdict = self._judge(audio)
                if verdict is True:
                    return True
                if verdict is False and out > 0.01 and not self.fitted:
                    self._misses.append(self.clock())              # (once the echo is understood, a miss is not a gate problem)
                if verdict is None and self._ratios and not self.fitted:   # it was his own voice: remember how loud it came back
                    self.coupling = 0.5 * self.coupling + 0.5 * float(np.clip(np.median(self._ratios), 0.02, 3.0))
                self._ratios = []
            return False
        self._lead_in.append(frame)
        self._loud_run = self._loud_run + 1 if loud else 0
        if self._loud_run >= 2:                         # two loud speech chunks in a row: that is a voice
            self._segment = list(self._lead_in)
            self._quiet_run = 0
            self._ratios = [level / out] if out > 0.01 else []
        return False

    def _say(self, text: str, what: str):
        if self.report is not None:
            try:
                self.report(text, what)
            except Exception:
                pass

    def _judge(self, audio: np.ndarray):
        """Transcribe a piece of loud speech. True = it was you saying stop (JARVIS is stopped now);
        False = something else; None = it was JARVIS's own voice coming back (so the caller learns from it)."""
        if self._halt.is_set():
            return False
        if self.min_gap and self.clock() - self._last_judged < self.min_gap:
            return False                            # (the room is noisy: do not transcribe every burst, it would slow his speech)
        self._last_judged = self.clock()
        try:
            text = self.transcribe(audio.astype(np.float32) / 32768.0)
        except Exception:
            return False
        self.heard.append(text)
        if self._halt.is_set():
            return False
        recent = list(self.recent_text())
        if is_echo(text, recent):
            self._say(text, "ignored: his own voice")
            return None
        if not is_stop(text, recent):
            self._say(text, "heard, not a stop")
            return False
        self.fired = True
        self._say(text, "STOP")
        self.on_stop(text)
        return True
