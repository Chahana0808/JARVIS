"""Speech to text with Whisper, in three sizes.

  fast    (base.en, about 0.7 s)   used first for every command
  careful (small.en, about 2.4 s)  a second opinion when the fast result matches no command
  verify  (tiny.en, about 0.4 s)   the "did you really say Jarvis?" check

Models load the first time they are needed, so 'careful' costs no memory until used.
"""
import threading

import numpy as np

from .settings import MODELS, SAMPLE_RATE


def level_up(audio: np.ndarray, target_peak: float = 0.9) -> np.ndarray:
    """Make a quiet recording (the headset) as loud as a normal one."""
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if peak < 1e-3:
        return audio
    return (audio * (target_peak / peak)).astype(np.float32)


class Transcriber:
    def __init__(self, cfg):
        """cfg = the 'stt' section of settings.yaml."""
        self.cfg = cfg
        self._models: dict = {}
        self._lock = threading.Lock()      # Whisper models are used one at a time

    def _model(self, name: str):
        if name not in self._models:
            from faster_whisper import WhisperModel

            self._models[name] = WhisperModel(str(MODELS / "whisper" / name), device="cpu",
                                              compute_type="int8", cpu_threads=int(self.cfg.threads))
        return self._models[name]

    def _run(self, name: str, audio: np.ndarray, prompt: str | None = None, beam: int = 1) -> str:
        if audio is None or len(audio) < SAMPLE_RATE * 0.2:
            return ""
        with self._lock:
            segments, _info = self._model(name).transcribe(
                level_up(audio), beam_size=beam, language="en", vad_filter=False,
                condition_on_previous_text=False, without_timestamps=True, initial_prompt=prompt)
            return " ".join(s.text.strip() for s in segments).strip()

    def fast(self, audio: np.ndarray) -> str:
        """The quick first listen, with a few of her usual commands as hints (so "switch ... theme" is not "which ... team")."""
        prompt = str(getattr(self.cfg, "fast_prompt", "") or "").strip() or None
        text = self._run(self.cfg.fast_model, audio, prompt)
        if prompt and text.strip(" .?!").lower() in prompt.lower() and len(text.split()) > 2:
            return ""                                  # it only repeated the hint back (happens on near-silence)
        return text

    def careful(self, audio: np.ndarray) -> str:
        """The more accurate second opinion. It is given a few words JARVIS is likely to hear (stock market, news,
        weather...), which helps it choose between sound-alikes ("stop market" / "stock market")."""
        prompt = str(getattr(self.cfg, "prompt", "") or "").strip() or None
        text = self._run(self.cfg.careful_model, audio, prompt, beam=int(getattr(self.cfg, "careful_beam", 1) or 1))
        if prompt and text.strip(" .?!").lower() in prompt.lower():
            return ""                                  # it only repeated the hint back (happens on near-silence)
        return text

    def verify(self, audio: np.ndarray) -> str:
        return self._run(self.cfg.verify_model, audio)

    def warm_up(self):
        """Load the two always-used models and run them once, so the first real command is fast."""
        silence = np.zeros(SAMPLE_RATE, np.float32)
        silence[::400] = 0.01              # not perfectly silent, so the model actually runs
        self.fast(silence)
        self.verify(silence)
