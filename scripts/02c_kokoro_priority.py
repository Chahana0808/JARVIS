"""Step 2c: does process priority + thread count make Kokoro faster? (Yes, a lot.)

Runs the same sentence several times per setting, so you can see how stable each
setting is. RTF below 1.0 means faster than real time.
"""
import time

import onnxruntime as rt
import psutil

from common import KOKORO_MODEL, KOKORO_VOICES, save_result, set_priority, setup_console

setup_console()
from kokoro_onnx import Kokoro  # noqa: E402

TEXT = "Technically you could skip it. You would land at seventy four point one percent, a shade under the line."


def make(threads: int) -> Kokoro:
    opts = rt.SessionOptions()
    opts.intra_op_num_threads = threads
    opts.inter_op_num_threads = 1
    session = rt.InferenceSession(str(KOKORO_MODEL), sess_options=opts, providers=["CPUExecutionProvider"])
    return Kokoro.from_session(session, str(KOKORO_VOICES))


rows = []
for prio in ("normal", "above", "high"):
    set_priority(prio)
    for threads in (4, 6, 8):
        k = make(threads)
        k.create("Warm up.", voice="bm_george", lang="en-gb")
        rtfs = []
        for _ in range(5):
            t0 = time.perf_counter()
            samples, sr = k.create(TEXT, voice="bm_george", lang="en-gb")
            rtfs.append((time.perf_counter() - t0) / (len(samples) / sr))
        median = sorted(rtfs)[len(rtfs) // 2]
        rows.append({"priority": prio, "threads": threads, "rtf_runs": [round(r, 2) for r in rtfs],
                     "median_rtf": round(median, 2)})
        print(f"{prio:7} priority, {threads} threads: " + " ".join(f"{r:.2f}" for r in rtfs) + f"   median {median:.2f}")
        del k
set_priority("normal")
best = min(rows, key=lambda r: r["median_rtf"])
print(f"\nBest: {best['priority']} priority, {best['threads']} threads, median RTF {best['median_rtf']}")
save_result("02c_kokoro_priority", {"rows": rows, "best": best, "cpu_logical": psutil.cpu_count()})
