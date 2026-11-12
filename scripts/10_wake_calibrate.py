"""Step 10: pick the wake word sensitivity that suits YOUR voice and microphones.

Uses the wake clips recorded by 08_record_commands.py: "Jarvis" x3, "Hey Jarvis" x3,
and 3 ordinary sentences that must NOT wake JARVIS. For each threshold it counts
how many real wake-ups were caught and how many false alarms happened.

Lower threshold = catches more, but risks false alarms. We want the lowest
threshold that still has zero false alarms.
"""
import json

import soundfile as sf

from common import (AUDIO_OUT, load_wake_model, normalize_level, save_result,
                    setup_console, to_16k, wake_scores)

setup_console()
THRESHOLDS = [0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 0.7]
wake = load_wake_model()
summary = {}

for folder in sorted(p for p in AUDIO_OUT.iterdir() if (p / "manifest.json").exists()):
    items = [i for i in json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
             if i.get("kind", "").startswith("wake_")]
    if not items:
        print(f"{folder.name}: no wake clips recorded (re-run 08_record_commands.py)")
        continue
    for variant in ("raw", "levelled up"):
        scores = {"wake_jarvis": [], "wake_hey_jarvis": [], "wake_negative": []}
        for item in items:
            audio, sr = sf.read(folder / item["file"], dtype="float32")
            audio = to_16k(audio, sr)
            if variant != "raw":
                audio = normalize_level(audio)
            best, _, _ = wake_scores(wake, audio, lead_s=0.5, tail_s=0.5)
            scores[item["kind"]].append(round(float(best), 2))
        print(f"\n=== {folder.name} mic, {variant} ===")
        print(f"  'Jarvis'     scores: {scores['wake_jarvis']}")
        print(f"  'Hey Jarvis' scores: {scores['wake_hey_jarvis']}")
        print(f"  must-not-wake scores: {scores['wake_negative']}")
        print(f"  {'threshold':>9} {'Jarvis':>7} {'Hey Jarvis':>11} {'false alarms':>13}")
        best_threshold = None
        for t in THRESHOLDS:
            j = sum(s >= t for s in scores["wake_jarvis"])
            h = sum(s >= t for s in scores["wake_hey_jarvis"])
            fa = sum(s >= t for s in scores["wake_negative"])
            print(f"  {t:9.2f} {j:5}/{len(scores['wake_jarvis'])} {h:9}/{len(scores['wake_hey_jarvis'])} "
                  f"{fa:11}/{len(scores['wake_negative'])}")
            if best_threshold is None and fa == 0 and h == len(scores["wake_hey_jarvis"]):
                best_threshold = t
        print(f"  -> lowest threshold with no false alarms that catches every 'Hey Jarvis': {best_threshold}")
        summary[f"{folder.name} / {variant}"] = {"scores": scores, "suggested_threshold": best_threshold}

print("\nSaved:", save_result("10_wake_calibration", summary))
