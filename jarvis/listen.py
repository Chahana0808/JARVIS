"""Recording one spoken command: start when you start, stop when you stop.

A voice-activity detector (Silero VAD) says, for each 80 ms chunk, how likely it is
to be speech. We begin recording at the first speech and end after a short silence.
"""
from collections import deque
from dataclasses import dataclass

import numpy as np

from .settings import FRAME, FRAME_S, MODELS


@dataclass
class Recording:
    audio: np.ndarray      # float audio, -1..1, at 16 kHz
    speech_s: float        # seconds of actual speech heard during this recording


def load_vad():
    """The speech/not-speech detector (the model file came with the wake word download)."""
    from openwakeword.vad import VAD

    return VAD(model_path=str(MODELS / "wakeword" / "silero_vad.onnx"))


def gain_for(audio: np.ndarray) -> float:
    """How much to amplify the microphone so the voice detector hears speech clearly.

    The headset is about 8 times quieter than the laptop mic, and the detector gets
    unreliable on quiet audio (measured in Phase 1 testing). We look at how loud the
    last thing you said was and scale to a normal level. Laptop mic -> about 1.
    """
    if audio is None or len(audio) == 0:
        return 1.0
    level = np.abs(audio.astype(np.float32))
    if audio.dtype == np.int16:
        level = level / 32768.0
    loud = float(np.percentile(level, 99.5))        # ignores a stray click
    if loud < 1e-4:
        return 1.0
    return float(np.clip(0.7 / loud, 1.0, 20.0))


def record_command(source, vad, cfg, start_timeout_s: float, pre_audio: np.ndarray | None = None,
                   gain: float = 1.0, cancel=None) -> Recording | None:
    """Record until you stop speaking. Returns None if nobody spoke.

    source           where audio comes from (microphone or test files)
    cfg              the 'listen' section of settings.yaml
    start_timeout_s  give up if speech hasn't started within this time
    pre_audio        audio already captured (the wake word itself). If given, recording
                     counts as already started, so "Hey Jarvis, open Spotify" in one
                     breath is caught whole.
    gain             amplification used only for the speech/not-speech decision
    """
    vad.reset_states()
    frames: list[np.ndarray] = []
    lead_in: deque = deque(maxlen=6)       # keeps the half second before speech, so first words aren't clipped
    started = pre_audio is not None and len(pre_audio) > 0
    if started:
        frames.append(pre_audio)
    speech_run = 0                         # consecutive speech chunks (2 needed to start: ignores clicks)
    silent = 0.0
    waited = 0.0
    recorded = 0.0
    speech_s = 0.0

    while True:
        if cancel is not None and cancel():  # "go to sleep" / the space bar: stop listening at once
            return None
        frame = source.read()
        if frame is None:
            if source.finished:            # test files ran out
                break
            continue
        if len(frame) != FRAME:
            continue
        boosted = frame if gain == 1.0 else np.clip(frame.astype(np.float32) * gain, -32768, 32767).astype(np.int16)
        is_speech = float(vad.predict(boosted, frame_size=FRAME // 2)) >= cfg.vad_threshold

        if not started:
            lead_in.append(frame)
            speech_run = speech_run + 1 if is_speech else 0
            if speech_run >= 2:
                started = True
                frames.extend(lead_in)
                speech_s += 2 * FRAME_S
            else:
                waited += FRAME_S
                if waited >= start_timeout_s:
                    return None
            continue

        frames.append(frame)
        recorded += FRAME_S
        if is_speech:
            speech_s += FRAME_S
            silent = 0.0
        else:
            silent += FRAME_S
        if silent >= cfg.end_silence_s or recorded >= cfg.max_seconds:
            break

    if not started or not frames:
        return None
    return Recording(np.concatenate(frames).astype(np.float32) / 32768.0, speech_s)
