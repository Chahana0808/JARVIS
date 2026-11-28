"""Speaker verification (Phase 7): JARVIS acts only on C's voice.

How it works: a small voice-recognition model (WeSpeaker ResNet34, run by onnxruntime on this laptop) turns a few seconds of speech
into a "voiceprint" (256 numbers). Once, she records about 30 seconds of her voice (`python -m jarvis.speaker enroll`); the average
voiceprint is kept in data/voiceprint.npy (private: data/ is never committed). After that, every command is compared with it: if
the voice is not hers (someone talking nearby, the television), the command is ignored. Nothing is sent anywhere.

Very short sounds (under min_speech_s, about a second: "yes", "no") are let through, because a second of speech is too little to
tell voices apart reliably; the risk there is small.

    python -m jarvis.speaker enroll      record her voice (6 short sentences) and save the voiceprint
    python -m jarvis.speaker test        say something: prints how much it sounds like her
    python -m jarvis.speaker forget      delete the voiceprint (JARVIS then answers anyone again)
"""
import json
from pathlib import Path

import numpy as np

from .settings import MODELS, ROOT

MODEL_FILE = MODELS / "speaker" / "voxceleb_resnet34_LM.onnx"
PRINT_FILE = ROOT / "data" / "voiceprint.npy"
INFO_FILE = ROOT / "data" / "voiceprint.json"
SR = 16000


# ------------------------------------------------------------------ the sound features the model expects (Kaldi-style filterbanks)
def _mel(f):
    return 1127.0 * np.log1p(np.asarray(f, dtype=np.float64) / 700.0)


def _mel_banks(n_mels: int = 80, n_fft: int = 512, low: float = 20.0, high: float = SR / 2) -> np.ndarray:
    bins = n_fft // 2
    fft_mel = _mel(np.arange(bins) * SR / n_fft)
    edges = np.linspace(_mel(low), _mel(high), n_mels + 2)
    banks = np.zeros((n_mels, bins + 1))
    for m in range(n_mels):
        left, centre, right = edges[m], edges[m + 1], edges[m + 2]
        up = (fft_mel - left) / (centre - left)
        down = (right - fft_mel) / (right - centre)
        banks[m, :bins] = np.maximum(0.0, np.minimum(up, down))
    return banks


_BANKS = None


def fbank(wave: np.ndarray, n_mels: int = 80) -> np.ndarray:
    """(frames, 80) log mel filterbank energies of 16 kHz audio (floats in -1..1), mean-normalised over time."""
    global _BANKS
    x = np.asarray(wave, dtype=np.float64).reshape(-1) * 32768.0
    size, shift = 400, 160                                       # 25 ms frames every 10 ms
    if len(x) < size:
        x = np.pad(x, (0, size - len(x)))
    count = 1 + (len(x) - size) // shift
    idx = np.arange(size)[None, :] + shift * np.arange(count)[:, None]
    frames = x[idx]
    frames = frames - frames.mean(axis=1, keepdims=True)         # remove the DC offset
    frames = np.concatenate([frames[:, :1] * (1 - 0.97), frames[:, 1:] - 0.97 * frames[:, :-1]], axis=1)   # pre-emphasis
    window = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(size) / (size - 1))) ** 0.85                        # the "povey" window
    power = np.abs(np.fft.rfft(frames * window, n=512)) ** 2
    if _BANKS is None or _BANKS.shape[0] != n_mels:
        _BANKS = _mel_banks(n_mels)
    feats = np.log(np.maximum(power @ _BANKS.T, np.finfo(np.float64).eps))
    return (feats - feats.mean(axis=0, keepdims=True)).astype(np.float32)


# ------------------------------------------------------------------ the model and the check
class VoiceModel:
    def __init__(self, path: Path = MODEL_FILE):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        self.input = self.session.get_inputs()[0].name

    def embed(self, wave: np.ndarray) -> np.ndarray:
        feats = fbank(wave)[None, :, :]
        vec = np.asarray(self.session.run(None, {self.input: feats})[0], dtype=np.float32).reshape(-1)
        return vec / (np.linalg.norm(vec) + 1e-9)


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / ((np.linalg.norm(a) * np.linalg.norm(b)) + 1e-9))


class SpeakerCheck:
    """Is this her voice? `ready` is False (and every voice is accepted) until the model and her voiceprint both exist."""

    def __init__(self, cfg=None, model=None, voiceprint: np.ndarray | None = None):
        self.enabled = bool(getattr(cfg, "enabled", True)) if cfg is not None else True
        raw = getattr(cfg, "threshold", "auto") if cfg is not None else "auto"
        self.threshold = 0.45 if raw in (None, "auto") else float(raw)    # "auto": the one worked out when she enrolled
        self.min_speech_s = float(getattr(cfg, "min_speech_s", 1.0)) if cfg is not None else 1.0
        self.model, self.voiceprint = model, voiceprint
        self.last_score: float | None = None
        if voiceprint is None and PRINT_FILE.exists():
            self.voiceprint = np.load(PRINT_FILE)
            if raw in (None, "auto") and INFO_FILE.exists():
                try:
                    self.threshold = float(json.loads(INFO_FILE.read_text()).get("threshold", self.threshold))
                except Exception:
                    pass
        if model is None and self.voiceprint is not None and MODEL_FILE.exists() and self.enabled:
            try:
                self.model = VoiceModel()
            except Exception:
                self.model = None

    @property
    def ready(self) -> bool:
        return self.enabled and self.model is not None and self.voiceprint is not None

    def is_her(self, wave: np.ndarray, speech_s: float | None = None) -> bool:
        """True unless the voice is clearly not hers. Short sounds and an unready check always pass."""
        self.last_score = None
        if not self.ready:
            return True
        seconds = speech_s if speech_s is not None else len(wave) / SR
        if seconds < self.min_speech_s:
            return True
        self.last_score = similarity(self.model.embed(wave), self.voiceprint)
        return self.last_score >= self.threshold


# ------------------------------------------------------------------ enrolling her voice
SENTENCES = [
    "Hey Jarvis, what is the weather like in Vadodara today?",
    "Open Chrome on my personal profile and search for the latest news.",
    "Write an email to my professor saying I will submit the report on Monday.",
    "How many unread messages do I have on WhatsApp?",
    "Explain how a rainbow forms, and keep it short please.",
    "Jarvis, go to sleep. I will call you when I need you.",
]


def enroll(model: VoiceModel, clips: list[np.ndarray]) -> dict:
    """Average voiceprint of her clips, and a threshold suited to how consistent her voice was."""
    vecs = [model.embed(c) for c in clips]
    centre = np.mean(vecs, axis=0)
    centre = centre / (np.linalg.norm(centre) + 1e-9)
    selfs = [similarity(v, centre) for v in vecs]
    threshold = round(float(min(0.5, max(0.3, min(selfs) - 0.2))), 3)
    return {"voiceprint": centre.astype(np.float32), "self_scores": [round(s, 3) for s in selfs], "threshold": threshold}


def _record(seconds: float) -> np.ndarray:
    import sounddevice as sd

    audio = sd.rec(int(seconds * SR), samplerate=SR, channels=1, dtype="float32")
    sd.wait()
    return audio.reshape(-1)


def main(argv=None):
    import sys

    action = (argv if argv is not None else sys.argv[1:] or ["test"])[0]
    if action == "forget":
        for f in (PRINT_FILE, INFO_FILE):
            f.unlink(missing_ok=True)
        print("Voiceprint deleted. JARVIS answers any voice again.")
        return
    if not MODEL_FILE.exists():
        print(f"The voice model is missing: {MODEL_FILE}\nIt is a one-time download of about 26 MB (see docs/JOURNAL.md, Phase 7).")
        return
    model = VoiceModel()
    if action == "enroll":
        print("I will show six sentences. Read each one aloud in your normal voice, at your normal distance from the laptop.\n")
        clips = []
        for i, sentence in enumerate(SENTENCES, 1):
            input(f"[{i}/6] Press Enter, then say:  \"{sentence}\"")
            print("      recording for 5 seconds...")
            clips.append(_record(5.0))
        out = enroll(model, clips)
        PRINT_FILE.parent.mkdir(parents=True, exist_ok=True)
        np.save(PRINT_FILE, out["voiceprint"])
        INFO_FILE.write_text(json.dumps({"threshold": out["threshold"], "self_scores": out["self_scores"]}, indent=2))
        print(f"\nSaved your voiceprint (private, in {PRINT_FILE.parent}). How alike your six recordings were: {out['self_scores']}")
        print(f"Voices scoring below {out['threshold']} will be ignored. Restart JARVIS to use it.")
    else:
        if not PRINT_FILE.exists():
            print("No voiceprint yet: run  python -m jarvis.speaker enroll  first.")
            return
        input("Press Enter, then say something for 4 seconds...")
        score = similarity(model.embed(_record(4.0)), np.load(PRINT_FILE))
        threshold = json.loads(INFO_FILE.read_text()).get("threshold", 0.45) if INFO_FILE.exists() else 0.45
        print(f"Score {score:.2f} (yours if at least {threshold}): {'that is you' if score >= threshold else 'not you'}")


if __name__ == "__main__":
    main()
