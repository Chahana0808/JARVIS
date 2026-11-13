"""Where audio comes from: the real microphone, or WAV files pretending to be one.

Both hand out audio in the same way: read() returns the next 80 ms chunk (1280
numbers, 16-bit, 16 kHz). The rest of JARVIS doesn't know or care which it is, which
is how the tests replay your recorded clips through the whole pipeline.
"""
import queue
import time
from math import gcd

import numpy as np

from .settings import FRAME, SAMPLE_RATE


class MicSource:
    """The live microphone."""

    finished = False   # a microphone never runs out
    live = True        # a real microphone (so JARVIS may listen for "stop" while he talks)

    def __init__(self, device: int | None = None):
        self.device = device
        self._queue: queue.Queue = queue.Queue()
        self._stream = None
        self.frame_wall = 0.0       # when (time.monotonic()) the driver handed over the frame read() returned last

    def __enter__(self):
        import sounddevice as sd

        def on_audio(indata, frames, time_info, status):   # called by the sound driver every 80 ms
            self._queue.put((indata[:, 0].copy(), time.monotonic()))

        self._stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16",
                                      blocksize=FRAME, device=self.device, callback=on_audio)
        self._stream.start()
        return self

    def __exit__(self, *exc):
        if self._stream:
            self._stream.stop()
            self._stream.close()

    def read(self, timeout: float = 1.0) -> np.ndarray | None:
        try:
            frame, self.frame_wall = self._queue.get(timeout=timeout)
            return frame
        except queue.Empty:
            return None

    def flush(self):
        """Throw away audio that piled up while JARVIS was busy or speaking."""
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break


class FileSource:
    """Plays WAV files one after another, with silence between, as if spoken into the mic."""

    live = False       # not a real microphone: nothing listens for "stop" while JARVIS talks

    def __init__(self, paths, gap_s: float = 1.2, tail_s: float = 3.0):
        import soundfile as sf
        from scipy.signal import resample_poly

        rng = np.random.default_rng(0)

        def room_tone(seconds: float) -> np.ndarray:
            # Very quiet hiss, like a real microphone between sentences. Perfect digital
            # silence never happens in real life and confuses the voice detector.
            return rng.normal(0, 8, int(SAMPLE_RATE * seconds)).astype(np.int16)

        pieces = [room_tone(0.5)]
        for path in paths:
            audio, rate = sf.read(str(path), dtype="float32", always_2d=True)
            audio = audio[:, 0]
            if rate != SAMPLE_RATE:
                g = gcd(SAMPLE_RATE, rate)
                audio = resample_poly(audio, SAMPLE_RATE // g, rate // g)
            pieces.append((np.clip(audio, -1, 1) * 32767).astype(np.int16))
            pieces.append(room_tone(gap_s))
        pieces.append(room_tone(tail_s))
        self._audio = np.concatenate(pieces)
        self._pos = 0
        self.finished = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def read(self, timeout: float = 0.0) -> np.ndarray | None:
        if self._pos + FRAME > len(self._audio):
            self.finished = True
            return None
        frame = self._audio[self._pos:self._pos + FRAME]
        self._pos += FRAME
        return frame

    def flush(self):
        pass
