"""Shared paths and helpers for the Phase 0 benchmark scripts.

Every script imports from here, so file locations live in ONE place.
If you ever move the models folder, change it here only.
"""
import json
import shutil
import sys
import time
from math import gcd
from pathlib import Path

import numpy as np
import psutil

# ---------------------------------------------------------------- locations
ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
WHISPER_DIR = MODELS / "whisper" / "small.en"
KOKORO_MODEL = MODELS / "kokoro" / "kokoro-v1.0.int8.onnx"
KOKORO_VOICES = MODELS / "kokoro" / "voices-v1.0.bin"
WAKE_DIR = MODELS / "wakeword"
HEY_JARVIS = WAKE_DIR / "hey_jarvis_v0.1.onnx"
MELSPEC = WAKE_DIR / "melspectrogram.onnx"
EMBEDDING = WAKE_DIR / "embedding_model.onnx"

BENCH = ROOT / "benchmarks"
VOICES_OUT = BENCH / "voices"
AUDIO_OUT = BENCH / "audio"
RESULTS = BENCH / "results"

LLM_MODEL = "qwen3:4b-instruct-2507-q4_K_M"

# Sentences used by several tests: things you will actually say to JARVIS.
TEST_COMMANDS = [
    "Open WhatsApp, LinkedIn and Spotify",
    "Search how to make a birthday card on YouTube",
    "Give me the latest news on technology",
    "What are the updates on the stock market",
    "What's the weather for the next five days, can I plan a trip",
    "Turn off Bluetooth",
    "What's the battery percentage on my laptop",
    "Turn off all the open apps and end all tasks",
]


def setup_console():
    """Make Windows consoles print any character without crashing."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


def set_priority(level: str = "normal"):
    """Windows can park a background-looking Python process on its slow 'efficiency'
    cores. Raising priority for the short bursts when JARVIS listens or speaks keeps
    it on the fast cores (measured: Kokoro went from slower than real time to 2.4x
    faster than real time). Use 'normal' again when idle.
    """
    levels = {
        "normal": psutil.NORMAL_PRIORITY_CLASS,
        "above": psutil.ABOVE_NORMAL_PRIORITY_CLASS,
        "high": psutil.HIGH_PRIORITY_CLASS,
    }
    psutil.Process().nice(levels[level])


def free_ram_gb() -> float:
    """Memory the whole system could still hand out right now, in GB."""
    return psutil.virtual_memory().available / 1024**3


def save_result(name: str, data: dict) -> Path:
    """Write a results file under benchmarks/results/ and return its path."""
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"{name}.json"

    def plain(o):  # numpy numbers (float32 etc.) are not JSON-friendly; convert them
        return o.item() if hasattr(o, "item") else str(o)

    path.write_text(json.dumps(data, indent=2, default=plain), encoding="utf-8")
    return path


# ---------------------------------------------------------------- audio helpers
def to_16k(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    """Whisper and the wake word model both want 16,000 samples per second."""
    from scipy.signal import resample_poly

    samples = np.asarray(samples, dtype=np.float32)
    if sample_rate == 16000:
        return samples
    g = gcd(16000, sample_rate)
    return resample_poly(samples, 16000 // g, sample_rate // g).astype(np.float32)


def to_int16(samples: np.ndarray) -> np.ndarray:
    return (np.clip(samples, -1.0, 1.0) * 32767).astype(np.int16)


# ---------------------------------------------------------------- model loaders
def load_kokoro(threads: int = 8):
    """Kokoro with the CPU thread count that measured fastest on this laptop
    (see 02c_kokoro_priority.py). Pair it with set_priority('high') while speaking."""
    import onnxruntime as rt
    from kokoro_onnx import Kokoro

    opts = rt.SessionOptions()
    opts.intra_op_num_threads = threads
    opts.inter_op_num_threads = 1
    session = rt.InferenceSession(str(KOKORO_MODEL), sess_options=opts, providers=["CPUExecutionProvider"])
    return Kokoro.from_session(session, str(KOKORO_VOICES))


def kokoro_say(kokoro, text: str, voice: str = "bm_george"):
    """Return (samples, sample_rate). British voices start with 'b', American with 'a'."""
    lang = "en-gb" if voice.startswith("b") else "en-us"
    return kokoro.create(text, voice=voice, speed=1.0, lang=lang)


def load_whisper(cpu_threads: int = 0, name: str = "small.en"):
    """Load a Whisper model from models/whisper/<name> (tiny.en, base.en or small.en)."""
    from faster_whisper import WhisperModel

    return WhisperModel(
        str(MODELS / "whisper" / name), device="cpu", compute_type="int8", cpu_threads=cpu_threads
    )


# Words Whisper often gets wrong. Giving them as a hint helps the small models a lot.
VOCAB_HINT = "Jarvis, WhatsApp, LinkedIn, Spotify, YouTube, Bluetooth, Nifty, Sensex, Telegram."


def normalize_level(audio_16k: np.ndarray, target_peak: float = 0.9) -> np.ndarray:
    """Make a quiet recording (like the headset) as loud as a normal one."""
    peak = float(np.max(np.abs(audio_16k))) if len(audio_16k) else 0.0
    return audio_16k if peak < 1e-4 else (audio_16k * (target_peak / peak)).astype(np.float32)


def transcribe(model, audio_16k: np.ndarray, beam_size: int = 1, prompt: str | None = None) -> str:
    segments, _info = model.transcribe(
        audio_16k, beam_size=beam_size, language="en", vad_filter=False, initial_prompt=prompt
    )
    return " ".join(s.text.strip() for s in segments).strip()


def load_wake_model():
    """openWakeWord with our local 'hey jarvis' model.

    The library also needs two helper models (melspectrogram + embedding). We
    pass their paths directly; if this library version does not accept those
    arguments, we copy them into the package folder instead.
    """
    from openwakeword.model import Model

    try:
        return Model(
            wakeword_models=[str(HEY_JARVIS)],
            inference_framework="onnx",
            melspec_model_path=str(MELSPEC),
            embedding_model_path=str(EMBEDDING),
        )
    except TypeError:
        import openwakeword

        target = Path(openwakeword.__file__).parent / "resources" / "models"
        target.mkdir(parents=True, exist_ok=True)
        for src in (MELSPEC, EMBEDDING):
            shutil.copy(src, target / src.name)
        return Model(wakeword_models=[str(HEY_JARVIS)], inference_framework="onnx")


def wake_scores(model, samples_16k: np.ndarray, lead_s: float = 1.0, tail_s: float = 1.0):
    """Feed audio to the wake word model in 80 ms frames.

    Returns (max_score, ms_per_frame, frame_count). Silence is added before and
    after so the model has context, like a real always-listening microphone.
    """
    frame = 1280  # 80 ms at 16 kHz: the size openWakeWord is designed for
    pcm = to_int16(
        np.concatenate(
            [np.zeros(int(16000 * lead_s), np.float32), samples_16k, np.zeros(int(16000 * tail_s), np.float32)]
        )
    )
    if hasattr(model, "reset"):
        model.reset()
    best = 0.0
    frames = 0
    t0 = time.perf_counter()
    for i in range(0, len(pcm) - frame + 1, frame):
        scores = model.predict(pcm[i : i + frame])
        best = max(best, max(scores.values()) if scores else 0.0)
        frames += 1
    elapsed = time.perf_counter() - t0
    return best, (elapsed / max(frames, 1)) * 1000, frames


# ---------------------------------------------------------------- text helpers
def words(text: str) -> list[str]:
    cleaned = "".join(c.lower() if c.isalnum() or c.isspace() else " " for c in text)
    return cleaned.split()


def word_error_rate(reference: str, heard: str) -> float:
    """Classic word error rate: edits needed / words in the reference."""
    r, h = words(reference), words(heard)
    d = list(range(len(h) + 1))
    for i, rw in enumerate(r, start=1):
        prev, d[0] = d[0], i
        for j, hw in enumerate(h, start=1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (rw != hw))
            prev = cur
    return d[len(h)] / max(len(r), 1)
