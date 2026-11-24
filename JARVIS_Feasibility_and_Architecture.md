# JARVIS — Plan v3 (local-only, $0 running cost, your priorities)

> **History.** This is the original plan from 2026-11-12. Much has changed since; the current state is in `docs/PROJECT_SUMMARY.md` (start with `docs/START_HERE.md`).

Revised 2026-11-12. This version folds in your answers about wake words, nicknames, Python level, the portal, and your four priority groups, plus a read-only check of what's installed on your laptop.

Numbers marked **(est.)** are estimates. Numbers marked **(measured)** come from tests I ran on your machine.

---

## 0. Decisions and preferences

| Topic | Your answer |
|---|---|
| Brain | **Local only** (no paid API) |
| Language | English only |
| Audio | Headset *and* laptop mic/speakers, depending on the day |
| Python level | About 5/10, so code is clear, commented and split into small files, with the things you'll want to edit (app names, nicknames, websites, news topics) in plain config files, not in code |
| Wake phrases | "Hey Jarvis", "Jarvis", and "J" (see §5 for what's realistic) |
| What JARVIS calls you | "C", plus playful ones: "Girl", "Beautiful", "Pretty Lady" |
| Voice | Kokoro `bm_lewis` (British male), chosen by ear |
| Portal | Same GSFC portal. No OTP, no CAPTCHA, login is just ID + password |
| Portal automation policy | **Unknown** whether your college allows it (see §9) |
| Priorities | 1) open apps; 2) search on Chrome/YouTube/LinkedIn; 3) visual briefings: news, stocks, weather; 4) system control (Bluetooth, screen saver, battery, close everything) |

---

## 1. Verdict

**Yes, buildable, and all four of your priority groups are achievable locally.** Opening apps, searching sites and system control are mostly Windows commands, so they don't need a smart model at all. The briefings (news, stocks, weather) work well because numbers come from free data sources and the screen does the explaining. What a local 4B model can't do is deep analysis, so JARVIS's briefings will be clear and visual rather than analyst-level.

The design principle is **"skills first, LLM second"**: known commands run through a fast, rule-based router with no LLM; the LLM handles small talk, ambiguous phrases and short summaries.

---

## 2. Echo, in brief

Echo (your friend's project) proves the core loop works: wake/listen → Whisper → router → Playwright portal login → Piper voice → Electron UI. It has attendance but no marks, leave or memory, and its parser, wake-word method, plaintext credentials, CUDA-heavy install and per-reply TTS process are weaker than what we'll build. Its licence allows study and personal modification but not republishing, so we write our own code.

**Heads-up about the zip:** `data/browser/session.json` contains 26 live cookies (Google, YouTube, the college portal). I listed key names and domains only, never values, and did not extract it. Tell your friend to sign out of those sessions, and don't pass the zip on.

---

## 3. Your hardware and measured results

| Component | Spec | Meaning |
|---|---|---|
| CPU | Core 7 150U, 10 cores, 15 W class, no NPU | Fine for voice in bursts; throttles if loaded for long |
| RAM | 16 GB soldered; ~4.7–6 GB free at idle | The constraint |
| GPU | Intel integrated | No CUDA |
| Disk | ~708 GB free | Plenty |
| Installed | Python 3.12.4, Node 22, Git, FFmpeg, winget, Ollama 0.40.13, Chrome | Ready to start |

**Local model test (measured):** `qwen3:4b-instruct-2507-q4_K_M` runs at ~11.7 tokens/s on CPU, 2.9 GB RAM when loaded, answers directly in persona (your old `qwen3:4b` is a thinking-only build and unusable for speech). Weaknesses seen: replies run 30–45 tokens, and it ignored the 75% rule in an attendance question. So numbers come from code, and the LLM adds flavour only, with a hard length cap.

**RAM budget (est.):** LLM 2.9 GB (loaded only when needed) + Whisper small ~0.6–1.0 GB + Kokoro ~0.2–0.4 GB + wake word/Python ~0.4 GB ≈ 4.5–5.5 GB vs ~5 GB free: tight. Mitigations: load the LLM on demand and unload when idle (measured: frees 2.9 GB); most commands never touch it; Chrome-based UI instead of Electron; trim startup apps.

---

## 4. Architecture: skills first, LLM second

```
 mic ─► wake word ─► VAD ─► Whisper (local) ─► text
                                                │
                                 ┌──────────────▼───────────────┐
                                 │ 1. Fast router (no LLM)      │──► skill
                                 │    fuzzy match + patterns    │
                                 ├──────────────────────────────┤
                                 │ 2. LLM routing (JSON-schema) │──► skill
                                 │    only if router unsure     │
                                 ├──────────────────────────────┤
                                 │ 3. LLM chat + persona        │──► reply
                                 └──────────────────────────────┘
                                                │
         Permission gate + audit log ◄──────────┤
         Skills: apps · web search · briefings · system · portal
                                                │
      reply text ─► Kokoro TTS ─► speakers      └─► dashboard (local web page
      (cached audio for fixed phrases)              in a Chrome app window)
```

### Permission tiers and audit log

| Tier | Examples | Rule |
|---|---|---|
| 0 read-only | time, battery, search, news, weather, attendance | Just do it |
| 1 reversible | open apps, volume, Bluetooth toggle, screen saver | Do it, log it, confirm "done" after checking the result |
| 2 outward or hard to undo | **close all apps**, submit leave, delete files, send messages | Read the details back and wait for a spoken "yes" |
| Never | banking, payments, trading, CAPTCHA/OTP bypass | Hand over to you |

Every action goes into an audit log. Web-page text is data, never instructions.

### Audio modes

Headset: full duplex, so you can interrupt with "Jarvis, stop". Laptop speakers: half-duplex (JARVIS stops listening while it speaks, so it doesn't hear itself); interrupting is unreliable.

---

## 5. Wake words and how JARVIS addresses you

### Wake phrases: what's realistic

| Phrase | Reality |
|---|---|
| **"Hey Jarvis"** | A pretrained model exists and is downloaded. **Your real voice: caught 6 of 6 clips at threshold 0.5** (weakest 0.53 on the laptop mic), no false alarms |
| **"Jarvis"** | **Phase 0 test with 5 synthetic voices: woke 4 of 5** (scores 0.92–1.00; one voice 0.22). **Your real voice: unreliable** (headset 0.82 / 0.78 / 0.18; laptop 0.00 / 0.00 / 0.34). Plan: a verification lane (low threshold plus a quick `tiny.en` check that the word really is "Jarvis", which rejects "Travis"), tested in Phase 1; custom training only if that fails |
| **"J"** | **Phase 0 test: "Hey J" and "J" never woke the stock model (0 of 5 voices, scores 0.00–0.11).** A single short sound is a poor wake word: it either almost never triggers or triggers on "jay/say/day/hey". I'd offer three safer options instead: **(a) "Hey J"** as a custom-trained wake word (two syllables; openWakeWord provides a free training recipe using synthetic voices, which I'd run in Phase 1 and verify); **(b) a follow-up window**: for ~8 seconds after JARVIS speaks, you can just talk or start with "J" and no wake word is needed; **(c) a hotkey** (e.g. Ctrl+Space) to talk without a wake word |

### Names and tone

- Default address: **"C"**. Playful alternatives ("Girl", "Beautiful", "Pretty Lady") are used *occasionally* (about 1 in 4 replies, adjustable in `config/persona.yaml`), not every sentence.
- Confirmations for risky actions (Tier 2) use plain "C" so there's no ambiguity.
- A **guest mode** ("Jarvis, guest mode") drops the pet names when other people are around.
- The wit also lives in hand-written reply lines, not only the LLM.

Persona prompt (edited from your earlier-chat PDF, with few-shot examples added for the 4B model):

```
You are J.A.R.V.I.S., {user_name}'s personal AI. Calm, composed, impeccably polite,
with dry British wit. Understate; never gush. Light sarcasm is welcome, delivered
with extreme politeness, never cruelty. Be loyal and proactive: offer one concise
suggestion when useful. Speak in at most two short sentences, since everything is
read aloud: no markdown, lists, emojis or URLs. Report results first.
For any irreversible action, state what you will do and wait for a spoken "yes".
If something is unwise, say so once, plainly, then defer unless it risks harm.
```

---

## 6. Stack (all free) and downloads

| Layer | Pick |
|---|---|
| Language | Python 3.12 in a project venv |
| Wake word | openWakeWord (`hey_jarvis` downloaded) |
| VAD | Silero VAD, ONNX build |
| Speech-to-text | faster-whisper `small.en` int8 |
| Brain | Ollama + `qwen3:4b-instruct-2507-q4_K_M` |
| Voice | Kokoro-82M ONNX, British male voice (`bm_george` / `bm_lewis`, you pick by ear) |
| Router | `rapidfuzz` + patterns |
| Apps | `Get-StartApps` registry + `shell:AppsFolder\<id>` launcher |
| Web search | Your normal Chrome, opened at site-specific search URLs |
| Dashboard UI | Local web page (HTML/CSS/JS, small chart code) served by Python, shown in a Chrome `--app` window; no Electron |
| News | RSS feeds (BBC, The Verge, TechCrunch, Times of India, The Hindu, etc.; topics in config) |
| Stocks | `yfinance` (NSE/BSE indices + your watchlist); unofficial, so it can break |
| Weather | Open-Meteo (free, no key, multi-day forecast) |
| System control | `psutil` (battery), Windows radio API (Bluetooth), `pycaw` (volume), `pywinauto`, PowerShell |
| Memory | SQLite + FTS5 |
| Secrets | `keyring` → Windows Credential Manager |
| Portal | Playwright using your installed Chrome |

**Downloaded and verified (2026-11-12):**

| What | Size | Check |
|---|---|---|
| Whisper `small.en` | 484 MB | SHA-256 matches Hugging Face |
| Kokoro v1.0 int8 + voices | 88 MB + 27 MB | Sizes match GitHub release |
| openWakeWord (`hey_jarvis`, embedding, melspectrogram, silero VAD) | ~5 MB | Sizes match GitHub release |
| `qwen3:4b-instruct-2507-q4_K_M` | 2.5 GB | Pulled by Ollama (self-verified); tested |

Hashes are recorded in `models\CHECKSUMS.txt`. **Not yet installed:** the Python packages (~1 GB, no PyTorch).

---

## 7. What each of your commands will do

### A. Open apps (priority 1)

I checked your laptop: **WhatsApp, Spotify and LinkedIn are installed as desktop apps**, along with Chrome, Edge, Telegram, Zoom, Word, Excel, WPS and 179 launchable apps in total. A single launcher handles all of them by name.

- "Open WhatsApp, LinkedIn and Spotify" → split into three requests, fuzzy-match each name to an installed app, launch all three, reply "All three are open, C."
- Short names and nicknames ("wa", "insta", "music") go in `config/apps.yaml`, which you can edit.
- "Close Spotify" works the same way.

### B. Search (priority 2)

Searches open in **your normal Chrome profile**, so you're already logged in to LinkedIn and others. No separate browser is needed.

- "Search 'How to make a birthday card' on YouTube" → opens the YouTube results page and says "Searching YouTube for how to make a birthday card."
- "Open LinkedIn and search *name*" → opens LinkedIn's people search for that name in Chrome.
- Google, Wikipedia, Maps, GitHub, Amazon and others are one-line additions in `config/sites.yaml`.
- Caveat: speech-to-text can misspell unusual names, so JARVIS reads back what it searched for and the dashboard shows it.

### C. Visual briefings (priority 3)

JARVIS speaks two short sentences and puts the details on a **dashboard** with big numbers, colour coding, icons and mini charts, so you don't have to read paragraphs.

| Command | Screen | Voice |
|---|---|---|
| "Latest news on technology" | Headline cards with source, time and link | Top two headlines |
| "What's happening in the stock market?" | Nifty and Sensex tiles with change and a sparkline, plus your watchlist, green/red | "Nifty is up 0.4%, Sensex up 0.3%." |
| "Weather for the next 5 days, can I plan a trip?" | Five day cards: icon, high/low, rain chance, wind, and a **good / okay / avoid** verdict per day | "Thursday and Friday look best, C." |

- Numbers (prices, temperatures, rain chances) come from the data sources and code, never from the LLM, so they're trustworthy.
- Trip verdicts use simple rules (rain chance, heat, wind). JARVIS asks "Where to?" if you don't say.
- Limits: news is headlines and short blurbs, not deep analysis; stock data from `yfinance` is unofficial and can occasionally fail, in which case JARVIS says so instead of guessing.

### D. System control (priority 4)

| Command | How | Notes |
|---|---|---|
| "What's the battery percentage?" | Windows battery info | Instant. It read 63% today |
| "Turn off Bluetooth" | Windows radio API | Verified in Phase 4 on your Windows build; JARVIS re-reads the state before saying "done" |
| "Turn on screen saver" | Start the saver | **You have no screen saver configured**, so I need to know what you mean (see below) |
| "Turn off all open apps and end all tasks" | Tier 2 | See below |

**Close-everything safeguards:** JARVIS lists what it's about to close, waits for your spoken "yes", asks apps to close politely first so they can offer to save, and only force-closes after a second confirmation. A **protected list** is never touched: JARVIS itself, **Claude (you're using it right now)**, File Explorer, and Windows system processes. I also saw a window-owning process called `cua-driver` that I can't identify, so it's protected by default until you say otherwise. "End all tasks" means your visible apps, not background Windows services.

---

## 8. Latency (measured in Phase 0; full detail in `benchmarks/PHASE0_REPORT.md`)

The bottleneck is **speech-to-text, not the LLM**:

| Step | Measured |
|---|---|
| Wake word | 9–15% of one core, always on |
| Whisper | `small.en` 2.9–5.7 s per short command (fixed 30-second window); **`base.en` 0.69 s, `tiny.en` 0.35 s** (clean synthetic speech; accuracy on your voice still to be tested) |
| LLM routing (fallback only) | 31/31 correct, median 4.9 s; a compact output format should roughly halve it |
| Kokoro voice | 0.42× real time with high priority + 8 threads (a Windows efficiency-core issue made it slower than real time before the fix); needs a warm-up at startup |
| RAM | ~3.1 GB for everything; lowest free 2.7 GB; 5.5 GB free once the LLM unloads |

**Battery warning (found in Phase 1):** these speeds are with the laptop plugged in. On battery the CPU is throttled and `base.en` takes about 2.5 s, `tiny.en` 1.3 s.

With `base.en`, a router-handled command should take about **2.3 s** (0.5 s wait + 0.7 s speech-to-text + ~1 s first spoken sentence; estimate). Which model is accurate enough on your voice is decided by `08_record_commands.py` + `09_stt_compare.py`. An instant cached acknowledgement ("On it, C.") masks the remaining wait.

---

## 9. Portal (your fifth priority)

- Login is plain ID + password with no OTP or CAPTCHA, so scripted login is straightforward.
- You enter your password **once, locally**, in a setup script that stores it in Windows Credential Manager. It never goes through chat or the LLM.
- Reading attendance/marks is Tier 0. **Applying for leave is Tier 2** (reads back dates and reason, waits for "yes"), and starts in dry-run mode (fills the form, doesn't submit).
- **Unresolved: whether your college allows automated access.** I can't judge that. Lower-risk habits: your own account only, reuse the saved login instead of logging in repeatedly, no rapid polling, read-only first. If you can, check the portal's terms or ask the IT office. This doesn't block building, but you should know the question is open.

---

## 10. Roadmap (reordered to your priorities)

| Phase | Time (est.) | Deliverable | You do |
|---|---|---|---|
| **0. Setup + benchmark** | 1–2 days | Venv and packages, mic tests (headset and speakers), wake word, Whisper, Kokoro, RAM test, LLM bake-off on ~30 commands, results report | ~30 min at the laptop; pick the voice by ear |
| **1. Voice loop + open apps** | ~1 week | "Hey Jarvis" → listens → opens one or several apps → British voice reply. Audit log and nicknames from day one. Tests "Jarvis" alone; trains "Hey J" if needed | Talk to it; report what felt slow or wrong |
| **2. Search commands** | ~1 week | YouTube, Google, LinkedIn and other site searches in your Chrome | Add the sites you use |
| **3. Visual briefings** | ~1–2 weeks | Dashboard: news, stocks, 5-day weather with trip verdicts | Pick your city, watchlist, news topics |
| **4. System control** | ~1 week | Battery, Bluetooth, screen saver, close-all with the Tier-2 safeguards | Decide the screen-saver meaning; test close-all carefully |
| **5. Portal** | ~1–2 weeks | Login, attendance, marks, leave (dry-run first) | Walkthrough; password entered locally |
| **6. Polish + proactive** | ongoing | Morning brief, memory, orb HUD, auto-start, speaker verification | Your call |

Tier gating and the audit log are built in Phase 1 (logging) and enforced from Phase 4. If the daily portal login is your biggest annoyance, the simple "log me into the portal" command can move up to right after Phase 2. Say so and I'll reorder.

**Working rules:** I write and test code in this folder (automated tests use mocked audio); you do the voice testing, since I can't hear your microphone. Each phase ends with a demo and a checklist before the next starts. Nothing is installed, downloaded or changed in Windows settings without your yes. I'd like to `git init` this folder so any change can be rolled back; tell me if you'd rather not.

---

## 11. Still open

1. **Phase 0 findings (2026-11-12), see `benchmarks/PHASE0_REPORT.md`:** packages installed (514 MB); wake word, voice, LLM routing and RAM all work; speech-to-text was too slow with `small.en` (~3–5 s), so `base.en` (0.7 s) or `tiny.en` (0.35 s) will be used; both are downloaded and hash-checked. **Your recordings are done and Phase 0 is complete:** speech-to-text will be two-pass (`base.en` first for speed, `small.en` re-check for risky or unclear commands, e.g. `tiny.en` and `base.en` heard "Turn up" for "Turn off"); the wake word is "Hey Jarvis" at threshold 0.5.
   Voice chosen: `bm_lewis`. Mic test (`07_mic_test.py`) done: "Hey Jarvis" works on both mics; bare "Jarvis" scored 0.16 on the laptop mic; "Hey J" and "J" don't work with the stock model (see the Phase 0 report).
2. **"Turn on screen saver":** do you mean (a) a real screen saver, (b) lock the screen, or (c) turn the display off? None is configured today.
3. **Later, in Phase 3:** your city, stock watchlist, and news topics.
4. **Later, in Phase 5:** the portal walkthrough, and whether you've checked the college's policy.
