"""Step 3: how fast is each Whisper model on this laptop?

Kokoro speaks the test commands and each Whisper model listens to them. Clean
synthetic speech is easy, so the accuracy here is a BEST CASE; the speed numbers
are real. (Accuracy on YOUR voice is measured by 09_stt_compare.py.)

Run all models:      python scripts/03_stt_speed.py
Run chosen models:   python scripts/03_stt_speed.py --models tiny.en base.en
"""
import argparse
import time

from common import (TEST_COMMANDS, free_ram_gb, kokoro_say, load_kokoro, load_whisper,
                    save_result, set_priority, setup_console, to_16k, transcribe, word_error_rate)

setup_console()
parser = argparse.ArgumentParser()
parser.add_argument("--models", nargs="+", default=["tiny.en", "base.en", "small.en"])
args = parser.parse_args()

set_priority("high")  # keeps the work on the fast CPU cores (see 02c_kokoro_priority.py)
print("Making test audio with Kokoro...")
kokoro = load_kokoro()
clips = []
for text in TEST_COMMANDS:
    samples, sr = kokoro_say(kokoro, text, "bm_lewis")
    clips.append((text, to_16k(samples, sr)))
del kokoro
audio_total_s = sum(len(a) for _, a in clips) / 16000
print(f"{len(clips)} clips, {audio_total_s:.1f}s of audio in total\n")

results = []
for name in args.models:
    ram_before = free_ram_gb()
    t0 = time.perf_counter()
    model = load_whisper(cpu_threads=8, name=name)
    load_s = time.perf_counter() - t0
    transcribe(model, clips[0][1])  # warm-up so the first timing is fair
    times, wers = [], []
    for text, audio in clips:
        t = time.perf_counter()
        heard = transcribe(model, audio, beam_size=1)
        times.append(time.perf_counter() - t)
        wers.append(word_error_rate(text, heard))
    row = {"model": name, "load_s": round(load_s, 2), "ram_used_gb": round(ram_before - free_ram_gb(), 2),
           "mean_s_per_clip": round(sum(times) / len(times), 2), "slowest_s": round(max(times), 2),
           "rtf": round(sum(times) / audio_total_s, 2), "mean_wer": round(sum(wers) / len(wers), 3)}
    results.append(row)
    print(f"{name:9} {row['mean_s_per_clip']:5.2f}s per clip (slowest {row['slowest_s']:.2f}s)   "
          f"RTF {row['rtf']:.2f}   word errors {row['mean_wer']:.1%}   load {load_s:.1f}s   RAM ~{row['ram_used_gb']:.2f} GB")
    del model
set_priority("normal")
print("\nSaved:", save_result("03_stt_models", {"audio_total_s": round(audio_total_s, 1), "runs": results}))
