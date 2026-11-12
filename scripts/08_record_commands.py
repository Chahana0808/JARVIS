"""Step 8 (YOU run this one): record yourself saying typical commands and wake words.

The recordings are saved, so I can test different speech-recognition models and wake
word settings on YOUR real voice again and again without asking you to repeat
anything. Audio stays on this computer (benchmarks/audio/ is not committed to git).

Run once per microphone (about 4 minutes each):
    python scripts\\08_record_commands.py --label headset
    python scripts\\08_record_commands.py --label laptop

Tips: speak naturally, as you would to JARVIS. If you stumble, just carry on.
"""
import argparse
import json
import time

import numpy as np
import sounddevice as sd
import soundfile as sf

from common import AUDIO_OUT, setup_console

setup_console()
parser = argparse.ArgumentParser()
parser.add_argument("--label", required=True, help="headset or laptop")
parser.add_argument("--device", type=int, default=None, help="microphone number")
args = parser.parse_args()

# (what to say, kind, seconds to record)
ITEMS = [
    ("Open WhatsApp, LinkedIn and Spotify", "command", 5),
    ("Search how to make a birthday card on YouTube", "command", 5),
    ("Open LinkedIn and search Satya Nadella", "command", 5),
    ("Give me the latest news on technology", "command", 5),
    ("What are the updates on the stock market", "command", 5),
    ("What's the weather for the next five days, can I plan a trip", "command", 6),
    ("Will it rain in Goa this weekend", "command", 5),
    ("Turn off Bluetooth", "command", 4),
    ("What's the battery percentage on my laptop", "command", 5),
    ("Turn off all the open apps and end all tasks", "command", 5),
    ("Hey Jarvis, open WhatsApp and Spotify", "command", 5),
    ("Good morning Jarvis, how does my day look", "command", 5),
    # Wake word clips: said one at a time, like you would really call JARVIS.
    ("Jarvis", "wake_jarvis", 3),
    ("Jarvis", "wake_jarvis", 3),
    ("Jarvis", "wake_jarvis", 3),
    ("Hey Jarvis", "wake_hey_jarvis", 3),
    ("Hey Jarvis", "wake_hey_jarvis", 3),
    ("Hey Jarvis", "wake_hey_jarvis", 3),
    # Ordinary talk that must NOT wake JARVIS (the middle one has a sound-alike name).
    ("I think Travis said he would call me later", "wake_negative", 5),
    ("That was a really nice dinner, thank you", "wake_negative", 4),
    ("Hey, are you coming to class today", "wake_negative", 4),
]
RATE = 16000
device = args.device if args.device is not None else sd.default.device[0]
folder = AUDIO_OUT / args.label
folder.mkdir(parents=True, exist_ok=True)
print(f"Microphone: {sd.query_devices(device)['name']}   label: {args.label}")
print(f"{len(ITEMS)} short recordings. Press Enter, wait for the beep, then say it.\n")

manifest = []
for i, (text, kind, seconds) in enumerate(ITEMS, start=1):
    verb = "Say just" if kind.startswith("wake_j") or kind == "wake_hey_jarvis" else "Say"
    input(f"[{i}/{len(ITEMS)}] {verb}:  {text}\n      Press Enter... ")
    time.sleep(0.6)
    print("      \a** RECORDING **", flush=True)
    rec = sd.rec(int(seconds * RATE), samplerate=RATE, channels=1, dtype="float32", device=device)
    sd.wait()
    path = folder / f"{i:02d}.wav"
    sf.write(path, rec[:, 0], RATE)
    manifest.append({"file": path.name, "text": text, "kind": kind, "peak": round(float(np.max(np.abs(rec))), 3)})

(folder / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
print(f"\nDone. Saved {len(manifest)} recordings to {folder}")
