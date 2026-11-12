"""Step 4: wake word CPU cost, plus an early look at "Jarvis" and "J".

Kokoro speaks the wake phrases and some sound-alikes; openWakeWord scores each.
A score of 0.5 or more counts as 'heard it'. Synthetic voices are NOT your voice,
so this is only a first hint. The real test is 07_mic_test.py with your microphone.
"""
from common import (kokoro_say, load_kokoro, load_wake_model, save_result,
                    setup_console, to_16k, wake_scores)

setup_console()
THRESHOLD = 0.5
VOICES = ["bm_george", "bm_lewis", "bf_emma", "am_adam", "af_heart"]

SHOULD_WAKE = ["Hey Jarvis", "Jarvis", "Hey J", "J"]
SHOULD_NOT_WAKE = ["Hey Siri", "Okay Google", "Hey Travis", "Hey Gary", "Open WhatsApp and Spotify",
                   "What is the weather tomorrow", "Turn off Bluetooth"]

kokoro = load_kokoro()
wake = load_wake_model()
available = set(kokoro.get_voices())
voices = [v for v in VOICES if v in available]
print("Voices used:", ", ".join(voices))

all_ms = []
rows = []
print(f"\n{'phrase':30} {'best score':>10}   per-voice scores")
for group, phrases in (("SHOULD wake", SHOULD_WAKE), ("should NOT wake", SHOULD_NOT_WAKE)):
    print(f"--- {group} ---")
    for phrase in phrases:
        scores = []
        for v in voices:
            samples, sr = kokoro_say(kokoro, phrase, v)
            best, ms, _ = wake_scores(wake, to_16k(samples, sr))
            scores.append(best)
            all_ms.append(ms)
        woke = sum(s >= THRESHOLD for s in scores)
        rows.append({"phrase": phrase, "group": group, "scores": [round(s, 2) for s in scores],
                     "voices_that_woke": woke, "voices_total": len(scores)})
        print(f"{phrase:30} {max(scores):10.2f}   " + " ".join(f"{s:.2f}" for s in scores)
              + f"   ({woke}/{len(scores)} woke)")

ms = sum(all_ms) / len(all_ms)
print(f"\nCPU cost: {ms:.1f} ms of compute per 80 ms audio frame "
      f"= about {ms / 80 * 100:.0f}% of one core while listening")
save_result("04_wakeword", {"threshold": THRESHOLD, "voices": voices,
                            "ms_per_frame": round(ms, 2), "cpu_share_of_one_core_pct": round(ms / 80 * 100, 1),
                            "rows": rows})
