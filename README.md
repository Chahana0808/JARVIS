# JARVIS

A local-only, voice-controlled desktop assistant for Windows. **Starting a new chat? Read `docs/START_HERE.md` first.** The original plan is
`JARVIS_Feasibility_and_Architecture.md` (history); the current state of everything is `docs/PROJECT_SUMMARY.md`.

## Run JARVIS

From the JARVIS folder (plug the laptop in: on battery it is about three times slower):

```powershell
.\.venv\Scripts\python.exe -m jarvis              # microphone + voice. Say "Hey Jarvis"
.\.venv\Scripts\python.exe -m jarvis --hud        # the same, with the animated JARVIS screen
.\.venv\Scripts\python.exe -m jarvis --type       # type commands instead of speaking
.\.venv\Scripts\python.exe -m jarvis --hud-demo   # preview the screen with made-up data (no microphone)
.\.venv\Scripts\python.exe -m jarvis --list-devices
.\.venv\Scripts\python.exe -m pytest -m "not slow"  # the quick tests (about 9,070, about a minute)
.\.venv\Scripts\python.exe -m pytest -m slow         # replays of your recorded voice and one keyboard test
```

Stop with Ctrl+C or "Hey Jarvis, goodbye". What works today (Phases 1 to 4, and Phase 6 on its branch awaiting a live test): open apps and
websites by name, searches ("search X on YouTube", in the Chrome profile you pick), time, date,
battery, arithmetic, trip times and Google Maps, weather (with "can I plan a trip?"), a news digest with deep dives
("tell me more about the second one"), the stock market with charts and a technical read, "stop" to cut him off,
what is open and which video is playing, closing apps (with a spoken yes), laptop status, Bluetooth, Wi-Fi, volume, brightness and locking (Phase 4), goodbyes, short conversation, and the animated JARVIS screen.
Phase 6 (branch `phase-6-screen-reading`): "what's on my screen" (he says what it is about and offers to explain a searched topic), and
WhatsApp: "analyse my WhatsApp" (unread by person and group), "read Sam's messages", "tell him I'll do it later" (typed unsent, sent only after
your spoken yes). The plan for what comes next is `docs/ROADMAP.md`. The live-test steps are in `docs/PHASE1_CHECKLIST.md`, `PHASE3_CHECKLIST.md`,
`PHASE4_CHECKLIST.md` and `PHASE6_CHECKLIST.md`. Things you can edit without touching code:

| File | What you can change |
|---|---|
| `config/persona.yaml` | Your nicknames, how often JARVIS uses your name, and every ready-made reply |
| `config/apps.yaml` | Nicknames for apps, and websites for "open ..." |
| `config/settings.yaml` | Wake sensitivity, listening timings, voice, models, home city, the screen (`hud:`), saying "stop" while he talks (`interrupt:`), words that help the speech model (`stt.prompt`) |
| `config/system.yaml` | Programs that "close everything" must never close, and how long to wait for an app to close |
| `config/briefings.yaml` | News topics and the order of the news digest, extra news feeds, your stock watchlist and the names you say for shares, how strict the "good day for a trip" rule is |

## Folder map

| Folder / file | What it is |
|---|---|
| `docs/START_HERE.md` | One page for a new chat: the situation, what to do first, which document holds what |
| `docs/PROJECT_SUMMARY.md` | The whole project in one place: phases, abilities, failures, decisions, rules, architecture |
| `docs/ROADMAP.md` | The plan: phases and status, your feedback and wishlist |
| `docs/JOURNAL.md` | The project diary: what was done and decided in every phase |
| `docs/architecture.html` | The architecture as colour diagrams (open in a browser) |
| `docs/UI_DESIGN_BRIEF.md` | How the JARVIS screen must look and move |
| `design/inspiration/` | Your UI inspiration images. Local only, not in git |
| `jarvis/` | The assistant itself. `jarvis/__init__.py` explains how a command flows through the files |
| `jarvis/hud/` | The animated JARVIS screen: a small local web server plus the page (`static/`) |
| `config/` | Settings you can edit (see above) |
| `tests/` | Automatic checks, including replays of your recorded voice |
| `models/` | Downloaded model files (Whisper, Kokoro, wake word). Not in git. `CHECKSUMS.txt` lists their hashes |
| `scripts/` | Phase 0 test and benchmark scripts (numbered in the order to run them) |
| `benchmarks/` | Test inputs, plus `results/` (JSON written by the scripts) and `voices/` (sample audio) |
| `config/` | Files you will edit: app nicknames, websites, persona (arrives in Phase 1) |
| `logs/` | Action log (arrives in Phase 1) |
| `.venv/` | The Python environment. Don't edit |
| `requirements-phase0.txt` | Exact package versions installed |

## Running a script

Use the project's own Python, from the JARVIS folder, so you never need to "activate" anything:

```powershell
cd C:\VSCodes\Soul_Projects\JARVIS
.\.venv\Scripts\python.exe scripts\01_check_environment.py
```

## Phase 0 scripts

| Script | What it tells you |
|---|---|
| `01_check_environment.py` | Packages, model files and audio devices are all in place |
| `02_voice_samples.py` | Makes sample WAVs of each British voice in `benchmarks/voices/` so you can pick one by ear |
| `02b_`, `02c_kokoro_*.py` | Why the voice was slow, and the fix (process priority + thread count) |
| `03_stt_speed.py` | How fast and accurate speech-to-text is |
| `04_wakeword_test.py` | Whether "Hey Jarvis", "Jarvis", "Hey J", "J" wake it, and the CPU cost |
| `05_llm_routing_bakeoff.py` | Can the local LLM turn 31 spoken commands into the right action? Add `--model name` to test another model |
| `06_ram_soak.py` | Does everything fit in memory at once? |
| `07_mic_test.py` | **You run this one**: tests your real microphone. `--label headset` or `--label laptop` |
| `08_record_commands.py` | **You run this one**: records 21 short clips (commands and wake words) per mic, saved for repeat testing |
| `09_stt_compare.py` | Picks the speech-recognition model on your recordings (`tiny.en`, `base.en`, `small.en`) |
| `10_wake_calibrate.py` | Picks the wake-word sensitivity on your recordings |

Results and decisions so far: `benchmarks/PHASE0_REPORT.md`.

If a script prints an error, copy the last few lines and send them to me.
