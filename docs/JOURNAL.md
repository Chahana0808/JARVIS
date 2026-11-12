# JARVIS project journal

A running record of what was done, decided and learned, newest phase last. The full
design is in `JARVIS_Feasibility_and_Architecture.md`; measured numbers are in
`benchmarks/PHASE0_REPORT.md`. This file is updated at the end of every work session.

---

## Decisions log (quick reference)

| # | Decision | Why |
|---|---|---|
| 1 | **Local-only, $0 running cost.** Brain is a local Ollama model | C's choice (2026-11-11) |
| 2 | **"Skills first, LLM second."** Known commands go through a fast rule router; the LLM is the fallback and the conversationalist | A 4B model on a 15 W CPU is slow (about 5 s) and can't be trusted with numbers |
| 3 | Brain: `qwen3:4b-instruct-2507-q4_K_M` | 31/31 on the routing test; the plain `qwen3:4b` tag is a thinking-only build that leaks its reasoning into replies |
| 4 | Voice: Kokoro `bm_lewis`, 8 threads, high process priority | C picked Lewis by ear; priority fix makes it 2.4× faster than real time |
| 5 | Speech-to-text: two passes, `base.en` first, `small.en` re-check for risky or unclear commands | `base.en` 0.7 s vs `small.en` 2.4 s; small models heard "Turn up" for "Turn off" |
| 6 | Wake word: "Hey Jarvis" at threshold 0.5; bare "Jarvis" via a verification lane; "J" via follow-up window | Measured on C's real voice, both microphones |
| 7 | Permission tiers 0/1/2 + audit log; risky actions are read back and need a spoken yes | Safety; small models mishear |
| 8 | Passwords live in Windows Credential Manager, never in chat, files or the LLM | Echo kept them in plain JSON |
| 9 | Our own code, not a copy of Echo | Echo's licence allows study only |
| 10 | UI: animated film-style JARVIS HUD (see `docs/UI_DESIGN_BRIEF.md`), local web page, no Electron | C's request; RAM budget |
| 11 | Git: `main` = last finished phase; one branch per phase; private GitHub repo | Roll-back safety; C's request |

---

## 2026-11-11 — Feasibility and planning

**Asked:** can an Iron-Man-style JARVIS be built for this laptop, with what stack?

**Done**
- Read the source of "Echo", a friend's assistant (zip in the project folder; only the source was extracted, to a temp folder). It proves the loop works: Whisper → keyword parser → Ollama → Piper voice → Playwright login to the GSFC portal → attendance. It has no marks, leave or memory code.
- Found that the zip contains `data/browser/session.json` with 26 live login cookies (Google, YouTube, the portal). Listed key names and domains only, never values; did not extract it. C was told to warn the friend. The zip is excluded from git.
- Analysed the laptop: Core 7 150U (10 cores, no NPU), 16 GB soldered RAM with about 5 GB free at idle, Intel integrated graphics, 700+ GB free disk.
- Wrote plan v1 (cloud brain), then reviewed C's earlier-chat PDF and adopted from it: no-OTP portal login, the audit log, `ms-settings:` shortcuts, the persona prompt.
- **C chose local-only**, so the plan became v2: skills-first design, local model, free data sources.
- Measured the already-installed `qwen3:4b`: 11.7 tokens/s on CPU, 2.9 GB RAM, but it is the thinking-only build and unusable for speech.

**C's answers:** English only; headset and laptop mic both used; same GSFC portal, no OTP, no CAPTCHA; Python about 5/10; call her "C" with occasional playful names; wake phrases "Hey Jarvis", "Jarvis", "J"; priorities = open apps → searches → visual briefings → system control → portal.

---

## 2026-11-12 — Phase 0: setup and benchmarks (complete)

**Downloads (all free, approved by C, hash- or size-checked; hashes in `models/CHECKSUMS.txt`)**
- Ollama `qwen3:4b-instruct-2507-q4_K_M` (2.5 GB). The first pull failed with "unexpected EOF" when the Ollama app restarted; the retry resumed and finished.
- Whisper `small.en` (461 MB), later also `base.en` (138 MB) and `tiny.en` (72 MB).
- Kokoro v1.0 int8 voice model (88 MB) + voices file (27 MB).
- openWakeWord `hey_jarvis` + helper models (about 5 MB).
- Deleted at C's request: Ollama `qwen3:4b` and `qwen3:8b` (not needed).

**Environment:** Python 3.12 venv, 57 packages, 514 MB, no PyTorch (`requirements-phase0.txt`). `git init` on branch `main`.

**Benchmark scripts** (`scripts/01`–`10`) and what they found
- Voice: slower than real time at first (RTF 1.1–1.6). Cause: Windows parks a background Python process on slow efficiency cores. Fix: high process priority + 8 threads → RTF 0.42.
- Speech-to-text: `small.en` took 2.4–5.7 s per command (Whisper always processes a 30-second window). `base.en` 0.7 s, `tiny.en` 0.4 s.
- LLM as router: 31/31 commands correct, median 4.9 s → kept as fallback only.
- RAM: everything loaded uses about 3.1 GB; free RAM never fell below 2.7 GB; 5.5 GB free once the LLM unloads.
- Wake word cost: about 1% of total CPU while listening.

**C's real voice** (`07_mic_test`, `08_record_commands`: 21 clips per mic, kept locally, not in git)
- "Hey Jarvis": 6/6 clips caught at threshold 0.5, no false alarms (weakest 0.53 on the laptop mic).
- "Jarvis" alone: unreliable (headset 0.82/0.78/0.18; laptop 0.00/0.00/0.34). Lowering the threshold lets a sentence containing "Travis" trigger (0.33).
- "Hey J" / "J": about 0.00 everywhere; Whisper hears "Hey G".
- Whisper word errors (headset / laptop): `tiny.en` 10.9% / 10.5%, `base.en` 5.1% / 11.0%, `small.en` 1.0% / 7.3%.
- "Will it rain in Goa this weekend" was misheard by every model; "Turn off" was heard as "Turn up" by the smaller models on the laptop mic.
- Headset is quiet (about -43 dBFS) but clean; it is levelled up in software.

**Mistakes and fixes worth remembering**
- Running scripts with Python's `-I` flag hides our own `common.py`; run them without it.
- Saving results failed on NumPy number types; `save_result` now converts them.
- The first RAM test started with the LLM still loaded, giving a wrong baseline; the script now unloads it first.

**Other things settled**
- C picked the voice `bm_lewis` from four British male samples.
- "Open WhatsApp, LinkedIn and Spotify": all three are installed desktop apps (179 launchable apps found).
- C supplied three UI inspiration images and asked for an animated JARVIS-style HUD → `docs/UI_DESIGN_BRIEF.md`.
- Private GitHub repo connected: `https://github.com/Chahana0808/JARVIS.git`.

**Still open**
- Does the college allow automated access to C's own portal account? (C to check; matters in Phase 5.)
- What "turn on screen saver" should mean: a real screen saver, lock, or display off (Phase 4).
- Default UI theme: blue "Arc" or "Neon Violet" (Phase 3).

---

## Phase 1: voice loop + open apps (started 2026-11-12)

Goal: say "Hey Jarvis", give a command such as "Open WhatsApp, LinkedIn and Spotify",
and hear Lewis confirm. Entries are added below as the work lands.
