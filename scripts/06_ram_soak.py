"""Step 6: does everything fit in memory at once?

Loads the parts of JARVIS one by one (wake word, Whisper, Kokoro, the LLM), then
simulates one full turn. At each stage it records how much RAM the whole system
still has free. Close this after reading: it temporarily uses about 4 GB.
"""
import threading
import time

import ollama
import psutil

from common import (LLM_MODEL, TEST_COMMANDS, free_ram_gb, kokoro_say, load_kokoro,
                    load_wake_model, load_whisper, save_result, set_priority, setup_console,
                    to_16k, transcribe)

setup_console()
stages = []


def mark(label: str):
    swap = psutil.swap_memory().used / 1024**3
    stages.append({"stage": label, "free_ram_gb": round(free_ram_gb(), 2), "swap_used_gb": round(swap, 2)})
    print(f"{label:38} free RAM {free_ram_gb():5.2f} GB   swap used {swap:4.2f} GB")


class Sampler(threading.Thread):
    """Watches free RAM every 0.3 s and remembers the lowest value."""

    def __init__(self):
        super().__init__(daemon=True)
        self.lowest = free_ram_gb()
        self.stop_flag = threading.Event()

    def run(self):
        while not self.stop_flag.is_set():
            self.lowest = min(self.lowest, free_ram_gb())
            time.sleep(0.3)


# A clean baseline needs the LLM out of memory first (an earlier test may have left it loaded).
ollama.generate(model=LLM_MODEL, prompt="", keep_alive=0)
time.sleep(4)
mark("start (nothing of JARVIS loaded)")
wake = load_wake_model()
mark("+ wake word model")
whisper = load_whisper(cpu_threads=4)
mark("+ Whisper small.en")
kokoro = load_kokoro()
mark("+ Kokoro voice")

ollama.chat(model=LLM_MODEL, messages=[{"role": "user", "content": "hi"}],
            options={"num_predict": 1, "num_ctx": 2048}, keep_alive="2m")
mark("+ LLM loaded (idle)")

# One full turn: hear a command -> transcribe -> think -> speak.
set_priority("high")  # keep the work on the fast CPU cores (see 02c_kokoro_priority.py)
sampler = Sampler()
sampler.start()
text = TEST_COMMANDS[0]
samples, sr = kokoro_say(kokoro, text, "bm_george")
t0 = time.perf_counter()
heard = transcribe(whisper, to_16k(samples, sr))
stt_s = time.perf_counter() - t0
t0 = time.perf_counter()
reply = ollama.chat(
    model=LLM_MODEL,
    messages=[{"role": "system", "content": "You are JARVIS, a witty British assistant. Answer in ONE short sentence of under 15 words."},
              {"role": "user", "content": "Good morning Jarvis. Give me a witty one-line greeting."}],
    options={"num_predict": 40, "num_ctx": 2048, "temperature": 0.3},
    keep_alive="2m",
)["message"]["content"]
llm_s = time.perf_counter() - t0
t0 = time.perf_counter()
kokoro_say(kokoro, reply, "bm_george")
tts_s = time.perf_counter() - t0
sampler.stop_flag.set()
sampler.join()
mark("after one full turn")
print(f"\nOne turn: hear {stt_s:.1f}s + think {llm_s:.1f}s + speak-synthesis {tts_s:.1f}s")
print(f"Heard: {heard!r}\nReply: {reply!r}")
print(f"LOWEST free RAM during the turn: {sampler.lowest:.2f} GB")

# What happens when the LLM is unloaded while idle (the plan for saving RAM)?
ollama.chat(model=LLM_MODEL, messages=[{"role": "user", "content": "hi"}], keep_alive=0,
            options={"num_predict": 1})
time.sleep(3)
mark("LLM unloaded (idle between commands)")

print("Saved:", save_result("06_ram_soak", {"stages": stages, "lowest_free_ram_gb_during_turn": round(sampler.lowest, 2),
                                           "turn_seconds": {"stt": round(stt_s, 2), "llm": round(llm_s, 2),
                                                            "tts": round(tts_s, 2)}}))
