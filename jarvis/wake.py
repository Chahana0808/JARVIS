"""Waking JARVIS up. Three ways, all running while he sleeps:

1. THE WAKE-WORD MODEL (openWakeWord). A small always-on model scores every 80 ms of
   audio from 0 to 1 for "Hey Jarvis". Score >= threshold (0.5) -> awake, instantly.

2. THE "MAYBE" CHECK. A score between maybe_threshold (0.15) and 0.5 is unsure, so a
   tiny speech model transcribes the last two seconds and we wake only if the words
   contain "Jarvis" (this is what stops "Travis" waking him).

3. THE SPOKEN-NAME CHECK. The wake-word model only really knows "Hey Jarvis": plain
   "Jarvis", "J" and "Hey J" score about zero (measured on C's voice). So, separately,
   every SHORT sentence that starts after a pause is transcribed by the tiny speech
   model, and JARVIS wakes if it begins with his name:
       "Jarvis" / "Jarvis, open Spotify"        -> always
       "J" / "Hey J"                            -> when said alone, or followed by a
                                                   command he knows ("J, what time is it")
   Long, continuous speech (a video playing, a conversation) is skipped, which keeps
   the processor quiet. Nothing heard here is shown or saved unless it wakes him.
"""
import re
from collections import deque

import numpy as np

from . import router
from .listen import load_vad
from .settings import FRAME, FRAME_S, MODELS, SAMPLE_RATE

WAKE_DIR = MODELS / "wakeword"


class WakeDetector:
    strict = False                                     # True in standby ("go to sleep" / the space bar)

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

        # --- the spoken-name check (way 3) ---
        self.spoken_names = bool(getattr(cfg, "spoken_names", True)) and verify is not None
        self.short_names = sorted({str(n).lower() for n in getattr(cfg, "short_names", ["j", "jay"])}
                                  | {"jey", "jaye", "jaay", "jah", "jaya"})   # (more ways the speech model writes a lone "J")
        self.max_sentence_s = float(getattr(cfg, "spoken_max_seconds", 6))
        self.vad = load_vad() if self.spoken_names else None
        self.vad_threshold = 0.5
        self.gain = 4.0                    # microphone boost for the voice detector; the engine
                                           # replaces this once it has heard how loud you are
        self.spoken_audio = None           # set when way 3 wakes: the sentence, as float audio
        self.spoken_rest = ""              # what followed the name, e.g. "open Spotify"
        self.spoken_kind = ""              # "strong" (Jarvis) or "weak" (J)
        self._reset_sentence()

    # ------------------------------------------------------------------ housekeeping
    def _reset_sentence(self):
        self._lead: deque = deque(maxlen=6)    # the half second before speech starts
        self._sentence: list | None = None     # frames of the sentence being collected
        self._speech_run = 0
        self._quiet = 99                       # quiet frames before the current sound
        self._quiet_before = 0
        self._silent = 0
        self._speech_frames = 0
        self._too_long = False
        self._frames_seen = 0
        self._last_check_frame = -999

    def reset(self):
        """Forget everything heard so far (called after JARVIS speaks or finishes a command)."""
        self.model.reset()
        self._recent.clear()
        self._maybe_peak = 0.0
        self._frames_since_maybe = 0
        self._cooldown = 0
        if self.vad is not None:
            self.vad.reset_states()
        self._reset_sentence()

    def recent(self, seconds: float) -> np.ndarray:
        """The last few seconds of microphone audio, as one array."""
        if not self._recent:
            return np.zeros(0, np.int16)
        audio = np.concatenate(list(self._recent))
        return audio[-int(seconds * SAMPLE_RATE):]

    # ------------------------------------------------------------------ the main entry
    def process(self, frame: np.ndarray) -> str | None:
        """Feed one 80 ms chunk. Returns 'wake', 'verified', 'spoken', or None."""
        self._recent.append(frame)
        scores = self.model.predict(frame)
        score = float(max(scores.values())) if scores else 0.0
        self.last_score = score

        if score >= self.threshold:                    # way 1
            self._maybe_peak = 0.0
            return "wake"
        if self.strict:                                # standby: only "Hey Jarvis" itself; nothing is written down
            return None

        if self.verify is None:
            return None

        hit = self._maybe_check(score)                 # way 2
        if hit:
            return hit
        if self.spoken_names and len(frame) == FRAME:  # way 3
            return self._spoken_check(frame)
        return None

    # ------------------------------------------------------------------ way 2
    def _maybe_check(self, score: float) -> str | None:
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

    # ------------------------------------------------------------------ way 3
    def _spoken_check(self, frame: np.ndarray) -> str | None:
        self._frames_seen += 1
        boosted = np.clip(frame.astype(np.float32) * self.gain, -32768, 32767).astype(np.int16)
        is_speech = float(self.vad.predict(boosted, frame_size=FRAME // 2)) >= self.vad_threshold

        if self._sentence is None:                     # waiting for a sentence to start
            self._lead.append(frame)
            if is_speech:
                if self._speech_run == 0:
                    self._quiet_before = self._quiet
                self._speech_run += 1
                if self._speech_run >= 2:
                    self._quiet = 0
                    if self._too_long:
                        return None                    # still inside a long stretch of talk: ignore
                    if self._quiet_before >= 5:        # it began after a pause of 0.4 s or more
                        self._sentence = list(self._lead)
                        self._silent, self._speech_frames = 0, 2
            else:
                self._speech_run = 0
                self._quiet += 1
                if self._quiet >= 8:
                    self._too_long = False             # a proper pause: listen for sentences again
            return None

        # collecting a sentence
        self._sentence.append(frame)
        if is_speech:
            self._silent = 0
            self._speech_frames += 1
        else:
            self._silent += 1
        if len(self._sentence) * FRAME_S > self.max_sentence_s:
            # Too long to be someone calling JARVIS (a video, a chat): drop it unheard.
            self._sentence, self._too_long, self._speech_run, self._quiet = None, True, 0, 0
            return None
        if self._silent * FRAME_S < 0.6:
            return None

        # the sentence has ended
        frames, speech_s = self._sentence, self._speech_frames * FRAME_S
        self._sentence, self._speech_run, self._quiet = None, 0, self._silent
        if speech_s < 0.24 or self._frames_seen - self._last_check_frame < 12:
            return None                                # a click or cough, or we checked a second ago
        self._last_check_frame = self._frames_seen
        audio = np.concatenate(frames).astype(np.float32) / 32768.0
        heard = self.verify(audio) or ""
        found = router.spoken_wake(heard, self.short_names)
        if found is None:
            if 0 < len(heard.split()) <= 2 and speech_s < 1.5:           # a very short sound that was not taken for his name:
                print(f"[wake?] heard {heard!r}: not taken for my name", flush=True)   # shows what a lone \"J\" was written as
            return None                                # not for JARVIS: forgotten immediately
        self.spoken_kind, self.spoken_rest = found
        self.spoken_audio = audio
        self.last_score = 0.0
        return "spoken"
