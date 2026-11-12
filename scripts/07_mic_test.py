"""Step 7 (YOU run this one): test your real microphone.

It asks you to say a few things, records each, and reports:
  * how loud and how noisy the recording is,
  * whether the wake word model heard "Hey Jarvis" / "Jarvis" / "Hey J" / "J",
  * what Whisper transcribed.

Run it once per setup, with a label:
    python scripts\\07_mic_test.py --label headset
    python scripts\\07_mic_test.py --label laptop      (try it with music playing quietly too)

Optional: --device 3 picks a specific microphone from the list printed at the start.
"""
import argparse
import time

import numpy as np
import sounddevice as sd

from common import load_whisper, load_wake_model, save_result, setup_console, transcribe, wake_scores

setup_console()
parser = argparse.ArgumentParser()
parser.add_argument("--label", default="mic", help="e.g. headset or laptop")
parser.add_argument("--device", type=int, default=None, help="microphone number from the list")
args = parser.parse_args()

RATE = 16000
STEPS = [
    ("hey_jarvis", "Say  'Hey Jarvis'  three times, with a short pause between.", 8),
    ("jarvis", "Say just  'Jarvis'  three times.", 8),
    ("hey_j", "Say  'Hey J'  three times.", 8),
    ("j", "Say just the letter  'J'  three times.", 8),
    ("command", "Say:  Open WhatsApp, LinkedIn and Spotify", 6),
    ("search", "Say:  Search how to make a birthday card on YouTube", 6),
    ("silence", "Stay SILENT (this measures background noise).", 4),
]


def dbfs(x: np.ndarray) -> float:
    """Loudness relative to the loudest possible signal. Closer to 0 = louder."""
    return float(20 * np.log10(max(np.sqrt(np.mean(np.square(x))), 1e-9)))


print("Microphones found:")
for i, d in enumerate(sd.query_devices()):
    if d["max_input_channels"] > 0 and d["hostapi"] == 0:
        print(f"  [{i}] {d['name']}")
device = args.device if args.device is not None else sd.default.device[0]
print(f"\nUsing device {device}: {sd.query_devices(device)['name']}   label: {args.label}")
print("Loading models (a few seconds)...")
wake, whisper = load_wake_model(), load_whisper(cpu_threads=4)

results = []
for key, instruction, seconds in STEPS:
    input(f"\n>>> {instruction}\n    Press Enter, then start speaking after the beep... ")
    print("    3...", end="", flush=True)
    time.sleep(1)
    print(" 2...", end="", flush=True)
    time.sleep(1)
    print(" 1...", flush=True)
    time.sleep(1)
    print("    \a** RECORDING **", flush=True)
    rec = sd.rec(int(seconds * RATE), samplerate=RATE, channels=1, dtype="float32", device=device)
    sd.wait()
    audio = rec[:, 0]
    best, _, _ = wake_scores(wake, audio, lead_s=0, tail_s=0)
    heard = transcribe(whisper, audio) if key != "silence" else ""
    row = {"step": key, "peak_dbfs": round(dbfs(np.array([np.abs(audio).max()])), 1),
           "rms_dbfs": round(dbfs(audio), 1), "wake_score": round(best, 2), "heard": heard}
    results.append(row)
    print(f"    loudness {row['rms_dbfs']} dBFS (peak {row['peak_dbfs']})   wake score {best:.2f}   heard: {heard!r}")

noise = next(r for r in results if r["step"] == "silence")["rms_dbfs"]
speech = np.mean([r["rms_dbfs"] for r in results if r["step"] in ("command", "search")])
print(f"\nBackground noise {noise} dBFS, speech {speech:.1f} dBFS  ->  gap {speech - noise:.1f} dB (bigger is better; 25+ is good)")
print("Saved:", save_result(f"07_mic_{args.label}", {"device": sd.query_devices(device)["name"], "label": args.label,
                                                      "noise_dbfs": noise, "speech_dbfs": round(float(speech), 1), "steps": results}))
