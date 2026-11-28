"""JARVIS's voice: text in, Lewis out.

Three tricks keep it quick and natural:
  * Ready-made lines ("Yes, C?") are saved in cache/tts/ the first time they are
    spoken, so afterwards they play instantly.
  * Long replies are spoken sentence by sentence: while sentence one plays, sentence
    two is already being prepared.
  * All speech goes through one open audio stream (the Player), so sentences join with no
    click or gap, a slow sentence cannot leave a hole in the middle, and "stop" can cut the
    sound within a few hundredths of a second.
"""
import collections
import hashlib
import queue
import re
import threading
import time

import numpy as np

from .persona import clean_for_speech
from .settings import CACHE, MODELS

VOICE_RATE = 24000                 # Kokoro produces 24,000 samples per second
TTS_CACHE = CACHE / "tts"
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]


# ---- rhythm (Phase 7): each sentence's own leading and trailing silence is trimmed, then a short pause is added that
# suits how the sentence ends, a little different each time, the way a person breathes between sentences.
PAUSES = {".": 0.26, "!": 0.28, "?": 0.34, ":": 0.20, ";": 0.22, ",": 0.14, "": 0.18, "passage": 0.48}


def trim_silence(audio: np.ndarray, level: float = 0.008, keep_s: float = 0.05) -> np.ndarray:
    """Cut the quiet at both ends of a piece of speech, keeping a few hundredths of a second so no sound is clipped."""
    if len(audio) == 0:
        return audio
    loud = np.flatnonzero(np.abs(audio) > level)
    if len(loud) == 0:
        return audio[:0]
    keep = int(keep_s * VOICE_RATE)
    return audio[max(0, loud[0] - keep): min(len(audio), loud[-1] + keep + 1)]


def pause_after(sentence: str, rng=None, scale: float = 1.0) -> np.ndarray:
    """The silence after a sentence: longer after a question or at the end of a passage, with a little variation."""
    import random

    end = sentence.rstrip()[-1:] if sentence.strip() else ""
    seconds = PAUSES.get(end if end in PAUSES else "", PAUSES[""]) * scale
    seconds *= (rng or random).uniform(0.88, 1.12)
    return np.zeros(int(seconds * VOICE_RATE), np.float32)


class Player:
    """One always-open output stream. Chunks of audio are queued; the sound card pulls them as it needs them."""

    def __init__(self, device: int | None = None, rate: int = VOICE_RATE):
        self.device, self.rate = device, rate
        self._chunks: collections.deque = collections.deque()
        self._lock = threading.Lock()
        self._stream = None
        self.level = 0.0                     # loudness of what is playing right now (0 to 1)
        self._drained = threading.Event()
        self._drained.set()
        # How loud each block sent to the speakers was, and when. The "stop" listener compares this with what the
        # microphone hears back, to learn how much of his own voice returns and how late.
        self._levels: collections.deque = collections.deque(maxlen=900)       # (time.monotonic(), loudness, samples)

    def _open(self):
        if self._stream is None:
            import sounddevice as sd

            self._stream = sd.OutputStream(samplerate=self.rate, channels=1, dtype="float32", device=self.device,
                                           blocksize=1024, callback=self._fill)
            self._stream.start()

    def _fill(self, outdata, frames, _time, _status):          # called by the sound driver about every 43 ms
        out = np.zeros(frames, np.float32)
        filled = 0
        due = []
        with self._lock:
            while filled < frames and self._chunks:
                chunk = self._chunks[0]
                if callable(chunk):                       # a marker: everything before it has now been played
                    due.append(self._chunks.popleft())
                    continue
                take = min(len(chunk), frames - filled)
                out[filled:filled + take] = chunk[:take]
                filled += take
                if take == len(chunk):
                    self._chunks.popleft()
                else:
                    self._chunks[0] = chunk[take:]
            if not self._chunks:
                self._drained.set()
        for action in due:                                # (outside the lock, and off the audio thread's critical path)
            threading.Thread(target=action, daemon=True).start()
        self.level = float(np.sqrt(np.mean(out[:filled] ** 2))) if filled else 0.0
        outdata[:, 0] = out
        self._levels.append((time.monotonic(), float(np.sqrt(np.mean(out ** 2))), frames))

    def level_between(self, start: float, stop: float) -> float:
        """How loud what was sent to the speakers was between two moments (time.monotonic() seconds), 0 to 1."""
        if stop <= start:
            return 0.0
        power = 0.0
        for began, loudness, samples in reversed(list(self._levels)):    # (a copy: the sound card thread is adding to it)
            end = began + samples / self.rate
            if began >= stop:
                continue
            if end <= start:
                break
            power += loudness * loudness * (min(end, stop) - max(began, start))
        return (power / (stop - start)) ** 0.5

    def write(self, samples: np.ndarray):
        """Queue audio (float32 at 24 kHz). Returns at once."""
        if len(samples) == 0:
            return
        self._open()
        with self._lock:
            self._chunks.append(np.asarray(samples, np.float32))
            self._drained.clear()

    def mark(self, action):
        """Run `action()` at the moment the audio queued so far has been played (e.g. to light up the next story)."""
        self._open()
        with self._lock:
            self._chunks.append(action)
            self._drained.clear()

    def wait(self, stop: threading.Event | None = None, timeout: float = 300.0) -> None:
        """Wait until everything queued has been played (or `stop` is set)."""
        end = time.time() + timeout
        while not self._drained.is_set() and time.time() < end:
            if stop is not None and stop.is_set():
                return
            self._drained.wait(0.05)
        time.sleep(0.06)                      # the last block is still on its way to the speaker

    def clear(self):
        """Throw away everything queued: the sound stops within one block."""
        with self._lock:
            self._chunks.clear()
        self._drained.set()

    @property
    def busy(self) -> bool:
        return not self._drained.is_set()

    def close(self):
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None


class Voice:
    def __init__(self, cfg, output_device: int | None = None, mute: bool = False):
        """cfg = the 'voice' section of settings.yaml. mute=True makes no sound (tests)."""
        self.cfg = cfg
        self.device = output_device
        self.mute = mute
        self._kokoro = None
        self._lock = threading.Lock()
        self.player = Player(output_device)
        self.interrupted = False       # set when you say "stop": the rest of what JARVIS planned to say is dropped
        self._stop = threading.Event()
        self._rtf = 0.5                # how long making speech takes compared with its length (below 1 = faster than talking)

    # ------------------------------------------------------------------ stopping
    def interrupt(self):
        """Stop talking right now, and drop whatever was still to be said."""
        self.interrupted = True
        self._stop.set()
        self.player.clear()

    def reset_interrupt(self):
        self.interrupted = False
        self._stop.clear()

    def output_level(self) -> float:
        """How loud JARVIS is right now (0 to 1). Used to tell his own echo from your voice."""
        return self.player.level

    # ------------------------------------------------------------------ making speech
    def _engine(self):
        if self._kokoro is None:
            import onnxruntime as rt
            from kokoro_onnx import Kokoro

            opts = rt.SessionOptions()
            opts.intra_op_num_threads = int(self.cfg.threads)   # 8 measured fastest on this laptop
            opts.inter_op_num_threads = 1
            session = rt.InferenceSession(str(MODELS / "kokoro" / "kokoro-v1.0.int8.onnx"),
                                          sess_options=opts, providers=["CPUExecutionProvider"])
            self._kokoro = Kokoro.from_session(session, str(MODELS / "kokoro" / "voices-v1.0.bin"))
        return self._kokoro

    def synth(self, text: str, use_cache: bool = True) -> np.ndarray:
        """Turn text into audio. Short lines are remembered on disk."""
        text = clean_for_speech(text)
        if not text:
            return np.zeros(0, np.float32)
        key = hashlib.sha1(f"{self.cfg.name}|{self.cfg.speed}|{text}".encode("utf-8")).hexdigest()[:20]
        path = TTS_CACHE / f"{key}.npy"
        if use_cache and path.exists():
            return np.load(path)
        started = time.perf_counter()
        with self._lock:
            lang = "en-gb" if self.cfg.name.startswith("b") else "en-us"
            samples, _rate = self._engine().create(text, voice=self.cfg.name, speed=float(self.cfg.speed), lang=lang)
        samples = samples.astype(np.float32)
        if len(samples) > VOICE_RATE // 2:               # remember how fast this laptop is making speech right now
            took, length = time.perf_counter() - started, len(samples) / VOICE_RATE
            self._rtf = 0.6 * self._rtf + 0.4 * (took / length)
        if use_cache and len(text) <= 90:
            TTS_CACHE.mkdir(parents=True, exist_ok=True)
            np.save(path, samples)
        return samples

    # ------------------------------------------------------------------ speaking
    def play(self, samples: np.ndarray):
        """Play one piece of audio and wait until it has finished (or you said stop)."""
        if self.mute or len(samples) == 0 or self.interrupted:
            return
        self.player.write(samples)
        self.player.wait(self._stop)

    def say(self, text: str, use_cache: bool = True):
        """Speak text and return when finished."""
        self.say_stream(split_sentences(text), use_cache)

    def shaped(self, audio: np.ndarray, sentence: str, gap_scale: float = 1.0) -> np.ndarray:
        """Trimmed speech plus a natural pause after it (when rhythm is on in settings.yaml: voice.rhythm)."""
        if not getattr(self.cfg, "rhythm", True) or len(audio) == 0:
            return audio
        body = trim_silence(audio)
        return np.concatenate([body, pause_after(sentence, scale=float(getattr(self.cfg, "pause_scale", 1.0)) * gap_scale)])

    def say_stream(self, sentences, use_cache: bool = False):
        """Speak sentences as they arrive (from the language model, or the sentences of a briefing).
        Each is prepared while the one before is playing; the sound is one unbroken stream."""
        if self.mute:
            for _ in sentences:       # still consume the stream so the caller gets its text
                pass
            return
        ready: queue.Queue = queue.Queue()
        stop = self._stop

        def prepare():
            try:
                for sentence in sentences:
                    if stop.is_set():
                        break
                    audio = self.shaped(self.synth(sentence, use_cache), sentence)
                    if len(audio):
                        ready.put(audio)
            finally:
                ready.put(None)

        threading.Thread(target=prepare, daemon=True).start()
        while (audio := ready.get()) is not None:
            if stop.is_set():
                continue                      # drain the thread, say nothing more
            self.player.write(audio)
        if not stop.is_set():
            self.player.wait(stop)

    def say_script(self, passages: list[tuple[str, object]], on_start=None, use_cache: bool = False) -> int:
        """Speak several passages as one unbroken piece of speech. The next passage is being prepared while the
        current one plays, so there is no pause between them. `on_start(tag)` is called as each passage begins to be
        heard (not when it is prepared), which is how the screen follows along. Returns how many passages were started
        (fewer than given if you said stop)."""
        started = []

        def begin(tag):
            if not self.interrupted:
                started.append(tag)
                if on_start:
                    on_start(tag)

        if self.mute:
            for _text, tag in passages:
                if self.interrupted:
                    break
                begin(tag)
            return len(started)
        ready: queue.Queue = queue.Queue()
        stop = self._stop

        def prepare():
            try:
                for text, tag in passages:
                    first = True
                    parts = split_sentences(text)
                    for i, sentence in enumerate(parts):
                        if stop.is_set():
                            return
                        last = i == len(parts) - 1                 # (a longer breath between passages)
                        audio = self.shaped(self.synth(sentence, use_cache), sentence,
                                            PAUSES["passage"] / PAUSES["."] if last else 1.0)
                        if len(audio):
                            ready.put((tag if first else None, first, audio))
                            first = False
            finally:
                ready.put(None)

        threading.Thread(target=prepare, daemon=True).start()
        while (item := ready.get()) is not None:
            if stop.is_set():
                continue
            tag, first, audio = item
            if first:
                self.player.mark(lambda t=tag: begin(t))
            self.player.write(audio)
        if not stop.is_set():
            self.player.wait(stop)
        return len(started)

    def chime(self, kind: str = "thinking"):
        """A soft two-note blip, so you know JARVIS heard you and is working. Doesn't wait."""
        if self.mute:
            return
        notes = {"thinking": (660, 880), "wake": (880, 1320)}.get(kind, (660, 880))
        t = np.linspace(0, 0.09, int(VOICE_RATE * 0.09), endpoint=False)
        fade = np.hanning(len(t))
        tone = np.concatenate([np.sin(2 * np.pi * f * t) * fade for f in notes]).astype(np.float32) * 0.12
        self.player.write(tone)

    def warm_up(self):
        """Load the voice and speak once silently, so the first real reply is quick."""
        self.synth("Ready.", use_cache=False)

    def prepare_lines(self, lines: list[str]):
        """Make and save clips for ready-made lines, in the background."""
        def work():
            for line in lines:
                try:
                    self.synth(line, use_cache=True)
                except Exception:
                    return
        threading.Thread(target=work, daemon=True).start()
