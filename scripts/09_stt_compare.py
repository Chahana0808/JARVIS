"""Step 9: which Whisper model is best on YOUR recordings?

Uses the recordings made by 08_record_commands.py. For each model it measures speed
and word error rate, with and without a vocabulary hint (names like WhatsApp and
LinkedIn). Quiet recordings are levelled up first, as JARVIS will do.

    python scripts\\09_stt_compare.py
    python scripts\\09_stt_compare.py --models tiny.en base.en
"""
import argparse
import json
import time

import soundfile as sf

from common import (AUDIO_OUT, VOCAB_HINT, load_whisper, normalize_level, save_result,
                    set_priority, setup_console, to_16k, transcribe, word_error_rate)

setup_console()
parser = argparse.ArgumentParser()
parser.add_argument("--models", nargs="+", default=["tiny.en", "base.en", "small.en"])
args = parser.parse_args()

mics = {}
for folder in sorted(p for p in AUDIO_OUT.iterdir() if (p / "manifest.json").exists()):
    items = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    clips = []
    for item in items:
        if item.get("kind", "command") != "command":  # wake word clips are for 10_wake_calibrate.py
            continue
        audio, sr = sf.read(folder / item["file"], dtype="float32")
        clips.append((item["text"], normalize_level(to_16k(audio, sr))))
    mics[folder.name] = clips
if not mics:
    raise SystemExit("No recordings found. Run 08_record_commands.py first.")
print("Recordings found:", ", ".join(f"{k} ({len(v)} clips)" for k, v in mics.items()), "\n")

set_priority("high")
rows = []
print(f"{'model':9} {'mic':9} {'hint':5} {'s/clip':>7} {'word errors':>12} {'perfect':>8}")
for name in args.models:
    model = load_whisper(cpu_threads=8, name=name)
    transcribe(model, next(iter(mics.values()))[0][1])  # warm-up
    for mic, clips in mics.items():
        for hint in (False, True):
            times, wers, perfect, details = [], [], 0, []
            for text, audio in clips:
                t = time.perf_counter()
                heard = transcribe(model, audio, beam_size=1, prompt=VOCAB_HINT if hint else None)
                times.append(time.perf_counter() - t)
                w = word_error_rate(text, heard)
                wers.append(w)
                perfect += w == 0
                details.append({"said": text, "heard": heard, "wer": round(w, 3)})
            row = {"model": name, "mic": mic, "hint": hint, "s_per_clip": round(sum(times) / len(times), 2),
                   "wer": round(sum(wers) / len(wers), 3), "perfect": f"{perfect}/{len(clips)}", "details": details}
            rows.append(row)
            print(f"{name:9} {mic:9} {'yes' if hint else 'no':5} {row['s_per_clip']:7.2f} {row['wer']:11.1%} {row['perfect']:>8}")
    del model
set_priority("normal")
print("\nSaved:", save_result("09_stt_compare", {"rows": rows}))
print("Details of every transcription are in that file.")
