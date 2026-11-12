# Phase 0 report (final): measured on your laptop and your voice, 2026-11-12

Raw numbers are in `benchmarks/results/*.json`. Re-run any script with
`.\.venv\Scripts\python.exe scripts\<name>.py` (see `README.md`).

## Final decisions

| Topic | Decision |
|---|---|
| Voice | **Kokoro `bm_lewis`** (British male), chosen by you; 8 threads, high priority, warm-up at startup |
| Brain | `qwen3:4b-instruct-2507-q4_K_M` only (the old thinking-only 4B and the 8B were deleted; Ollama store 2.3 GB) |
| Speech-to-text | **Two-pass:** `base.en` first (0.7 s) so common commands act fast; `small.en` (2.4 s) re-checks risky or unclear commands. `tiny.en` (0.4 s) is reserved for the wake-word check below |
| Wake phrase | **"Hey Jarvis" at threshold 0.5** works now. Bare "Jarvis" gets a verification lane (tested in Phase 1). "J" / "Hey J" use a follow-up window and a hotkey |
| Audio | Level up the quiet headset in software; the laptop mic needs nothing |

## Wake word on your real voice (`10_wake_calibrate.py`)

Scores run 0 to 1; a clip "wakes" JARVIS at or above the threshold.

| Phrase | Headset (3 clips) | Laptop mic (3 clips) |
|---|---|---|
| "Hey Jarvis" | 1.00, 1.00, 0.99 | 0.53, 0.99, 1.00 |
| "Jarvis" alone | 0.82, 0.78, **0.18** | **0.00, 0.00, 0.34** |
| Must NOT wake (3 sentences) | 0.01, 0.00, 0.00 | **0.33** (the "Travis" sentence), 0.00, 0.00 |

- At threshold **0.5**: all 6 "Hey Jarvis" clips caught, 0 false alarms. The laptop's weakest clip (0.53) is close to the line, so expect an occasional miss there.
- "Jarvis" alone is unreliable: 2 of 3 on the headset, 0 of 3 on the laptop at 0.5. Lowering the threshold to catch it (about 0.15) lets the "Travis" sentence trigger on the laptop mic. Levelling up the audio did not help.
- Earlier results still hold: "Hey J" and "J" score about 0.00 on both mics.

**Plan for bare "Jarvis":** treat a score between about 0.15 and 0.5 as "maybe", run `tiny.en` on the last ~2 seconds, and wake only if the text is a known spelling ("Jarvis", "Jairus", "Jervis"). "Travis" is rejected. This costs a brief 0.4 s burst only on "maybe" moments. A custom-trained model is the fallback if this isn't good enough.

**Plan for "J" / "Hey J":** a follow-up window (about 8 s after any reply, no wake word needed, a leading "J" is ignored), plus a hotkey. A VAD-gated `tiny.en` lane that listens for "J"/"Hey J" in short utterances is an option to test later; custom training is the last resort.

## Speech-to-text on your real voice (`09_stt_compare.py`, 12 commands per mic)

| Model | Time per command | Headset errors | Laptop errors | Commands perfect (headset / laptop) |
|---|---|---|---|---|
| `tiny.en` + vocab hint | 0.4–0.5 s | 10.9% | 10.5% | 9/12, 9/12 |
| `base.en` | 0.7 s | 5.1% | 11.0% | 9/12, 9/12 |
| `small.en` | 2.4 s | **1.0%** | **7.3%** | 11/12, 10/12 |

The vocabulary hint (WhatsApp, LinkedIn...) helped `tiny.en` a lot on the headset (19.8% to 10.9%) but made no reliable difference for `base.en` or `small.en`, so we won't use it for those.

What actually went wrong:
- "five" heard as "5": harmless, counted as an error only by the scoring.
- **"Will it rain in Goa this weekend"** was misheard by every model, including `small.en` on the laptop ("Well, I will be joining Goa this weekend"). Weather questions need extra care: the router will also key on words like "weather", "rain" and "forecast", and we'll add place-name hints in Phase 3.
- **"Turn off all the open apps..." was heard as "Turn up all the open apps..."** by `tiny.en` and by `base.en` on the laptop mic. That's why risky commands get the `small.en` re-check and a spoken read-back before anything closes.
- Name variants like "Sathya Nadella" and "Joris" for "Jarvis" are handled by fuzzy matching.

## Other measurements

| Part | Result |
|---|---|
| Install | Venv 514 MB, no PyTorch, 57 packages |
| Voice speed | 0.42× real time (faster than real time) after raising priority and using 8 threads; 1.1–1.6× before, because Windows puts a background process on slow efficiency cores |
| Wake word cost | 9–15% of one core, always on (about 1% of the whole CPU) |
| LLM as command router | 31 of 31 correct, median 4.9 s: fallback behind a fast rule-based router |
| RAM, everything loaded | ~3.1 GB; lowest free 2.7 GB (baseline 6.1 GB); 5.5 GB free once the LLM unloads |
| Your microphones | Laptop 33.9 dB above noise, headset 26.3 dB but quiet (about -43 dBFS) |

## Time budget (estimates)

| Path | Time to first spoken word |
|---|---|
| Common command (open apps, battery, search) via `base.en` + rule router | about 2.3 s |
| Risky command (close all apps) with the `small.en` re-check | about 4.5 s, then the spoken read-back |
| Command needing the LLM | add roughly 2–5 s |

## Next: Phase 1 (voice loop + open apps)
`jarvis/` package with: wake word (Hey Jarvis, plus the Jarvis check), recording with end-of-speech detection, two-pass speech-to-text, a fast rule router with an LLM fallback, an app launcher (Start Menu apps, multi-app commands), a Lewis voice with cached phrases, nicknames from `config/persona.yaml`, and the audit log.
