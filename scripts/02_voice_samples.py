"""Step 2: make voice samples so YOU can pick JARVIS's voice by ear.

Creates WAV files in benchmarks/voices/ and measures how fast Kokoro speaks.
'Real-time factor' (RTF) below 1.0 means it makes speech faster than it plays.
"""
import time

import soundfile as sf

from common import VOICES_OUT, free_ram_gb, kokoro_say, load_kokoro, save_result, setup_console

setup_console()
LINES = [
    "Good morning, C. All three apps are open.",
    "Technically you could skip it. You would land at seventy four point one percent, a shade under the line.",
    "Nifty is up zero point four percent, and Sensex is up zero point three. A civilised day, if you like green.",
]

VOICES_OUT.mkdir(parents=True, exist_ok=True)
t0 = time.perf_counter()
ram_before = free_ram_gb()
kokoro = load_kokoro()
load_s = time.perf_counter() - t0
print(f"Kokoro loaded in {load_s:.1f}s (free RAM {ram_before:.1f} -> {free_ram_gb():.1f} GB)")

available = sorted(kokoro.get_voices())
british = [v for v in available if v.startswith(("bm_", "bf_"))]
print("British voices in the voices file:", ", ".join(british))

# Male British voices first: they are the JARVIS candidates. A couple of female ones
# are included only so you can compare.
candidates = [v for v in british if v.startswith("bm_")] + [v for v in british if v.startswith("bf_")][:2]

results = []
for voice in candidates:
    for n, text in enumerate(LINES, start=1):
        t = time.perf_counter()
        samples, sr = kokoro_say(kokoro, text, voice)
        synth_s = time.perf_counter() - t
        audio_s = len(samples) / sr
        path = VOICES_OUT / f"{voice}_{n}.wav"
        sf.write(path, samples, sr)
        results.append({"voice": voice, "line": n, "synth_s": round(synth_s, 2),
                        "audio_s": round(audio_s, 2), "rtf": round(synth_s / audio_s, 2)})
        print(f"{voice:12} line {n}: {synth_s:5.2f}s to make {audio_s:5.2f}s of audio (RTF {synth_s / audio_s:.2f})")

mean_rtf = sum(r["rtf"] for r in results) / len(results)
print(f"\nMean real-time factor: {mean_rtf:.2f}  (below 1.0 = faster than real time)")
print(f"Listen to the files in: {VOICES_OUT}")
save_result("02_voices", {"load_s": round(load_s, 2), "british_voices": british,
                          "mean_rtf": round(mean_rtf, 2), "runs": results})
