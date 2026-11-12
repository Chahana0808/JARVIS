"""Step 5: can the local LLM turn a spoken command into the right action?

The model gets each command from benchmarks/routing_cases.json and must answer in a
fixed JSON shape. We score it against the expected answer and time it.

Compare another model later with:
    python scripts/05_llm_routing_bakeoff.py --model phi4-mini
"""
import argparse
import json
import statistics
import time

import ollama

from common import BENCH, LLM_MODEL, save_result, setup_console

setup_console()
parser = argparse.ArgumentParser()
parser.add_argument("--model", default=LLM_MODEL, help="Ollama model name to test")
args = parser.parse_args()

INTENTS = ["open_apps", "close_apps", "web_search", "briefing_news", "briefing_stocks",
           "briefing_weather", "system_battery", "system_bluetooth", "system_screensaver",
           "close_all", "portal_attendance", "time_date", "chat"]

# The model is FORCED to answer in this shape, which makes small models far more reliable.
SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": INTENTS},
        "apps": {"type": "array", "items": {"type": "string"}},
        "site": {"type": "string"},
        "query": {"type": "string"},
        "topic": {"type": "string"},
        "state": {"type": "string", "enum": ["on", "off", "none"]},
    },
    "required": ["intent", "apps", "site", "query", "topic", "state"],
}

SYSTEM = (
    "Turn a spoken command into JSON. Intents: open_apps (apps = app names), close_apps, "
    "web_search (site = google, youtube, linkedin, wikipedia or maps; query = the search text), "
    "briefing_news (topic), briefing_stocks, briefing_weather (topic = place if mentioned), "
    "system_battery, system_bluetooth (state on or off), system_screensaver, close_all "
    "(close every open app), portal_attendance, time_date, chat (anything conversational). "
    "Unused fields: empty string, empty list, or state none. Output JSON only."
)


def check(expect: dict, got: dict):
    """Return (intent_ok, everything_ok)."""
    intent_ok = got.get("intent") == expect["intent"]
    ok = intent_ok
    if "apps" in expect:
        ok &= {a.lower().strip() for a in got.get("apps", [])} == set(expect["apps"])
    if "site" in expect:
        ok &= got.get("site", "").lower() == expect["site"]
    if "query_contains" in expect:
        ok &= expect["query_contains"] in got.get("query", "").lower()
    if "topic_contains" in expect:
        ok &= expect["topic_contains"] in got.get("topic", "").lower()
    if "state" in expect:
        ok &= got.get("state") == expect["state"]
    return intent_ok, ok


cases = json.loads((BENCH / "routing_cases.json").read_text(encoding="utf-8"))
print(f"Model: {args.model}   Cases: {len(cases)}\n")

rows, latencies, prompt_toks, gen_toks = [], [], [], []
for i, case in enumerate(cases, start=1):
    t0 = time.perf_counter()
    try:
        r = ollama.chat(
            model=args.model,
            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": case["say"]}],
            format=SCHEMA,
            options={"temperature": 0, "num_ctx": 2048, "num_predict": 100},
            keep_alive="5m",
        )
        dt = time.perf_counter() - t0
        got = json.loads(r["message"]["content"])
        intent_ok, ok = check(case["expect"], got)
        prompt_toks.append(r.get("prompt_eval_count", 0))
        gen_toks.append(r.get("eval_count", 0))
    except Exception as exc:  # bad JSON, server hiccup, etc.
        dt = time.perf_counter() - t0
        got, intent_ok, ok = {"error": str(exc)[:80]}, False, False
    latencies.append(dt)
    rows.append({"say": case["say"], "expected": case["expect"], "got": got,
                 "intent_ok": intent_ok, "all_ok": ok, "seconds": round(dt, 2)})
    print(f"{'OK' if ok else ('~~' if intent_ok else 'XX')} {dt:5.1f}s  {case['say']}")
    if not ok:
        print(f"      expected {case['expect']}\n      got      {got}")

n = len(rows)
intent_acc = sum(r["intent_ok"] for r in rows) / n
full_acc = sum(r["all_ok"] for r in rows) / n
print("\n=== Summary ===")
print(f"Right intent        : {intent_acc:.0%}  ({sum(r['intent_ok'] for r in rows)}/{n})")
print(f"Intent AND details  : {full_acc:.0%}  ({sum(r['all_ok'] for r in rows)}/{n})")
print(f"Time per command    : median {statistics.median(latencies):.1f}s, mean {statistics.mean(latencies):.1f}s, "
      f"slowest {max(latencies):.1f}s")
if gen_toks:
    print(f"Tokens              : ~{statistics.mean(prompt_toks):.0f} in, ~{statistics.mean(gen_toks):.0f} out per command")
print("Saved:", save_result(f"05_routing_{args.model.replace(':', '_').replace('/', '_')}", {
    "model": args.model, "intent_accuracy": round(intent_acc, 3), "full_accuracy": round(full_acc, 3),
    "median_s": round(statistics.median(latencies), 2), "rows": rows}))
