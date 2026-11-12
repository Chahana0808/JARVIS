"""Step 2b: Kokoro was slower than real time. Can CPU thread settings fix it?

Tries different numbers of CPU threads, and measures how soon the FIRST piece of
audio is ready when streaming (what matters for how fast JARVIS starts talking).
"""
import asyncio
import time

import onnxruntime as rt

from common import KOKORO_MODEL, KOKORO_VOICES, save_result, setup_console

setup_console()
from kokoro_onnx import Kokoro  # noqa: E402  (imported after setup_console on purpose)

VOICE = "bm_george"
TEXT = "Technically you could skip it. You would land at seventy four point one percent, a shade under the line."
SHORT = "Right away, C."


def make_kokoro(threads: int) -> Kokoro:
    opts = rt.SessionOptions()
    opts.intra_op_num_threads = threads  # how many CPU threads the model may use
    opts.inter_op_num_threads = 1
    opts.graph_optimization_level = rt.GraphOptimizationLevel.ORT_ENABLE_ALL
    session = rt.InferenceSession(str(KOKORO_MODEL), sess_options=opts, providers=["CPUExecutionProvider"])
    return Kokoro.from_session(session, str(KOKORO_VOICES))


async def first_chunk_seconds(kokoro: Kokoro, text: str) -> tuple[float, float]:
    t0 = time.perf_counter()
    async for audio, sr in kokoro.create_stream(text, voice=VOICE, lang="en-gb"):
        return time.perf_counter() - t0, len(audio) / sr
    return 0.0, 0.0


rows = []
print(f"{'threads':>7} {'full reply':>11} {'audio':>7} {'RTF':>6} {'first chunk (stream)':>22}")
for threads in (2, 4, 6, 8, 10, 12):
    k = make_kokoro(threads)
    k.create(SHORT, voice=VOICE, lang="en-gb")  # warm-up
    runs = []
    for _ in range(2):
        t0 = time.perf_counter()
        samples, sr = k.create(TEXT, voice=VOICE, lang="en-gb")
        runs.append((time.perf_counter() - t0, len(samples) / sr))
    synth_s, audio_s = min(runs)
    first_s, first_audio_s = asyncio.run(first_chunk_seconds(k, TEXT))
    rows.append({"threads": threads, "synth_s": round(synth_s, 2), "audio_s": round(audio_s, 2),
                 "rtf": round(synth_s / audio_s, 2), "first_chunk_s": round(first_s, 2),
                 "first_chunk_audio_s": round(first_audio_s, 2)})
    print(f"{threads:7} {synth_s:10.2f}s {audio_s:6.2f}s {synth_s / audio_s:6.2f} "
          f"{first_s:12.2f}s ({first_audio_s:.1f}s of audio)")
    del k

best = min(rows, key=lambda r: r["rtf"])
print(f"\nBest: {best['threads']} threads, RTF {best['rtf']}, first audio after {best['first_chunk_s']}s")
print("Saved:", save_result("02b_kokoro_tuning", {"voice": VOICE, "rows": rows, "best": best}))
