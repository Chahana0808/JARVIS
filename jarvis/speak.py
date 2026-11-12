"""JARVIS's voice: text in, Lewis out.

Two tricks keep it quick:
  * Ready-made lines ("Yes, C?") are saved in cache/tts/ the first time they are
    spoken, so afterwards they play instantly.
  * Long replies are spoken sentence by sentence: while sentence one plays, sentence
    two is already being prepared.
"""
import hashlib
import queue
import re
import threading

import numpy as np

from .persona import clean_for_speech
from .settings import CACHE, MODELS

VOICE_RATE = 24000                 # Kokoro produces 24,000 samples per second
TTS_CACHE = CACHE / "tts"
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]


class Voice:
    def __init__(self, cfg, output_device: int | None = None, mute: bool = False):
        """cfg = the 'voice' section of settings.yaml. mute=True makes no sound (tests)."""
        self.cfg = cfg
        self.device = output_device
        self.mute = mute
        self._kokoro = None
        self._lock = threading.Lock()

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
        with self._lock:
            lang = "en-gb" if self.cfg.name.startswith("b") else "en-us"
            samples, _rate = self._engine().create(text, voice=self.cfg.name, speed=float(self.cfg.speed), lang=lang)
        samples = samples.astype(np.float32)
        if use_cache and len(text) <= 90:
            TTS_CACHE.mkdir(parents=True, exist_ok=True)
            np.save(path, samples)
        return samples

    def play(self, samples: np.ndarray):
        if self.mute or len(samples) == 0:
            return
        import sounddevice as sd

        sd.play(samples, VOICE_RATE, device=self.device)
        sd.wait()

    def say(self, text: str, use_cache: bool = True):
        """Speak text and return when finished."""
        self.say_stream(split_sentences(text), use_cache)

    def say_stream(self, sentences, use_cache: bool = False):
        """Speak sentences as they arrive (from the language model), preparing ahead."""
        if self.mute:
            for _ in sentences:       # still consume the stream so the caller gets its text
                pass
            return
        ready: queue.Queue = queue.Queue()

        def prepare():
            try:
                for sentence in sentences:
                    audio = self.synth(sentence, use_cache)
                    if len(audio):
                        ready.put(audio)
            finally:
                ready.put(None)

        threading.Thread(target=prepare, daemon=True).start()
        while (audio := ready.get()) is not None:
            self.play(audio)

    def chime(self, kind: str = "thinking"):
        """A soft two-note blip, so you know JARVIS heard you and is working. Doesn't wait."""
        if self.mute:
            return
        import sounddevice as sd

        notes = {"thinking": (660, 880), "wake": (880, 1320)}.get(kind, (660, 880))
        t = np.linspace(0, 0.09, int(VOICE_RATE * 0.09), endpoint=False)
        fade = np.hanning(len(t))
        tone = np.concatenate([np.sin(2 * np.pi * f * t) * fade for f in notes]).astype(np.float32) * 0.12
        sd.play(tone, VOICE_RATE, device=self.device)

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
