"""The wake word: noticing "Hey Jarvis" in the microphone stream.

A small always-on model (openWakeWord) gives every 80 ms of audio a score from 0 to 1.

  score >= threshold (0.5)        -> wake up. This is "Hey Jarvis".
  maybe_threshold <= score < 0.5  -> "maybe". Plain "Jarvis" often lands here, and so
                                     does "Travis". So we double-check: a tiny speech
                                     model transcribes the last two seconds, and we wake
                                     only if the words really contain "Jarvis".

The numbers come from tests on C's own voice (benchmarks/PHASE0_REPORT.md).
"""
import re
from collections import deque

import numpy as np

from .settings import FRAME_S, MODELS, SAMPLE_RATE

WAKE_DIR = MODELS / "wakeword"


class WakeDetector:
    def __init__(self, cfg, verify=None):
        """cfg = the 'wake' section of settings.yaml. verify = function(audio) -> text, or None."""
        from openwakeword.model import Model

        self.model = Model(
            wakeword_models=[str(WAKE_DIR / "hey_jarvis_v0.1.onnx")],
            inference_framework="onnx",
            melspec_model_path=str(WAKE_DIR / "melspectrogram.onnx"),
            embedding_model_path=str(WAKE_DIR / "embedding_model.onnx"),
        )
        self.threshold = float(cfg.threshold)
        self.maybe_threshold = float(cfg.maybe_threshold)
        self.verify = verify
        self._words = re.compile(r"\b(?:" + "|".join(map(re.escape, cfg.verify_words)) + r")\b", re.IGNORECASE)
        self._recent: deque = deque(maxlen=int(2.5 / FRAME_S))   # the last 2.5 s of audio
        self._maybe_peak = 0.0
        self._frames_since_maybe = 0
        self._cooldown = 0
        self.last_score = 0.0

    def reset(self):
        """Forget everything heard so far (called after JARVIS speaks or finishes a command)."""
        self.model.reset()
        self._recent.clear()
        self._maybe_peak = 0.0
        self._frames_since_maybe = 0
        self._cooldown = 0

    def recent(self, seconds: float) -> np.ndarray:
        """The last few seconds of microphone audio, as one array."""
        if not self._recent:
            return np.zeros(0, np.int16)
        audio = np.concatenate(list(self._recent))
        return audio[-int(seconds * SAMPLE_RATE):]

    def process(self, frame: np.ndarray) -> str | None:
        """Feed one 80 ms chunk. Returns 'wake', 'verified', or None."""
        self._recent.append(frame)
        scores = self.model.predict(frame)
        score = float(max(scores.values())) if scores else 0.0
        self.last_score = score

        if score >= self.threshold:
            self._maybe_peak = 0.0
            return "wake"

        if self.verify is None:
            return None
        if self._cooldown > 0:
            self._cooldown -= 1
            return None

        if score >= self.maybe_threshold:              # a "maybe" is building
            self._maybe_peak = max(self._maybe_peak, score)
            self._frames_since_maybe = 0
        elif self._maybe_peak > 0:                     # the "maybe" has passed: check it
            self._frames_since_maybe += 1
            if self._frames_since_maybe >= 3:          # wait about a quarter second for the word to finish
                self.last_score = self._maybe_peak
                self._maybe_peak = 0.0
                audio = self.recent(2.0).astype(np.float32) / 32768.0
                heard = self.verify(audio)
                if self._words.search(heard or ""):
                    return "verified"
                self._cooldown = int(1.0 / FRAME_S)    # it wasn't "Jarvis": ignore maybes for a second
        return None
