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
| 4 | Voice: Kokoro `bm_lewis`, 8 threads, high process priority | C picked Lewis by ear; priority fix makes it 2.4Ã— faster than real time |
| 5 | Speech-to-text: two passes, `base.en` first, `small.en` re-check for risky or unclear commands | `base.en` 0.7 s vs `small.en` 2.4 s; small models heard "Turn up" for "Turn off" |
| 6 | Wake word: "Hey Jarvis" at threshold 0.5; bare "Jarvis" via a verification lane; "J" via follow-up window | Measured on C's real voice, both microphones |
| 7 | Permission tiers 0/1/2 + audit log; risky actions are read back and need a spoken yes | Safety; small models mishear |
| 8 | Passwords live in Windows Credential Manager, never in chat, files or the LLM | Echo kept them in plain JSON |
| 9 | Our own code, not a copy of Echo | Echo's licence allows study only |
| 10 | UI: animated film-style JARVIS HUD (see `docs/UI_DESIGN_BRIEF.md`), local web page, no Electron | C's request; RAM budget |
| 11 | Git: `main` = last finished phase; one branch per phase; private GitHub repo | Roll-back safety; C's request |
| 12 | Briefings use free, keyless sources: Open-Meteo (weather), Google News RSS (headlines), Yahoo's public chart feed (prices). Only a place name, a topic or a share symbol leaves the laptop | $0 running cost; no accounts or keys; nothing personal is sent |
| 13 | The JARVIS screen is a page served on `127.0.0.1` only and shown in a Chrome `--app` window with its own throw-away profile (`data/hud-profile`, git-ignored). Live updates over Server-Sent Events, standard library only | No new packages, no Electron, never touches her own Chrome profiles |
| 14 | Phase 5 (college portal) is set aside as future scope; nothing installed or stored for it (2026-11-14) | C's call |
| 15 | "What's on my screen" means *interpret* (two sentences from the local model), not read the words aloud; only "word for word" reads text (2026-11-24) | Her first live test: raw reading sounded like noise |
| 16 | Anything private (screen text, chats) is understood by the **local model only**. The hybrid local/cloud brain was evaluated and she said "not now" (2026-11-24) | Privacy first; her choice |
| 17 | WhatsApp is done like a person does it: look (text reader + badge digits by shape), click, type. Nothing is sent without a clear spoken yes; every click and key re-checks that WhatsApp has the keyboard (2026-11-24) | Outward action; an unguarded probe once typed into her Chrome |
| 18 | Her contacts' names and messages from pasted logs never go into the repo, tests, docs or memory (2026-11-24) | Privacy; one real name was caught by the pre-commit audit |

---

## 2026-11-11 â€” Feasibility and planning

**Asked:** can an Iron-Man-style JARVIS be built for this laptop, with what stack?

**Done**
- Read the source of "Echo", a friend's assistant (zip in the project folder; only the source was extracted, to a temp folder). It proves the loop works: Whisper â†’ keyword parser â†’ Ollama â†’ Piper voice â†’ Playwright login to the GSFC portal â†’ attendance. It has no marks, leave or memory code.
- Found that the zip contains `data/browser/session.json` with 26 live login cookies (Google, YouTube, the portal). Listed key names and domains only, never values; did not extract it. C was told to warn the friend. The zip is excluded from git.
- Analysed the laptop: Core 7 150U (10 cores, no NPU), 16 GB soldered RAM with about 5 GB free at idle, Intel integrated graphics, 700+ GB free disk.
- Wrote plan v1 (cloud brain), then reviewed C's earlier-chat PDF and adopted from it: no-OTP portal login, the audit log, `ms-settings:` shortcuts, the persona prompt.
- **C chose local-only**, so the plan became v2: skills-first design, local model, free data sources.
- Measured the already-installed `qwen3:4b`: 11.7 tokens/s on CPU, 2.9 GB RAM, but it is the thinking-only build and unusable for speech.

**C's answers:** English only; headset and laptop mic both used; same GSFC portal, no OTP, no CAPTCHA; Python about 5/10; call her "C" with occasional playful names; wake phrases "Hey Jarvis", "Jarvis", "J"; priorities = open apps â†’ searches â†’ visual briefings â†’ system control â†’ portal.

---

## 2026-11-12 â€” Phase 0: setup and benchmarks (complete)

**Downloads (all free, approved by C, hash- or size-checked; hashes in `models/CHECKSUMS.txt`)**
- Ollama `qwen3:4b-instruct-2507-q4_K_M` (2.5 GB). The first pull failed with "unexpected EOF" when the Ollama app restarted; the retry resumed and finished.
- Whisper `small.en` (461 MB), later also `base.en` (138 MB) and `tiny.en` (72 MB).
- Kokoro v1.0 int8 voice model (88 MB) + voices file (27 MB).
- openWakeWord `hey_jarvis` + helper models (about 5 MB).
- Deleted at C's request: Ollama `qwen3:4b` and `qwen3:8b` (not needed).

**Environment:** Python 3.12 venv, 57 packages, 514 MB, no PyTorch (`requirements-phase0.txt`). `git init` on branch `main`.

**Benchmark scripts** (`scripts/01`â€“`10`) and what they found
- Voice: slower than real time at first (RTF 1.1â€“1.6). Cause: Windows parks a background Python process on slow efficiency cores. Fix: high process priority + 8 threads â†’ RTF 0.42.
- Speech-to-text: `small.en` took 2.4â€“5.7 s per command (Whisper always processes a 30-second window). `base.en` 0.7 s, `tiny.en` 0.4 s.
- LLM as router: 31/31 commands correct, median 4.9 s â†’ kept as fallback only.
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
- C supplied three UI inspiration images and asked for an animated JARVIS-style HUD â†’ `docs/UI_DESIGN_BRIEF.md`.
- Private GitHub repo connected: `https://github.com/Chahana0808/JARVIS.git`.

**Still open**
- Does the college allow automated access to C's own portal account? (C to check; matters in Phase 5.)
- What "turn on screen saver" should mean: a real screen saver, lock, or display off (Phase 4).
- Default UI theme: blue "Arc" or "Neon Violet" (Phase 3).

---

## Phase 1: voice loop + open apps (started 2026-11-12)

Goal: say "Hey Jarvis", give a command such as "Open WhatsApp, LinkedIn and Spotify",
and hear Lewis confirm.

### 2026-11-12 â€” first working version (branch `phase-1-voice-loop`)

**Built: the `jarvis/` package** (run with `python -m jarvis`)

| File | Job |
|---|---|
| `audio_in.py` | Microphone in 80 ms chunks; also plays WAV files as a pretend microphone for tests |
| `wake.py` | "Hey Jarvis" detection (threshold 0.5) plus the "maybe" lane: scores 0.15â€“0.5 are double-checked with `tiny.en` and wake only if the words contain "Jarvis" |
| `listen.py` | Records one command using voice detection; auto-boosts a quiet microphone |
| `stt.py` | Whisper: `base.en` first, `small.en` second opinion, `tiny.en` for the wake check |
| `router.py` | Rule-based commands: open apps, time, date, battery, guest mode, sleep/goodbye; recognises later-phase requests and says so honestly |
| `skills/apps.py` | Finds apps in the Start Menu list (and websites from `config/apps.yaml`) and opens them |
| `skills/basics.py` | Time, date, battery |
| `llm.py` | Local model for odd phrasings and for conversation, streamed sentence by sentence |
| `speak.py` | Lewis's voice; ready-made lines are cached on disk; a soft chime when thinking |
| `persona.py` | "C" and the pet names (about 1 in 4 replies), ready-made lines, guest mode |
| `audit.py` | Writes every command to `logs/audit.jsonl` |
| `engine.py` | The loop that ties it together, including the 8-second follow-up window |

Editable settings live in `config/settings.yaml`, `config/persona.yaml`, `config/apps.yaml`.

**Tests:** 70 quick tests (router, app finder, persona) and 8 end-to-end tests that replay
C's recorded clips through the whole pipeline. All pass. Also checked for real: Calculator
opened through JARVIS (then closed), conversation through the local model, voice synthesis.

**Bugs found by replaying the recordings, and their fixes**
- Whisper sometimes drops commas: "Open WhatsApp LinkedIn and Spotify" became one app called
  "whatsapp linkedin". Fix: when a name isn't found, try cutting it into known app names.
- Plain "Jarvis" was transcribed as "Jovis" (headset) or "Good job, guys" (laptop) and then
  treated as conversation. Fix: right after a wake-up, if nothing more than about a third of a
  second of speech follows, answer "Yes, C?" without transcribing; a short leftover that matches
  no command is also treated as the wake word; fuzzy removal of the wake word however it is spelled.
- The voice detector is unreliable on the quiet headset (it kept "hearing" speech in silence).
  Fix: boost the microphone for the detector based on how loud the wake word was. A boost of 4Ã—
  or more gave clean results.
- A test-only problem: gaps of perfect digital silence between test clips made the detector miss
  the next words. Test gaps now contain a faint hiss, like a real microphone.

**Important finding: battery vs mains.** The Phase 0 speeds were measured on mains power, as far
as the checks show (the battery read "on AC" both times it was looked at that day). On battery
the CPU is throttled: `base.en` takes about 2.5 s per command instead of 0.7 s, `tiny.en` 1.3 s
instead of 0.35 s, and normal process priority is worse still (3.5â€“6.6 s). JARVIS now prints a
note at start-up when on battery. Remedies are C's choice: plug in, or pick "Best performance"
in Windows power settings while on battery (not yet measured).

**Not done yet in Phase 1**
- A hotkey to talk without the wake word, and a custom "Hey J" wake word.
- Interrupting JARVIS while he is speaking (headset).
- The visual HUD (Phase 3); for now the state is printed in the terminal.

### 2026-11-12/13 â€” C's first live voice tests, and the persona rework

**C ran two live sessions (plugged in).** From her terminal logs:

| Check | Result |
|---|---|
| "Hey Jarvis" then a command | Worked. Wake scores 0.56â€“0.97; one plain/weak wake was caught by the verification lane (0.40) |
| Time, battery | Worked |
| "Open calculator", "Open WhatsApp, LinkedIn and Spotify", "Open YouTube", "Open Visual Studio Code" | All worked |
| Follow-up window without the wake word | Worked, used repeatedly |
| "Open Photoshop" (not installed) | Correctly reported as not found |
| "Turn off Bluetooth" | Honest "phase 4" reply |
| Joke / conversation | Worked |
| Speed | Speech understood in 0.5â€“0.7 s per command (1.1 s for the very first) |

**C's feedback**
1. Opening apps and answering work well.
2. She did not like Lewis's voice much when heard live. **Deferred by her choice**: revisit after the core features are built.
3. JARVIS used her name ("C" or a nickname) in every reply. It should be only sometimes, and feel human.
4. Far more variety is needed in every kind of reply, with wit in some, not all. "At your service, C" came up too often. The time should be phrased in different ways ("10:24", "twenty past ten", "20 minutes to 10 PM"). Opening three apps can simply be "Yes, done" or "At your service".
5. More nicknames.

**What changed**
- **Names:** reply lines are now written without a name. The persona code adds one by chance (`address_chance: 0.35`), at the start or the end of the sentence, never within two replies of the last one (`name_gap: 2`). Measured over 6,000 replies: 20% use a name, none back to back. When a name is used, 40% of the time it is a nickname. Nicknames grew from 3 to 12 (editable in `config/persona.yaml`).
- **Variety:** every situation has many more lines (16 wake acknowledgements, 12 for one app, 11 for several, 10 for the time, and so on), about a quarter of them witty. Lines are dealt like a shuffled deck, so none repeats back to back.
- **Time:** new spoken forms in code: "twenty past ten", "24 minutes past ten", "quarter to midnight", "almost eleven", with or without AM/PM. Midnight and noon are named (an early version said "14 minutes to twelve PM" at 11:46 PM, which is wrong).
- **Conversation:** the language model is told not to use a name unless one was rolled for that reply, replies stop after two sentences, and its prompt now lists what JARVIS can really do. Sentence splitting no longer breaks inside "J.A.R.V.I.S." or decimals.
- **A name never sits in front of a list of apps** ("C, WhatsApp, LinkedIn..." sounded like a fourth app).

**Bugs visible in C's logs, fixed**
- "Open Calculator and calculate 5 x 5" was treated as two apps. Now the part after "and" that starts with a verb becomes a second command, and a new arithmetic skill answers it in code ("That's 25"). Sums are never given to the language model.
- "Hey, Joe is" (Whisper's hearing of "Hey Jarvis" during the follow-up window) was answered as conversation. A short greeting-like utterance there is now treated as calling JARVIS.
- "Hey, Travis, tell me a joke": the misheard wake word is now removed in the follow-up window too.
- "What can you do for me?": the model claimed it could manage her schedule. It now gets a fixed, true answer. Root cause of it not being recognised at first: the politeness filter removed "can you" from the middle of the sentence; such phrases are now removed only at the start.
- "open, Photoshop" (a comma after "open") needed the slow second transcription; now matched directly.
- "open what you studio called" (a mishearing of Visual Studio Code): when an app name isn't recognised, JARVIS now asks the careful speech model for a second opinion before saying it can't find it.
- A stray ", C, for your amusement." fragment was spoken; leading punctuation is stripped and replies are capped at two sentences.

**Tests:** 121 quick tests and 8 end-to-end replays, all passing.

**Still open after this session**
- The voice itself (C's choice to defer). Options later: other Kokoro voices, speed/pitch, or a different free voice engine.
- "Turn off Bluetooth" was once heard as "Turn off the little bit" by both speech models; nothing to fix in code yet.
- C tried "close calculator": closing apps is planned for Phase 4 with its safeguards.
- C to re-test the new replies by ear.

### 2026-11-13 â€” second live test, goodbyes, new wake paths, and Phase 2

**C's second live session (plugged in):** replies felt good; names now appear only sometimes.
Time was understood in 0.7â€“0.9 s. She liked that a misheard wake word ("Travis", "Joe is") is
handled without correcting her. She also edited `config/persona.yaml` herself (more nicknames,
a few wake replies with her name typed in): kept as is.

**Problems she reported, and what was done**
| Problem | Fix |
|---|---|
| Only "Hey Jarvis" wakes him; "Jarvis", "J", "Hey J" did nothing | New spoken-name check (`wake.py`, way 3): short sentences that start after a pause are transcribed by the tiny speech model, and he wakes if they begin with his name. Tested on her recordings: plain "Jarvis" woke him in 5 of 6 clips (headset 3 of 3, laptop mic 2 of 3), her 10 commands without his name woke him 0 times, and synthetic "J"/"Hey J" samples woke him in most voices. **Not yet tested with her real "J" or "Hey J"**: no recording of those exists |
| "What is the clock showing?" not understood | Many more phrasings for time, date and battery. For wordings no rule knows, the language model classifies the sentence (tags in chat were tried and dropped: a 4B model used them in only 5 of 12 checks) |
| "Bye" sometimes quit, "goodnight" didn't | Every goodbye now understood: bye, goodnight, see you later, talk to you later, let's catch up later, I have to go, take care, and chains like "okay bye, goodnight". Long sentences that merely contain those words are not goodbyes |
| Sign-offs were too few | 14 goodbyes and 8 goodnights, with or without her name; a late-night bye sometimes gets a goodnight |
| Calculator opened but the sum wasn't done in it | Recorded as a later-phase item (`docs/ROADMAP.md`) |
| Couldn't say which YouTube video was open | Roadmap: window titles, then Windows OCR (`docs/ROADMAP.md`) |
| Opens sites in whichever Chrome profile was used last | Phase 2, below |

**Safety rule added:** a goodbye that only the language model guessed never shuts JARVIS down
(in a test it took "I hate saying goodbye to weekends" for a goodbye). `goodbye.action` in
`config/settings.yaml` chooses whether a rule-matched goodbye quits or just sleeps.

**Other fixes**
- A name typed into a line ("At your service, C.") is never doubled; duplicate lines are merged.
- A mistake in a config file now gives a plain-words message with the line number.
- The model is given the real date, time and battery with each chat message (it announced the wrong weekday without them).

**Phase 2 built (branch `phase-2-search-profiles`)**
- `skills/web.py` + `config/sites.yaml`: 13 sites and their search addresses.
- `skills/chrome.py`: reads Chrome's profile list live; matches a spoken profile by nickname, name or folder; opens a page in the chosen profile.
- Router: "search X on YouTube", "open LinkedIn and search X", "Google X", "play X", "... on my personal profile".
- Engine: with no profile named, JARVIS asks "Which profile? Personal, Work or College?" (nicknames, one per profile) and uses the answer. Handles "any", "never mind", an unclear answer twice, and names shared by two profiles. Websites in "open YouTube and WhatsApp" go through the same question; apps open at once.
- C's Chrome has 10 profiles (two share a name). First-guess nicknames (personal, work, college/university/school) are in `config/local_chrome.yaml`, a private file git never uploads. **C must check them.**
- Tests: 259 pass, including replays of her recordings. All Phase 2 checks so far are dry runs: nothing was opened in her Chrome.

**Git:** `main` now holds Phase 0 and the first Phase 1 version. Phase 1's final changes and Phase 2 are together in `phase-2-search-profiles`.

**Still open**
- C's live test of "Jarvis", "J", "Hey J", searches and the profile question.
- Whether the guessed profile nicknames are right.
- The voice (deferred by C). Phase 3 (visual briefings) is next.

### 2026-11-13 (later) — third live test: profile choice by number

**What C's live test showed** (plugged in; Phase 2 on her real Chrome list): app opening, goodnight,
and the new "short name" wake all worked. The weak point was **speech recognition of short answers**.
Asked "which profile?", the fast model heard "Person", "We're smooth", "First, we're providing
them", "Force none, profile" and "Je hu do wu". Reading five names aloud every time was also too long.

**Changes**
- JARVIS now only asks "Which profile?" (several wordings). The **numbered list is printed on screen**; C answers
  "first", "second one", "number five", "5th", "the sixth", or a name or nickname. Numbers are understood in code
  (`ordinal()` in `skills/chrome.py`), so no number aliases are needed in the private file.
- Numbering comes from a new `order:` list in `config/local_chrome.yaml` (her five most-used first, then the rest).
- A near miss of a nickname now matches ("person" for "personal").
- A misheard answer gets a second opinion from the careful speech model before he asks again.
- "Open Chrome" (the app) now asks for a profile too; "open Chrome on extra account" uses that profile.
- The chat model no longer volunteers the battery level in unrelated answers (it said "Battery at 44%" after "You're welcome").
- A site name keeps its capitals when a name is added ("C, YouTube, searching...").
- Tests: 298 quick tests pass. Real-profile checks were dry runs: nothing was opened in her Chrome.

### 2026-11-13 (evening) — fixes from the fourth live session

**What the log showed, and what was done**
| Problem | Fix |
|---|---|
| "Search the web for stock market news" searched for "the web for stock market news" | Search words are cleaned ("the web for", "about", "on it", "on the web"). Searches are also re-checked by the more accurate speech model (the fast one heard "stop my good news") |
| "Open LinkedIn and search" opened the LinkedIn app, then asked on a Google profile | It now asks "What shall I search for on LinkedIn?" and searches on LinkedIn (in Chrome, in the profile she picks). LinkedIn's desktop app has no search link we can use |
| "Open Spotify and search X on it" searched on the web | If the Spotify app is installed, the search runs **inside the app** (`spotify:search:X`), so no Chrome and no profile question. Falls back to the website if it isn't installed |
| A new command ("Open YouTube and search Minecraft...") was swallowed as an answer to the profile question and cancelled | A full command while a question is open now drops the question and runs. "Open the main profile" and "use the second one please" are understood as answers (command words are ignored) |
| A repeated "Hey Jarvis" shortcut also skipped open questions | It no longer applies while a question is open |
| "Okay, no worries" got "At your service" | Only "hey/hi/hello/yo..." or something sounding like Jarvis counts as calling him |
| "What time is it?" gave the same time wording three times | The time is said in many ways: "7 minutes past one", "seven past one", "one oh seven", "just after one", "1:07 PM", and so on. Measured: 6+ different replies in 12 asks |
| "What time is it in the US?" gave the local time | "Time in <place>": a built-in table with summer-time rules for about 150 place names, no install needed. "The US" gives New York, Chicago and Los Angeles. Unknown places become a Google search |
| "How much time will it take me to go from here to Mumbai" gave the clock time | Journeys are recognised before the clock. They open Google Maps directions (in the chosen profile) and give rough times by car, plane, bike and on foot, printed on screen. "By bike/car/foot/train/flight" picks the Maps mode; "flight" opens Google Flights |
| "Why does the clock shoot?" counted as a time question | The word "clock" alone no longer does |

**Travel estimates are rough** and only given for real cities (population over 50,000). Reason: the free place
lookup first returned Genoa for "Goa" and then a village named Goa in Rajasthan; a confidently wrong distance is
worse than none, so for towns, states and regions Maps still opens but no estimate is spoken. Estimates are
straight-line distance stretched 25% for roads, at 55 km/h by car, 15 by bike, 5 on foot, and 800 km/h plus
half an hour by plane. The place lookup (Open-Meteo) sends only the two place names.

**New settings (`config/settings.yaml`):** `home.city` (starting point for "from here", empty for now: Maps then starts from
her current location) and `home.country` (IN).

**Still hard:** the fast speech model mishears short Chrome-profile names ("Double", "Postman"). Numbers ("first",
"second one") avoid that, and answers get a second opinion from the careful model.

**C's questions about the language model** (details in `docs/ROADMAP.md`)
- Why are model-based answers slow? The laptop and the local model (see Phase 0 numbers); not a bug.
- DeepSeek via API: its policy (read 2026-11-13) says data is stored in the People's Republic of China,
  prompts are collected and used to "train and improve" models, retention is not limited to a stated period,
  and no zero-data-retention option is described. A secure connection (HTTPS) protects the data in transit only;
  it does not control what the provider does with it afterwards. No cloud service was added. Decision pending.


### 2026-11-13 (night) — fifth live session: Phase 2 accepted

**C's verdict:** "doing a pretty good job ... we can move on to the next phase." What worked live: waking by
"short name" and "name", Spotify search inside the app, LinkedIn search with "which profile?" answered by number
("5th one", "first one", "the third one", "any"), second opinions fixing a personal name and "GSF's University",
time in Japan and the US, and Google Maps opening for trips.

**Faults in her log, and what was done**
| Fault | Cause / fix |
|---|---|
| "My thinking engine is offline" three times | **Ollama was not running** (it is set to start with Windows but wasn't up). JARVIS now starts it himself in the background at launch and again when a chat needs it (`ensure_ollama`; it took about 20 s to come up on this laptop). This also explains the missed goodbye: "Bye, Joris" fell through to the offline model |
| "Bye, Joris." not a goodbye | Any word that sounds like "Jarvis" is now accepted in a goodbye; "bye C" too |
| "No, leave it." not understood | More ways of dropping something: leave it, forget about it, skip it, not now, nope |
| "Can you do it again?" went to chat | New "do it again" repeats the last action (open, search, trip, time, date, battery, sum) |
| Trip times not spoken | They were only given when both places were found, and "Vadudra" / "Vadodra" were not. Misheard names are now repaired against a list of well-known places; states (Rajasthan, Goa...) use their capital; the times are **spoken before the profile question**, then the map opens. With no home city on file he asks "Where are you starting from?" (her `settings.yaml` has `home.city` set, so this only matters for others). "My home is X" is remembered in the private `config/local_home.yaml` |
| "Open WhatsApp and search <a contact>" did a Google search | He now opens WhatsApp and says he can't search inside it yet. Searching or messaging inside WhatsApp needs typing into the app (Phase 4/6, with pywinauto, which needs her yes) |
| "Open my university google account and search" | Chrome opens in that profile and the search stays in it |
| "Open my university portal" | The portal addresses were added; `site_profiles` in the private `config/local_chrome.yaml` opens anything with "portal" in its name in the GSFC profile **without asking** |
| Sentence cut off at "...from here to" | A sentence ending on to/from/and/the... now gets 2.5 s more to continue |

**Verification:** 405 tests pass. Ollama was started for real once and a chat answered. Everything else is a dry run.

**Next:** Phase 3 (visual briefings and the HUD). Needs from C: stock watchlist, news topics, default theme (Arc blue or Neon
Violet), and a yes to bundle fonts. Weather and news need no new installs.

---

## Phase 3: visual briefings and the JARVIS screen (started 2026-11-13, branch `phase-3-briefings`)

C said "Yes, start Phase 3" without choosing a watchlist, topics or theme, so sensible defaults were used (all in
`config/briefings.yaml` and `hud:` in `config/settings.yaml`; she can change them any time). **The font download was not
approved yet**, so the screen uses the fonts already on Windows (Bahnschrift, Segoe UI, Consolas); the CSS already lists
Orbitron and Rajdhani first, so bundling them later changes nothing else.

### What was built

| Piece | Where | Notes |
|---|---|---|
| Weather + "can I plan a trip?" | `jarvis/skills/weather.py` | Open-Meteo; each day is **good / fair / avoid** by her limits (rain %, heat, cold, wind) in `config/briefings.yaml`. Understands "next 5 days", "tomorrow", "this weekend", "will it rain in Goa" |
| News | `jarvis/skills/news.py` | Google News RSS (India edition). Topic tabs: technology, india, world, business, sports; any other subject is searched. Titles get the "- Source" split off and duplicates dropped |
| Markets | `jarvis/skills/markets.py` | Nifty 50, Sensex and a watchlist (Reliance, TCS, Infosys, HDFC Bank). **Change is measured against the previous trading day**, not the 30-day start (Yahoo's `chartPreviousClose` is a month old for a one-month range; this was a trap). Her spoken names map to symbols ("how is Reliance doing") |
| One place for all three | `jarvis/skills/briefings.py` | Returns `(screen data, spoken words)`; 90 s cache; failures become `BriefingError("offline" / "unknown_place" / "no_place")` so a dead network is a polite sentence, never a crash |
| Voice commands | `jarvis/router.py` (`parse_weather/news/markets`), `jarvis/engine.py` (`_briefing`) | A sentence starting with search / look up / find / google stays a web search ("search the web for stock market news"). The old "Briefings is phase 3" placeholder is gone. "Show me your screen / the dashboard" opens the screen |
| The screen's server | `jarvis/hud/server.py` | `ThreadingHTTPServer` on 127.0.0.1: the page, `/events` (live stream), `/api/...` (the panels fetch their own data). A newly opened window is caught up with the latest state. A stuck window can't block JARVIS (bounded queue). No path can escape the `static/` folder (tested) |
| The screen | `jarvis/hud/static/` | Orb with four moods (standby, listening with ripples, processing with fast counter-rotation, speaking with a pulsing core and a ring of audio bars), cut-corner panels, count-up numbers, drawn-in sparklines, boot-up slide-in, two themes (Arc cyan and Neon Violet, switch with the button top right, remembered), system dials (CPU, RAM, battery), weather panel with 5-day strip, markets panel, headlines with topic tabs, and a sheet in front for briefings, the Chrome profile list (numbered) and the trip table (car / plane / bike / on foot with bars). Sheets close by themselves, by Esc, by the x, or never while the pointer is over them |
| Preview without the assistant | `jarvis/hud/sample.py` | `python -m jarvis --hud-demo` plays a scripted conversation with made-up data |

New commands: `--hud` (open the screen with the session), `--hud-demo`, `--no-window` (print the address only).
Settings: `hud.enabled`, `hud.open_on_briefing` (a news / weather / markets question opens the screen if it isn't showing),
`hud.port`, `hud.theme`.

### What was checked

* **Live feeds:** weather for Vadodara and Goa, technology news, top stories, Nifty / Sensex / watchlist and Reliance alone all
  returned real data through the same code path the voice uses.
* **In the browser pane** (screenshots at 1320x840): every state and sheet of the demo script, the violet theme, and the real
  engine feeding the real screen (weather sheet with live data, panels filled from the API). Narrow widths fall back to a
  scrolling two-column layout. No console errors.
* **A real Chrome app window** opened with its own profile and connected to the stream (then closed again).
* **Tests:** 62 new ones in `tests/test_phase3.py` (router, trip verdict rules, feeds with made-up data, cache, failure paths,
  engine with a pretend screen, the server's files, API, live stream, catch-up, path safety, system dials). Whole quick suite:
  465 pass.

### Fixed along the way

| Problem | Fix |
|---|---|
| "search about stop my good news" would have become a news briefing | A leading search verb always means a web search |
| "what's the news" took "s" as the topic | The topic pattern now allows the apostrophe |
| "will it rain in Goa this weekend" answered with the current temperature | Rain and weekend questions now get their own answers ("This weekend in Goa: Saturday ..., Sunday ...") |
| Five good days read out as a list | "all 5 days look good for a trip" |

### Not done / for C to decide

* **Fonts:** need her yes to download and bundle two open-licence fonts (Orbitron and Rajdhani, a few hundred KB; I will give
  the exact file names and source when asking).
* Her real **watchlist, news topics and theme** (defaults are in place).
* The orb could later be driven by the real microphone level; for now the bars are animated, not measured.
* Her live test: say "What's the weather for the next five days, can I plan a trip?", "Latest news on technology", "How is
  the stock market doing?", "How is Reliance doing?", "Show me your screen", and "How long does it take to get to Goa?" and
  watch the screen. See `docs/PHASE3_CHECKLIST.md`.

### 2026-11-13 (evening) — C's first look at Phase 3, and the follow-up round

**Her verdict:** "this is awesome. I like it." Tried live: weather, news, market, "show me your screen", Chrome profile list.
Loved the orb and the blue theme; the purple theme "doesn't sit with" her; the background was "a little plain".
Then a long list of wants (table below). I took the call to do them **before Phase 4**, because they are all one area
(briefings and the screen) and she will test them together.

| Fault or wish | Cause / what was done |
|---|---|
| "J" in the orb crooked | The hexagon rotated while a typed "J" stayed still, and the font's J is not symmetrical. Now the hexagon is still (a dashed one turns around it) and the J is a drawn path. Measured with the browser: J, hexagon and core share one centre |
| Plain background | Radar rings with a sweeping beam and blips, scrolling hex data columns, rulers on both edges, corner brackets, particle network (canvas, paused when hidden), WAKE / BRAIN / VOICE / LINK labels round the orb, and an **Activity** panel (timestamped log: heard, intent, said, with commands, last-heard and latency counters) |
| "Show me your screen" did nothing | The window already existed behind other apps and the code only opened a window when none was connected. New `jarvis/hud/window.py` finds the Chrome app window by its title and brings it to the front with plain Windows calls (Alt tap, topmost pulse, SetForegroundWindow, un-minimise). **Tested for real**: opened the window, covered it with Notepad, brought it forward, minimised it, brought it back. (That test launched Notepad, which restored one of her tabs; I closed it cleanly with no save prompt.) Also used when a briefing is asked for (`hud.bring_to_front`) |
| Headlines 22 hours old | Google's topic feeds are "top stories", not newest. Replaced with the publishers' own RSS feeds (BBC, TechCrunch, The Verge, NDTV, The Hindu, Times of India, Indian Express, Al Jazeera, Mint, Economic Times, ESPNcricinfo...): checked live, newest items 0.1 to 3.7 hours old, and most carry a short summary. Newest first; the same story from several outlets is merged ("also covered by...") and counts as 3 hours fresher per extra outlet. Google News search is kept for any other subject (`when:2d`) |
| News: a few lines on each angle | `news.digest`: top stories of world, India, politics, technology, business, sports (configurable), a story never repeated under a second heading (the Microsoft outage was in four sections) |
| "Tell me more about this / about IBM" | Deep dive: the lead story's own opening paragraphs (`jarvis/skills/article.py`: meta description plus first paragraphs, boilerplate dropped), plus what other outlets report. Google News links are resolved to the publisher with Google's own web calls (unofficial, can break: then the story is explained from its summary). "This" means the story being read when you spoke, "the second one" means the second on screen, a plain subject searches |
| Screen should follow his words, with loaders | `loading` event (rings, scanning bar), `focus` event (the story or chart being read lights up, others dim, the equaliser bars play), live caption along the bottom. Events fire when each passage **starts to be heard**, using markers in the audio queue |
| Markets: all graphs and an analysis | `markets.py` now fetches 6 months and computes 20 and 50-day averages, RSI, 5-day / 1-month / 3-month change, 20-day high and low, 52-week position, trend. `narrate()` turns that into plain sentences ("trades above its 20-day average of..., so the trend is up. The RSI is 76, which is stretched on the upside... A close above the recent high of ... would extend the move"); `mood()` summarises the market. The screen draws a chart per symbol (line, 20-day average, area, last-price ping, hover price and date, 1M/3M/6M), day and 52-week range bars and chips. It is described as a **technical read, not a forecast and not financial advice**, on screen and aloud |
| Reliance showed exactly 0.00% | Not our bug: Yahoo's Friday bar for Reliance simply equalled Thursday's close (stale for that symbol). Spoken as "flat" |
| "How about Apple?" | Companies not in her alias list are looked up with Yahoo's search (Indian listings preferred). Dollar shares say "dollars" |
| "Okay, can I plan a trip?" went to chat | Follow-up rules (`router.parse_followup`) plus a short memory of what was just shown (5 minutes): trip question after the weather reuses the place; "how about X" after markets, weather or news; "tell me more..." after news |
| Say "stop" and he stops | New `jarvis/interrupt.py`. While he talks, a listener reads the microphone. His own loudness is known, so it keeps an estimate of how much of it returns through the mic and only looks at speech clearly louder than that; then the quick Whisper model transcribes the short piece; a stop word (stop, enough, be quiet, that's enough, wait...) that is not just his own words coming back stops him. A false alarm raises the gate for 15 seconds. **Simulated** with real speech, real voice detector and real Whisper plus echo: headset and laptop-speaker echo up to 0.4 of his level worked (a quiet voice too); echo at 0.8 of his level could not be separated (needs true echo cancellation) and "stop" is missed there. **Not yet tried on her speakers.** Settings under `interrupt:` |
| Voice not flowing | One always-open audio stream (`speak.Player`) replaces play-then-wait for each sentence: no gap or click between sentences, a briefing's passages are prepared while the previous one plays, and stopping clears the queue within a block (measured: a stop at 0.8 s ended playback at 0.86 s). A quiet-tone smoke test confirmed the stream opens, markers fire and clears work on this machine. **True human-like delivery remains Phase 7** |
| Fonts | She said "download the fonts you like": Orbitron (variable, 38,576 bytes) and Rajdhani Medium / SemiBold / Bold (about 385 KB each) from the Google Fonts repository on GitHub, checked as real TrueType files, licences (SIL OFL) stored beside them in `jarvis/hud/static/fonts/` |
| "Search the web for stop-market news" heard as "web-force job market news" | The careful speech model now gets a hint of likely words (`stt.prompt` in settings) and its answer is discarded if it only repeats the hint. Not checkable without her voice |
| Theme | Blue stays default; violet untouched (she said ignore it for now) |

**Process notes**
* The browser pane's screenshots are only an 800x600 device-pixel crop of the top-left of a 1024x768 pane, so large layouts were previewed by putting the page in a scaled iframe (and calling the page's `onEvent` directly with sample data). The real layout widths were checked by measuring elements.
* Her standing wish, written into the working agreements and the UI memory: every new feature ships with its screen design and loading/transition behaviour, checked in the browser pane. She expects the CSS to keep changing as features are added, and a denser, more technical screen later.

**Verification:** 573 quick tests and 12 replays of her recorded clips pass; live feeds checked for the digest, a topic, two deep dives (a headline and a subject), the market read, a company lookup ("Apple") and a failed lookup; the screen looked at in the browser pane with sample and live data (digest with a story lit up, deep dive, loader, market charts with hover and range tabs, single-stock window).

**Next:** her second live test (`docs/PHASE3_CHECKLIST.md`), then Phase 4 (system control; Calculator keypresses; window titles).

### 2026-11-13 (night) — C's second live look: replies too long, "stop" not heard

**What she said (live, plus the screenshot):** the screen is good ("css looks nice"). Two problems: "stop" is not working, and the
news and market replies are "really long". She wants *the full picture, presented factually, analytically and visually*: the screen
carries the data and JARVIS **summarises** it, but a summary must not feel abrupt. She then told me to **leave the stop work for now**
(I had spent about 35 minutes on it) and do the shortening first; the proper test comes after Phase 4.

**Spoken replies shortened** (the screen is unchanged and still shows everything):

| Reply | Before | Now |
|---|---|---|
| Market summary | Two paragraphs per index plus the watchlist: about 600 words, 4 minutes (her audit log: 58 s for just two charts before she stopped it) | Mood of the market, one short read per index (price, today, the month, what it adds up to), best and worst share: about 100 words, 40 s |
| One or three named shares | Full paragraph each | 1 share: three short sentences, with the level to watch; 2 to 3 shares: two sentences each; more: one |
| News digest | 2 stories per section with explanations (3+ minutes) | The lead story of each section, headline only ("Around the world: ...", "In India: ...", "And in sport: ..."): about 95 words, 36 s. Two stories per section stay on screen |
| One topic | 3 stories with long summaries | 3 stories, headline plus the first whole sentence of the explanation (about 85 words) |
| Deep dive | Opening paragraphs of three articles | Lead article's opening (whole sentences), who else covers it, one other report: about 60 words |

* **Not abrupt:** every briefing now has an opening line and a closing line chosen from varied persona lines (`news_intro`, `news_outro`,
  `screen_outro`, `deep_outro`, `markets_intro`, `markets_outro`): "That's the gist. The rest is on screen; say 'tell me more about the
  second one' for any story." The market closing always carries "a technical read, not financial advice".
* **Never cut halfway:** `news.shorten` now keeps whole sentences and no longer splits after "U.S.", "Dr.", "Inc." or an initial
  (a live story was cut after "as the U.S."). A summary that would be cut is simply not read.
* `news.gist`, `markets.headline`, `markets._verdict` are new; the second index with the same verdict says "It tells the same story";
  the watchlist line is honest when nothing is rising ("Reliance held up best, flat on the day").
* All lengths are settings in `config/briefings.yaml` (`digest_spoken`, `digest_summary_chars`, `spoken_summary_chars`, `deep_chars`).
* Her audit log showed the full sentences were also being logged; `reply` there is what was actually spoken before a stop.

**Why "stop" failed (found, not yet fixed — parked at her request):**
1. Her audit log shows `interrupted: true` on three replies (20:32, 20:33, 20:34), all in long market replies. His own market script
   said "a **pause** or pullback would not be a surprise", and "pause" is in the stop-word list: his own voice, coming back through the
   microphone, probably stopped him. (The shortened scripts avoid every stop word; a test now enforces it.)
2. A real "stop" was probably ignored because the loudness gate demanded her voice be 2.2 times louder than his echo, and every false
   alarm raised that further.
3. Not the cause: CPU load (measured: the small Whisper model takes 0.4 s idle and 0.6 s while he is speaking).
* Tried and **dropped**: waveform echo cancellation (an adaptive filter in numpy). In simulation it removed 12 to 18 dB of echo after
  about 5 s when perfectly aligned, but collapsed with +-10 ms alignment error, and this machine's sound driver (MME) gives no
  timestamps, so alignment cannot be guaranteed. The microphone also returned silence to my test process (even with loud playback),
  so echo could not be measured here.
* Plan when she says go: (a) ambiguous stop words ("pause", "quiet", "wait") that he has just said himself are ignored; (b) the echo
  gate learns the delay as well as the level (his echo arrives 0.2 s late) and the margin drops from 2.2 to about 1.4; (c) a **Stop
  button and Esc key on the screen** as a sure fallback; (d) the listener logs what it heard and why it acted or ignored it
  (`logs/`), shown in the Activity panel; (e) a 30-second `--stop-check` she can run to hear and see whether it works on her speakers.

**Tests:** 580 quick tests pass (new: whole-sentence splitting, word budgets for every briefing, no stop words in his market lines,
framed digest and market replies).

## Phase 4 — system control (started 2026-11-13, branch `phase-4-system-control`)

C's brief: Bluetooth, the screen saver, battery, "close all open apps and end all tasks", Calculator keypresses, and (from her earlier
question "which video is open on my YouTube screen?") answers from window titles.

**Built (first round)** in `jarvis/skills/system.py` (all Windows calls live in one class, `WinApi`, so everything is tested with a pretend
Windows) with its engine wiring and four new screen sheets (`jarvis/hud/static/system.js`):

| Feature | How it works |
|---|---|
| What is open / which window is in front / which video is playing | Top-level visible windows (not tool windows, dialogs or hidden UWP shells), grouped by program and named aloud ("Google Chrome", "VS Code"); the window titles give the page, file or video ("Shape of You - Ed Sheeran" on YouTube, Spotify's track). The JARVIS screen is skipped when asked which window is in front, because showing it would otherwise put it in front |
| Closing apps | `WM_CLOSE` to each of the app's windows, exactly like pressing the x, then wait up to 3 s and report: an app that is still open (a "save changes?" prompt) is **reported, never force-killed**. Matching by spoken name ("calculator", "the spotify app", "vs code") against names, program names and window titles |
| Safeguards (the Tier 2 rules) | A **protected list** is never closed by "close everything" and is refused when named: File Explorer, the terminal JARVIS runs in, Claude, VS Code, Ollama, Task Manager, the Windows shell, plus the JARVIS screen (a Chrome window, recognised by its title) and anything in `config/system.yaml`. "Close everything" and closing a browser or a program with four or more windows **always list what will close and wait for a spoken yes** ("no", "cancel", or unclear twice: nothing happens; a whole new command drops the question). Logged as tier 2 with `confirmed: true/false` |
| Laptop status | CPU, memory, storage (system drive) and battery as rings on the screen (amber at 75 percent, red at 90; battery inverted) with one spoken line, or only the thing asked about ("can you look at my storage?" was a chat answer before: "I cannot access your storage") |
| Bluetooth | Windows' own radio API through PowerShell (`Windows.Devices.Radios`). Reading the state works on this laptop (about 0.7 s). **Switching is read back before he says "done"**; if Windows did not take it he says so. Not switched during development (changing a Windows setting needs her say-so): her live test covers it |
| Volume | The keyboard's volume keys (2 percent a press); "set to 40" goes to zero and back up. Mute is a toggle (Windows gives no read-back without an extra package) |
| Lock / display off / screen saver | He **speaks first, then acts**. "Screen saver" runs her screen saver if one is set (registry check) and otherwise says so and turns the display off |
| Honest "not yet" | Wi-Fi, brightness, shut down, restart, hibernate: "that's on my list" (shutting down will get a countdown you can cancel) |

**Screen:** four sheets in the same style, each checked in the browser pane: **Open apps** (cards with a glyph, the front one lit, a
PROTECTED tag), **Close these apps?** (amber cards, what stays open, glowing "say yes / say no"), **This laptop** (four rings with
warning colours), and a small **action card** for Bluetooth and volume. A "now playing" strip with an equaliser shows what is playing.

**Router:** the placeholder "System control, Phase 4" in `_LATER` is replaced by real rules (`parse_system`), placed before the
"open ..." rule (so "start the screen saver" is not "open the screen saver app"). "Shut down the laptop" and "close Jarvis" are still
never mistaken for closing an app. The old test of the misheard "Turn up all the open apps and end all tasks" now maps to close-all.

**Tests:** `tests/test_phase4.py` (69): 32 phrasings to intents, ordinary sentences stay ordinary, app grouping and names, protected list
and confirmation rules, polite closing with a stuck app, Bluetooth read-back (including one that does not take), volume keys, and the
whole confirm / no / unclear / new-command flows in the engine with a pretend desktop. 647 quick tests pass.

**Not done yet in Phase 4:** Calculator keypresses (typing into the real app), Wi-Fi / brightness / shut down / restart.

### 2026-11-13 (late night) — C tested Phases 3 and 4 live: "doing pretty good, much, much better than before"

Her terminal log showed everything working (weather and trip, shortened news and market, deep dive, "tell me more about the second
one", travel, open and close apps, storage, memory, Bluetooth on and off, volume, lock). **She accepted Phases 3 and 4 and asked
for both to be committed to GitHub** ("so that we have a history of what we did and how we built it") **and merged after Phase 2**:
done (see below). Her changes and what was done:

| She said | What was done |
|---|---|
| "I want it to be able to close File Explorer and even Claude ... only the terminal and the JARVIS page should not be closed" | Protected list is now only the terminal hosts (Windows Terminal, cmd, PowerShell, the Python that runs JARVIS), the taskbar and menu parts of Windows, the JARVIS screen, and anything in `config/system.yaml` |
| "If any task is running on Claude or Chrome or anywhere, warn me and ask again; yes closes, no does not" | `SystemControl.busy()`: an app counts as busy if it is **not responding**, its process tree uses 20 percent of a core or more, or it is **running a command underneath** (bash, node, python, PowerShell, git...). Checked live on this laptop: Claude reported "is running bash, powershell". Closing asks again with the reason; "close everything" asks once for all, closes the calm ones, then asks again about the busy ones. An app that shows "save changes?" is still reported, never forced |
| "Only lock the screen. I do not want screen off and the screen saver" | Both removed from the code (not just hidden) and politely declined |
| "He cannot read my internet, which Wi-Fi, energy saver, hotspot, night light, other settings" | New read-only answers (never changes anything): internet (a connection test) and the Wi-Fi name and signal (`netsh`), energy saver (the system power status), mobile hotspot (Windows' tethering API through PowerShell), night light (the setting Windows keeps for it), airplane mode (the radio-management key). Read live on this laptop; the night-light record format is an undocumented Windows detail, so if it ever cannot be read he says so. Asking to change any of these is declined |
| "Volume: he can read Bluetooth and volume" | Volume is now read and set through Windows' audio API (the real level is spoken, mute and unmute are known). **Could not be tested here**: the audio service is out of reach of my test process (like the microphone), so it falls back to the volume keys and reports on screen that it did. If it works in her terminal she will hear real percentages |
| "Open File Explorer worked but 'open the pictures folder in it' did not" | `jarvis/skills/folders.py`: Pictures, Documents, Downloads, Desktop, Music, Videos, This PC, Recycle Bin, OneDrive by Windows' own shortcuts (so they work wherever Windows keeps them), drives ("C drive"), folders under the home folder, Desktop, Documents and Downloads by name, and any she lists under `folders:` in `config/system.yaml`. It opens a new Explorer window at the folder (steering an already-open window would need UI automation) |
| "I said stop once, loudly, and it stopped. It must work whenever I say anything that means stop: stop, that's enough, I'm done, thank you Jarvis" | See "Stop, second version" below |
| "If I say continue with the news or the market, it should continue where he left off" | New. When a briefing is cut off, the script and the point where he was stopped are remembered for 15 minutes; "continue", "continue with the news", "carry on", "keep going", "where were we" read on from the start of the passage that was interrupted, and the screen sheet is brought back if it was closed |
| (her log) "what's on the latest news" was heard as the topic "on" | The words on, in, about, from, at, to, around, okay, so, then, now are no longer taken as topics |
| (her log) a deep dive read the whole long headline aloud and a story ended in "..." | A deep dive on a story says "Here's that story in more detail." and spoken text is cut at a comma or dash and ends with a full stop, never "..." |
| (her log) "which window is up right now on my screen" went to chat | Understood as "which window is in front" |
| (her log) a wall of ConnectionAbortedError tracebacks | The screen's server ignores dropped connections (a closing window, a locked screen) |

**Stop, second version** (`jarvis/interrupt.py`):
* **It now understands meaning**, not only the word: stop, enough, be quiet, that's enough, I'm done, that's all, thank you (Jarvis), thanks, got it, that's fine, okay okay, no no... (whole words only; "thanksgiving" is not a stop).
* **His own words are not you**: a stop word he said himself in the last few passages ("a pause or pullback") is ignored when it comes back through the microphone, unless it is the plain word "stop" or addressed to him ("Jarvis, pause").
* **The echo is expected late**: the player now records how loud it was and when (`Player.level_between`); the listener learns the **delay** (the sound card and room take roughly a fifth of a second) and the **strength** of his echo by matching the microphone's loudness to his, and compares you against the echo expected *now* (what he said a fifth of a second ago), not against his loudness this instant. This was the real cause of the shouting: the old gate compared against the wrong moment, so it fired falsely all the time, every false alarm raised the gate again (up to 2.6 times), and demanded 2.2 times the echo besides. Now the margin is 1.4, the miss escalation is capped at half again and stops once the echo is understood.
* **Simulated** (virtual time, real structure): echo alone for 40 s never stops him and the delay and strength are learned to within 0.05 s and 30 percent; with the echo understood, a word at 1.2 times the echo's peak stops him within about two seconds; transcriptions of his own echo fell from 37 to 3 in the same 40 seconds (far less processor spent while he talks). **Not heard on her speakers**: the test remains hers.
* **The sure way**: a red **STOP button** on the screen (shown only while he speaks, above any open sheet) and **Esc**, through a new `/api/stop` call.
* **Visible**: the terminal and the Activity panel now print `[overheard] “...” → STOP / ignored: his own voice / heard, not a stop`, so a miss can be understood from her log.
* Dropped earlier (and not repeated): waveform echo cancellation (the sound driver gives no timestamps, so alignment cannot be guaranteed).

**Git:** her request, done in this order: this follow-up committed on `phase-4-system-control`; `phase-3-briefings` merged into `main` with a merge commit (so each phase keeps its own history), then `phase-4-system-control`; `main` pushed to the private repository. The phase branches stay.

**Tests:** 721 quick tests pass (`tests/test_phase4.py` rewritten for the new rules, 106; `tests/test_stop2.py`, 37) and the 12 replays of her recorded voice pass.

**Still to do:** Calculator keypresses; Wi-Fi / brightness / shut down / restart; then Phase 5 (college portal).

### 2026-11-14 — C's third live session ("everything looks good"), and the polish round (branch `phase-4-polish`)

**Her verdict:** stop works ("he won't stop whenever I said, and he also continued"), close with the busy warning, status, settings,
Bluetooth, volume, lock, folders and the screen all worked. Four things to correct, plus a standing rule.

| She said / the log showed | Cause and fix |
|---|---|
| **Pop-ups must go away by themselves** (the open-apps list, the market, weather and trip screens, the Bluetooth card...) "once Jarvis stops speaking or the decision is made"; "I need to cross it out every time" | Sheets were on fixed timers (45 s to 150 s) and the Chrome-profile list left the trip table behind. Now **every sheet leaves a few seconds after he finishes speaking** (4.5 s, 9 s for the big news and market sheets; `hud.grace_seconds` and `hud.grace_wide_seconds`), with a thin countdown bar; a **question** (which profile? close these apps?) waits for its answer and **vanishes the moment it is answered**; pointing at a sheet keeps it open while you read and it leaves 3.5 s after the pointer does; Esc and the x still work. The old long timers are only a safety net. Tested in the browser pane with sample events: stays while he speaks, leaves 1.2 s after (shortened for the test), a confirm waits and dismisses on the answer, a choices list closes when answered, the pointer holds it |
| **The JARVIS screen came up when she only asked "what's on my screen"** | The system sheets (open apps, status, settings, Bluetooth, volume, folders, closing) opened and raised the screen. Now they are drawn **only if the screen is already open and never opened or raised**; the spoken answer is complete without them. Briefings (weather, news, markets, trip) still bring it up, as they did, and "show me your screen" always does |
| **Aliases for everything** ("show me yourself", "where are you", "turn off the Bluetooth" as well as "turn Bluetooth off") | See "Many ways of saying it" below |
| "Now close, Claude." went to the language model and said "That's beyond me for now" | The comma after the verb ("close, claude") and the leading "now" defeated the rules. Fixed in `clean()`; "you can close it, do it" now means close the window in front |
| Crash `RuntimeError: deque mutated during iteration` in the stop listener (the thread died, so "stop" was deaf for the rest of that reply) | The listener read the player's loudness record while the sound-card thread was writing to it. It reads a copy now, and one odd frame can never end the listening (a "listener hiccup" line is logged and it carries on). Tested with a thread hammering the record |
| "File Explorer is running cmd, python. Close it anyway?" | Explorer is the parent of everything launched from it (including JARVIS). Launchers (Explorer, the Windows shell) are now judged on their own process only |
| "The time is now 8:45 AM" tacked on after unrelated chat answers (twice in the log) | The clock was handed to the chat model with every message. It is now given only when the question mentions time, a date, a day, a month, and the like |
| (her log) "open downloads on file explorer" looked for an app called "downloads on file explorer" | Folder phrasing now covers "in / on file explorer", "file explorer to / at X", "take me to / navigate to / go to X" for the usual folder names (before the journey rule, so "take me to my pictures" is not a trip) |

**Many ways of saying it** (her standing rule: every feature gets aliases): `jarvis/router_system.py` now holds all the Phase 3 and 4
sentence parsing, built on a small **normaliser**: a toggle with its state at the end is moved to the front ("turn the Bluetooth off"
= "turn off Bluetooth"), and the verbs are folded together (shut off / power off / switch off / disable / deactivate / stop / kill;
switch on / power on / enable / activate / start). Padding is dropped: okay, so, now, can you, could you please, I want you to,
go ahead and, just, you can, let's, please, for me, right now. New and widened wordings include: the JARVIS screen (show me your
face / yourself, let me see you, I want to see you, come up, where are you, reveal yourself...), what is open (what all is open,
which app am I in...), closing (quit, exit, kill, terminate, dismiss, get rid of, shut X down, turn X off, close both X and Y,
close it / that / this one, close all of them, end all tasks...), volume (louder, quieter, too loud, I can't hear you, speak up,
crank it up, max / half / zero volume, sound on / off, unmute), storage and memory (how much space is left on my laptop...),
system check, settings (is my wifi connected, what network am I on, am I online...), lock (secure my laptop, lock the device),
folders, "read the rest", "finish reading". App names have aliases too (the browser, calc, files, vscode, visual studio code,
microsoft word, music, notes, the claude app...).
* **A test table of about 600 base phrasings x 15 paddings** (`tests/test_phrasings.py`, 6,500 cases, 7 seconds) proves it, plus
  a table of ordinary sentences that must NOT become commands ("how do I lock a bike", "the volume of a sphere", "my internet provider
  is expensive") and a table of the old commands that must keep their meaning.
* **"Say it another way"** (the safety net for wordings no rule knows): if no rule and no second opinion understood a sentence and it
  sounds like a request, the local language model rewrites it as one of 30 exact commands and **the rules run that** (the model never
  acts by itself). Tried live on this laptop: 21 of 24 paraphrases right ("get Claude out of here" -> close claude, "my ears hurt, it's
  blaring" -> volume down, "how much room is left on my hard drive" -> check my storage, "is the bluetooth thing working"), 0 of 13
  ordinary sentences wrongly turned into commands, about 1.1 s per call. Safeguards: it can never lead to "close everything" (it once
  turned "hide yourself" into that) or to opening apps, searching, shut down or restart; the engine prints `(understood as)` with the
  rewritten command so a wrong guess is visible; an offline model simply falls through to the old behaviour.

**Tests:** 7,329 quick tests (new: `tests/test_phrasings.py`, `tests/test_fixes7.py`) and the 12 replays of her recorded voice pass.

**Not done:** Calculator keypresses ("let's calculate it" after opening Calculator still says it cannot yet); Wi-Fi / brightness / shut
down / restart. Her next ask: Phase 5.

### 2026-11-14 (later) — speed, Wi-Fi and brightness; the college portal set aside

**Her fourth live session:** everything worked, but "Jarvis is really really slow". She also asked for Wi-Fi and brightness.

* **Why it was slow (measured on her laptop, on battery):** after 5 idle minutes the language model unloaded and the next chat reply
  took about 18 s (5 s loading, 11 s reading the prompt). A warm reply takes 2 to 3 s (10 tokens a second), which is this model's floor
  here. One sentence could trigger two model calls; the prompt was re-read (about 10 s) whenever a reply was allowed to use her name;
  in a noisy room the stop listener transcribed every background voice while he spoke.
* **Fixed:** the model and its prompts are loaded in the background at start-up and kept for 30 minutes; the chat prompt is identical
  every time; one model call per sentence; the stop listener transcribes at most once every 1.2 s; the persona's list of abilities
  was out of date ("I can't check your system") and is corrected. Not yet timed in a live session.
* **Added:** Wi-Fi on/off (read back), joining a saved network by name, screen brightness (read, set, step), with phrasings and tests.
  Volume never goes above 100 ("volume 240" had set it to full), "by 40 points" is relative, and the log says why the volume keys were
  used when Windows' audio could not be reached.
* **Brain options put to her** (her choice, later): keep the local model; a smaller local model; Claude Haiku through the API for
  conversation only (fastest and best, but paid and no longer local-only); DeepSeek (cheap, but data stored in China and used for training).

**The college portal is set aside (her decision, future scope).** I had spent far too long on it without reporting, and she
called it off: "I do not want any attendance, any marks or anything from this." Removed: the `keyring` package and its five
dependencies (installed that day with her approval, nothing was ever stored in Windows Credential Manager), the page-reader helper,
the plan document, and her saved sample page (it was her Profile page and held personal details). The roadmap keeps two lines of
notes for later. Asking about attendance or marks now answers "the college portal is on hold for now".

**Space:** she asked to save as much space as possible. Tests are 0.2 MB and use no memory when JARVIS runs, so they stay (they are
how changes are checked without her voice). Cleared: pip's download cache (1.75 GB), the JARVIS screen's throw-away Chrome profile
(188 MB; Chrome is now started with flags that stop it filling up again), test caches. Left for her to decide: `Echo-shareable.zip`
(212 MB, her friend's project) and the spoken-line cache (69 MB, it makes ready-made lines instant).

**Lesson for me:** report findings early and in a few lines; do not build for hours on a plan she has not seen working.

## Phase 6 — eyes and hands (started 2026-11-14, branch `phase-6-screen-reading`)

**Part 1: reading the screen** (`jarvis/skills/screen.py`, nothing installed).
* The window in front is copied with plain Windows calls (0.1 s), read by Windows' built-in text reader through PowerShell
  (about 1 s; English only on this laptop), and the temporary picture is deleted at once, even if the reading fails.
* `main_text()` keeps what reads like sentences and drops menu words, tab titles, buttons, clocks and cut-off labels, using where
  each line sits (a browser's top strip is skipped). Checked live on a Chrome window: 25 lines found, 174 words kept.
* "Read this" reads about a hundred words, then offers the rest; "continue" and "stop" work as for briefings.
  "Summarise this" asks the local model for two sentences: **about 10 s warm, 20 s cold** on battery, the slowest thing JARVIS
  does. A faster brain would fix that (her decision, pending).
* Privacy: he looks only when asked; the log records the app and the word count, never the text; the JARVIS screen itself is
  never read and is not brought up.
* 20 phrasings tested; 8,634 quick tests pass. Not yet heard by her.

**Part 1, follow-up (2026-11-24): after her first live test.** She found three real faults and asked for a different behaviour.
* **He read his own screen.** Cause: a plain screen copy (BitBlt) takes whatever pixels are on top, so the JARVIS window and the
  terminal lying over Chrome were read instead of Chrome. Fix: the window is asked to paint itself (`PrintWindow`, full content),
  with the old copy only as a fallback if that comes back blank; and the JARVIS screen and the terminal are never chosen as a target.
  Asking for the terminal by name now gets "off limits for me" (new line `screen_private`).
* **Several windows confused him.** The target is now the window in front that is not protected, else the next one down the stack
  (a minimised window is skipped). A named app ("what's in WhatsApp") wins.
* **Reading words instead of understanding.** "What's on my screen", "read my screen", "summarise this", "what is this about" now
  mean *interpret*: the local model gets the kind of screen (chat, search, video, web page, other) and the text, and says in two
  sentences what it is about. For a chat the text is first turned into "you:" and "them:" lines from where each line sits (right
  side is hers), with the chat list, times and "last seen" noise removed. Only "word for word" and the like read the exact text.
* **Offer to explain.** After describing a search or page he asks "Would you like me to explain max pooling?". Yes: the local
  model writes a tutor-style explanation (definition, up to five steps, a small worked example, the point), shown on a sheet
  (`explain`, checked in the browser) and spoken in about a minute. No: dropped. Any other command is not swallowed. Only the topic
  goes to the model, never the screen text.
* Routing: "what's happening on my screen" no longer goes to the news; "what am I watching" stays the now-playing question;
  "what's on my screen" and "what am I looking at" moved from the windows list to the interpreter.
* **Limits, said plainly.** Interpreting takes about 10 s and an explanation about 25-30 s on the local 4B model. He cannot see
  pictures, so a chat's photos are not understood, and "who said what" is a guess from layout. The explanation is steps and a
  small example, not drawn diagrams or ChatGPT-style visuals; a faster, richer one needs a bigger brain (her decision, pending).
* 8,633 quick tests pass (screen tests rewritten: 75 cases for wordings, window choice, the offer and the answer flow).

**Part 3, WhatsApp (2026-11-24), built early because she asked for it after the first test.** Her wish: "analyse my WhatsApp" / "from how
many people do I have unread messages" / "give me analytics" says how many unread messages from how many people and groups and shows them;
"read it to me, what does he want" reads a chat; "tell him I'll do it later" types it into that chat, opens WhatsApp so she can see it,
asks, and sends only after a yes; no leaves it, "drop it" erases it, "replace it with ..." changes it.
* **Is it possible?** Yes, done the way a person does it: look at the WhatsApp window, click, type. No WhatsApp account, API or login is
  touched, nothing is installed (Windows' own text reader, `SendInput`, numpy/scipy that were already there).
* **Measured on her real window first** (printing only a masked layout and counts, no names or messages): the chat list is about 30% of
  the width, rows 95 px apart, the time at the right end of each name, the preview 30 px below, the unread badge under the time; the
  left rail's Chats icon carries a badge with the number of unread chats. Her theme is dark.
* **Windows' text reader cannot read a lone digit** (it answered "aaa" for a "2"), so the unread badges are found by colour (green blobs)
  and each number is read **by shape**: the digits are drawn with Windows' own Segoe UI font in a few sizes and weights and the badge is
  matched to them (10/10 on test digits; her live badge read as 2 with a clear margin). Tested on made-up badges in dark and light themes,
  1 to 3 digits and "99+".
* **Counting:** unread chats and messages come from the badges; person or group is guessed from the last message ("Sender: text" is a
  group); if the Chats icon says more chats are unread than are on screen, the list is scrolled down (bounded) and back. The reply says
  "at least" when a number could not be read and when only part of the list was seen.
* **Reading a chat:** the open chat's text is split into "you" (right side) and "them" (left side) by position; the "N unread messages"
  divider marks where the new ones start. Messages are read aloud (about 100 words, then "continue"). "Summarise" or "what is it about"
  uses the local model; the names and messages never leave the laptop.
* **Writing:** the chat is opened by clicking its row (or searching), checked by its header, the message is typed into the box **unsent**,
  WhatsApp is brought forward, and the message is read back. Enter is pressed only after a clear yes, only if the open chat is still the
  one the message was typed for. The message is typed as she said it (capital first letter, her punctuation).
* **Safety, in layers:** WhatsApp is brought to the front first; **before every single click or key the program in front is checked
  again** and everything stops if it is not WhatsApp; weak words ("right", "good", "and", "fine") never count as a yes; a new command
  leaves the draft unsent; nothing is sent to a chat she did not name; the log keeps only counts and message lengths.
* **A mistake of mine, said plainly:** while checking the keyboard code I ran two throwaway probes that typed into whichever window was in
  front without that guard. The probe's own test window had not kept the keyboard, so about 20 characters of test text ("Hello wörld"),
  and in one run Ctrl+A then Backspace, went into her Chrome window (a Chrome window). That is why the guard now checks before each
  key, why the real-keyboard test skips unless its own window holds the keyboard, and why the rule is in `CLAUDE.md`. She was told.
* **Not verified against the real app (honest):** the clicking and typing have been tested against a fake WhatsApp that reacts like the
  real one, and the Windows input call itself was proven with a harmless key; the first real send has not happened. Her first real test
  should be a chat with herself. The layout rules can break when WhatsApp updates.
* 9,019 quick tests pass (about 400 new: wording, layout, badges, names, the safety rules, whole conversations); 12 slow replays pass.

**Part 3, first live test (2026-11-24 evening).** She tried it on the real WhatsApp, and **the whole chain worked**: the unread overview
counted correctly (badges read live), a chat was opened and its new message read aloud, a reply was typed into the right chat, shown, and
**sent only after "Yes, go ahead"**; "summarise" gave a sensible gist; asking for the terminal said it is off limits. Her log showed nine rough
edges, all fixed the same evening (names and messages in her log are not copied here):
* **"What's in the terminal, Jarvis?" went to the chat model** (his name at the end broke the rule). His name at the end is now dropped for
  the screen and WhatsApp commands.
* **"What does the message say?"** after reading was not understood: now reads the chat again.
* **"Want to reply?" -> "Yes" -> "reply" typed the word "Reply".** A bare "reply", "say", "message" is now not a message (he asks again, three
  tries at most); "reply it's going good" and "tell him ..." are understood inside that answer.
* **After "No" the draft was left but "replace it with ..." no longer worked.** "No" now keeps the draft open for "replace it with ...", "drop
  it" and "yes"; anything else ends it quietly and the draft stays in the box.
* **"Write a message to <name> on WhatsApp"** became a message whose text was that sentence. A name alone now means "write to them": he asks
  "What should I say?" and the next words are the message. "Write a message, it's going good to <name>" finds the chat named at the end.
* **A double full stop in the read-back** ("good.. Send it?") and a typed full stop the chat does not need: the typed text loses a single
  trailing full stop; the voice adds one in the read-back only.
* **Speech-model quirks in typed text:** Title Case from the careful model ("It's Going Good") becomes a sentence; "its going" becomes "it's
  going"; "im", "dont", "cant" and similar get their apostrophes.
* **A test bug found on the way:** the fake WhatsApp's conversations were shared between tests, which had hidden the first bug above; now copied.
* Not ours to fix in code: "Yes, we did" heard for "Yes, read it", a stray "Thank you" in the room stopped him once, "Write" heard as "Right".
* 9,072 quick tests pass (about 450 for WhatsApp); 13 slow tests pass.

**Phase 6, second live test and timing logs (2026-11-25).** She asked where the seconds go, so every command now prints one `[timing]` line (terminal only): hearing, the
rules, any second opinion / rewrite / classifier, time to understand, chat first sentence and the model's first-word delay and speed, memory, speaking and total; reading
the screen prints its own split. Her long log showed: hearing 0.5-1.1 s; a second opinion adds 2-3.6 s on every sentence the rules miss; chat replies often
started in 7-13 s (was 1-3 s early on; cause not yet known: memory at 82-95 percent, or Ollama re-reading its prompt); one question ran three model calls in a row (35 s).
* **Fixed:** "what's my volume" was rewritten into "set the volume to 50" and changed it (now its own rule; a rewrite can never set a level she did not say; an unreadable
  level is said, no keys pressed; PowerShell's XML error wrapper no longer hides the real reason). "Tell me about my system" gives the status. "Stop / that's enough / never
  mind" cancels a pending question (profile, place). ChatGPT spellings and "cloud" for Claude; "on Chrome" ignored; "open Claude and start a new chat" is no WhatsApp command.
  WhatsApp: a search left typed is cleared before counting; WhatsApp is opened if it is not running; links are described ("an Instagram reel"), never read out; "send a message
  to <name>" asks what to say instead of typing a stray word, and "Which chat is it for?" now waits for the name; groups are recognised from more last-message shapes
  (four-word senders, phone numbers, "X added you", "messages to this group..."). "How many Chrome profiles are open" counts Chrome windows by profile name.
* **Diagnostics only (could not reproduce):** Settings not seen by "close settings" (Windows hides a parked Settings window; the log now lists what he can see), a lone "Jay"
  not waking him (the log prints what Whisper wrote), the volume read failure (real error now shown).
* **Limits said plainly:** he cannot see pictures ("2 images"); a group whose last line has no sender and no system wording still looks like a person.
* 9,245 quick tests pass. Not yet re-tried live; checklist: `docs/PHASE6_RETEST_CHECKLIST.md`.

**Third live test, same day (2026-11-25, evening).** Better than before. From her log (no names kept):
* **Volume cannot be read on her laptop:** the Windows audio class (MMDeviceEnumerator, 0x80040154 "class not registered") is missing from the registry, and the DLL
  will not supply it either, so no exact level can be read or set. He now remembers that and uses the volume keys at once (no slow PowerShell try each time); "what's my volume" says so.
* **Settings was invisible to "close settings":** the title "Settings" was on the skip list. Removed (parked Settings windows are cloaked and skipped anyway). "Close all
  Chrome profiles" means Chrome. A "close <app>" that matches nothing now gets the careful model's second opinion ("cities" for "settings").
* "Hey Jee" now wakes him. Screen reading of a web page or other window feeds the model 800 characters instead of 1,100 (it took 6-18 s; chat text stays 1,300).
* **Speed, as measured:** on battery with memory at 90-96 percent the model wrote 4-7 words a second (about 10 plugged in); chat replies took 10-21 s. The second opinion
  cost 2.2-4.9 s on most chat questions and helped on perhaps four in ten. Nothing else was sped up; a decision for her (see the summary).
* 9,249 quick tests pass.

## 2026-11-25: the online brain for plain chat (DeepSeek), behind a privacy gate

C asked for conversation and explaining to be answered faster, without anything private leaving the laptop. Email is paused on branch
`phase-6-email` (only her private contacts file `config/local_contacts.yaml` exists; her wish that he remember an unfinished email
draft, and edit it when she comes back with "change this / mention that", is noted for when email resumes).

* New `jarvis/cloud.py`: `CloudBrain` (DeepSeek's chat API through plain urllib, nothing installed) and `privacy_check`.
* Only `Brain.chat()` can use it. Screen reading, WhatsApp, email, files, system status, command rewriting, classifying, describing and
  explaining a screen topic never import it: they stay on the local model.
* The gate keeps a question local when it mentions her messages, mail, screen, files, accounts, "my ...", family, work, numbers,
  links, addresses, a name from her private contacts file, her home city, or needs her local time or battery.
* Only the persona prompt, earlier clean turns and the question are sent; never her name or the time/battery note.
* No key, switched off, a failure (it is not retried for a minute) or 8 s without an answer: the local model answers as before.
* The `[timing]` line says `brain: online` or `brain: local (why)`.
* Key: `config/local_deepseek.yaml` (gitignored) or the environment variable `DEEPSEEK_API_KEY`. Switch off: `llm.cloud.enabled: false`.
* 30 new tests (`tests/test_cloud.py`); 9,279 quick tests pass. Not yet tried live (needs her key).

### 2026-11-25 (later): her first live test of the online brain
* It worked: `[brain] ONLINE/LOCAL` lines show which brain answered; plain questions went online, "my ..." ones stayed local.
* The online brain now has its own system prompt (the same persona, but 4 to 6 sentences, core idea, how it works, one example, for
  explain/elaborate questions; `llm.cloud.max_reply_sentences: 6`, `max_tokens: 260`). The local persona is unchanged.
* WhatsApp overview said "at least 2 unread across 2 chats" when only one chat had one message. The number on the Chats icon is now a
  cross-check: more green badges than that number, and the weakest (unreadable first, then smallest) are dropped. A `[whatsapp]` terminal
  line now prints the icon's number and each badge's size (no names) so the next log shows exactly what was taken for a badge.
* Screen description sped up: the model reads 900 characters instead of 1,300 and writes at most 80 tokens (about 30 words), since
  its speed (4 to 7 words a second at 97 percent memory) is the limit, not the text reader.

## 2026-11-25: Phase 6 part 2, email (branch phase-6-email), built as a generic message composer

Built so the same core serves WhatsApp and Telegram later (only an adapter per app differs).

* `jarvis/compose.py` (channel-free): `Contacts` (her private file `config/local_contacts.yaml`: `name: email`, or one address per channel),
  `Draft` (kept in memory 30 minutes, with a `cloud_safe` flag), `clean_body`, `assemble`, and `parse_edit` (many wordings for "make it
  shorter", "also mention X", "I do not want that", "change the subject", "send it to Y instead", "open it in Gmail", "send it").
* `jarvis/router_compose.py`: "write / send / draft an email to X about / describing / saying ..." (about: a topic for the model; saying:
  her own words), with an optional Chrome profile. Checked early so words like "climate" are not taken for the weather.
* `jarvis/skills/email.py` (Gmail adapter): a compose link with recipient, subject and body, opened in the chosen Chrome profile (so that
  profile's Gmail account is the sender); send is Ctrl+Enter with the keyboard guard, only in a Chrome window whose title says Gmail/Compose.
* `jarvis/engine_mail.py` (a mixin of the engine): the draft, read-back, yes / no / drop / change flow, the profile question, audit entries
  without the words of the email. Nothing is sent without her spoken yes.
* **Who writes what:** for a bare general topic that passes the privacy check, only the topic is sent to DeepSeek, which writes the
  subject and body (tested live: 146 words, formal, plausible). The local model, the contact lookup, the greeting, the closing, opening
  Gmail and sending all stay on the laptop. Her own words, personal topics, and any draft that has had personal text added are written
  and changed by the local model only.
* New sheet `mail_draft` on the JARVIS screen; persona lines `mail_*`; tests/conftest.py makes sure no test ever uses her DeepSeek key.
* 9,520 or so quick tests pass. Not yet tried against her real Gmail. Checklist: `docs/EMAIL_TEST_CHECKLIST.md`.

### 2026-11-25 (later): the WhatsApp adapter of the composer
* "Send a message to X describing / explaining / summarising / outlining / regarding ..." (and "about how / why / what ...") makes the
  model write a short friendly message (`Brain.write_message(..., "whatsapp")`: 2 to 4 sentences, no subject; online brain for a bare
  general topic, local otherwise). The existing WhatsApp flow types it into the chat and asks for her yes. Her own words ("tell Sam
  I'll be late", "send a message to Sam about the notes") are untouched.
* "Make it shorter / longer / more formal / more casual / don't mention X" while a written message is typed: the same remembered draft is
  rewritten and typed again. "Replace it with ...", "add ...", "drop it", "no" keep working the old way and keep the draft in step.
* A contacts entry may give the WhatsApp chat name (`sam: {email: ..., whatsapp: "Sam Work"}`).
* Live check with DeepSeek: 45 to 51 word message from the bare topic. Telegram still needs its own adapter (not built).

### 2026-11-25 (evening): fixes from her first live test of the WhatsApp adapter
* "Send a message to X containing a good amount of information on ..." was typed word for word. Now "containing / with (detailed) information
  or details about / including / giving him an overview of" start a written message, in WhatsApp and email. Words such as "a good
  amount", "a lot of", "detailed", "comprehensive" make it long (chat 150 to 220 words, email 280 to 380; normal is 70 to 110 and 150 to 220).
* The answers were short because the prompts asked for 40 to 70 words. Longer by default now.
* A wrong, out-of-date answer (a 2025 date in 2026): the writer now gets today's date, and background facts for a bare general topic
  (`jarvis/skills/research.py`: Wikipedia, plus Google News headlines when the subject is current; only the topic is used, only after the
  privacy check). With no facts it is told to stay general and not state recent dates. It is also forbidden to invent personal
  anecdotes ("a friend sent me an article") in a message sent in her name.
* A long WhatsApp message is typed whole but read back briefly (its first sentence and its size) so he does not read 150 words aloud.

## 2026-11-28: standby ("go to sleep" / space bar), and DeepSeek for her own email content

* **Standby.** "Jarvis, go to sleep", "sleep", "let's sleep for now", "go back to sleep", "sleep mode" (and "stop listening") stop him
  at once: speech, listening and the follow-up window end. The space bar does the same while he is listening, thinking or talking
  (`jarvis/standby.py`: a fresh press, not Ctrl/Alt/Win+Space; ignored while he is asleep, so typing never matters; his own WhatsApp
  typing sends characters, not the space key). In standby nothing is written down: only the "Hey Jarvis" wake-word model can wake
  him (plain "Jarvis" / "J" and the "maybe" checks are off until then). `listen.space_to_sleep: true` in settings.yaml.
* **Her own email content goes to DeepSeek** (her request): "send an email to X saying I'm on leave from ... because ...", and "about my
  ..." topics, are written by the online brain as a complete formal email with every point, no word limit, no padding, nothing invented.
  Names from her contacts file, the recipient, email addresses and phone numbers are replaced by placeholders before sending and put
  back after (`compose.redact` / `restore`). Switch: `llm.cloud.email_text` (false = such emails stay local). WhatsApp: unchanged.
* **Edits with memory.** Each change is applied with her original request, every earlier change in order, and the current subject and
  body, so nothing she said is lost; the subject is updated when the change affects it. Live check: leave email, then "change the dates",
  then "also mention phone for emergencies": both changes kept, subject updated, closing sentence kept.
* Fixed: a real closing sentence ("Thank you for your understanding.") was being stripped as a sign-off.

## 2026-11-28 (later): fixes from her second live email test

* **Chat at once.** "How are you today?" took 15 s to be understood ("today" sent it through the second-opinion speech model and the
  local classifier) and was then kept local (time questions stayed local). Now a plain question or small talk that no rule claimed
  (`router.looks_like_chat`) goes straight to chat, and the date/time note (it has held no battery level for a while) may go to the
  online brain with the question.
* **A new email is a new email.** "Write an email to <another person> ..." while another draft waited was taken as "add this". A request that
  names a recipient now always starts a new draft (he says the earlier one is set aside).
* **No name given.** "Draft an email that I'll be on leave ..." / "send an email that ..." were not understood at all (the chat model
  even said it can't do emails: its capability list said "coming later"). Now he asks "Who should it go to?". The persona prompt lists
  email and WhatsApp.
* **Misheard name.** A misheard contact name: he now asks "Did you mean ...?" (by sound), never guesses. "Sending" heard for "saying" works.
* **Subject.** "Change the subject" was not understood; "make the subject shorter and to the point" was pasted in as the subject. A
  described subject is now written by the model from the email; a dictated one ("change the subject to project update") is used as is.
* **Shorter.** It barely shrank (the edit instructions also said "no word limit"). Now a word target (55 percent), a second firmer pass
  if still over by a quarter, and he says the new size ("from 485 words to 210").
* **Her name** is always under "Kind regards" (the name he calls her, or "sign my emails as ..." kept in config/local_email.yaml).
* **Profile asked once per draft; open then send.** After "open it in Gmail" the draft stays open for "send it" / "drop it", and send
  uses the page already open. "Gmail didn't come up in time": Chrome opens the link as a new TAB in an open window (same window
  handle), which was not looked for. The title change of that window now counts.
* **Dictation pauses.** While she dictates an email or message, a pause of up to 2.5 s (`listen.dictation_wait_s`) no longer ends it.

## 2026-11-28: Phase 7 begins (branch phase-7). Phase 6 merged into main and pushed.

* **ChatGPT and Claude.** "Open Claude" opens the Claude app (installed); "open Claude on my work profile" / "open Claude in Chrome"
  opens claude.ai in that profile (asking which when none is named). "Open ChatGPT" asks the profile; "on my personal profile" uses it.
  Other apps that are also websites (WhatsApp, Spotify, Teams, Outlook, Notion, Slack, Discord, Perplexity...) behave the same.
* **Auto-start (ON).** `jarvis/autostart.py` puts one file, JARVIS.cmd, in her Startup folder; it starts a minimised terminal running
  `--hud --startup` (waits 20 s, the screen ready but not opened). "Start with Windows" / "don't start with Windows" / "is auto start
  on" by voice; `python -m jarvis.autostart on|off|status`. A second copy refuses to start (a Windows named mutex), so starting him by
  hand while auto-start has him running just says so.
* **The screen.** The look before Phase 7 is kept in `design/classic-2026-11-28/` and the git tag `screen-classic-2026-11-28`. The
  violet / pink theme is gone. The J is now drawn as a technical J (square ends, a cut in the stem, a chamfered hook, hairline guides).
  Themes: CLASSIC (the old look with the new J), STARK (helmet-HUD hairlines and corner brackets, Bahnschrift), TRON (neon borders and
  grid), MISSION (a flat control-room console, amber headings, Cascadia Mono). Switch with the round button (its name is shown
  beside it) or "switch to the stark theme" / "next theme". Previews (made-up data): `design/theme-previews/`.
* Tests never read her private name file (`config/local_email.yaml`) either.
* **Speaker verification (code ready, model not yet downloaded).** `jarvis/speaker.py`: Kaldi-style filterbanks in numpy, the WeSpeaker
  ResNet34 voice model (26 MB, onnxruntime, local) turns speech into a voiceprint; `python -m jarvis.speaker enroll` records six
  sentences once and saves her voiceprint and a fitted threshold in `data/` (private). Then a command in another voice is ignored
  (`[speaker] not your voice (match 0.21, needs 0.40): ignored`); in the follow-up window he keeps listening for her, and stops the
  window after three other voices in a row. Sounds under a second ("yes", "no") always pass. Until the model and her voiceprint
  exist, everyone passes, as before. The model download was refused by this session's permission check, so it waits for her.

### 2026-11-28 (evening): five themes, each with its own layout and moving parts; a new theme picker
* C loved the themes and wants all of them, more creative. CLASSIC stays exactly as it is. Every other theme now places the panels
  differently (the side columns dissolve and each panel gets its own grid area) and has its own drawings and animations
  (`jarvis/hud/static/themes.js`, all original drawings):
  * **STARK**: an armour helmet display in Stark red and gold, an arc-reactor core (cool white-blue), an original helmet drawing with a
    glowing visor behind the orb, the vision curve at the screen edges, a sweeping scan line, target reticles that move and lock, a
    suit-status readout with live bars; the activity log is a wide comms strip along the bottom.
    (Iron Man's actual helmet and face are a protected character design, so the helmet is an original drawing.)
  * **TRON**: the orb up top, the panels as a row of light-walled cards; a perspective floor running to a glowing horizon, circuit
    traces with travelling data pulses (cyan and orange), light cycles crossing, light running along the panel edges.
  * **MISSION**: a flight-control room: three consoles across the top (CON 1-3), a big centre screen with a dotted world map, a ground
    track with a moving craft, an orbit with a satellite, a mission-elapsed clock (T+), a GO / NO-GO board, a scrolling status ticker.
  * **CHRISTMAS** (new): snow falling, a string of blinking lights, a wireframe tree with twinkling ornaments and a star (click it:
    the lights speed up, sparkles), three presents that open when clicked with a little message, a plate of cookies (click: bitten),
    Santa's sleigh and reindeer flying across every 45 seconds, snow on the panel tops.
* The round theme button (she found it unfinished) is replaced by a picker: the current theme's colours and name; it opens a list
  of all five with their colours and a few words each. Voice: "switch to the christmas theme".
* Fixed (all themes): in the activity log the time and the tag overlapped in the narrower theme fonts. The columns now size to their
  content; the top line fades instead of being cut.

## 2026-11-28 (night): speaking rhythm, and her calendars merged into one

* **Speaker verification: future scope** (C: "go to sleep" and the space bar cover background talk). The code stays, switched off
  (`speaker.enabled: false`); the 26 MB model was never downloaded. **Voice change: not wanted** (she is happy with this voice).
* **Speaking rhythm.** Sentences used to be joined with no breath and with whatever silence the voice engine left at their edges. Now
  each sentence's own silence is trimmed and a short pause is added that suits its end (about 0.26 s after a full stop, 0.34 s after a
  question, 0.48 s between passages), varied a little each time. `voice.rhythm` and `voice.pause_scale` in settings.yaml.
* **Calendar** (`jarvis/skills/calendar.py`, `router_calendar.py`, `engine_calendar.py`). Her calendars (university, personal, and a
  public festivals/holidays calendar) are read from each one's private iCal address in `config/local_calendar.yaml` (never committed;
  copies cached in cache/calendar/), merged into one, read-only. Our own iCal reader: repeating events (weekly classes with skipped
  dates, monthly by weekday, yearly birthdays including 29 February), time zones from the file, moved and cancelled events, events
  sorted into kinds (deadline, exam, class, meeting, appointment, birthday, festival, holiday, task). Nothing goes to the online brain.
  * "Tell me about my day": the all-day items (due today, birthdays, festivals), the timed ones with their times, the free stretches.
  * "What's on my calendar this week / in December", "describe / analyse my calendar", "how busy am I this week": per-day lists, or
    counts by kind, the busiest and the clear days, the holidays and festivals.
  * "When do I have a holiday next week", "festivals this month" (the whole month is scanned, and how many days are occupied),
    "any deadlines in the next 5 days", "any exams coming up", "whose birthday is this month"; none: the next one is named.
  * "Am I free tomorrow afternoon": the free stretches in that part of the day.
  * Every answer ends with a reminder of deadlines and exams in the next 5 days not already said.
  * The screen: a CALENDAR panel (the next seven days, today highlighted, items coloured by kind, "due soon" below) in all five
    themes, each in its own place; a calendar sheet with every day of the asked period.

### 2026-11-28 (late): her review of the themes: Tron removed, Stark and Christmas reworked, a click-through theme button
* **Tron removed** (she did not take to it). Four themes now: Classic, Stark, Mission, Christmas.
* **Theme button**: kept the look she liked (the colours and the name) but one click moves to the next theme; no menu.
* **Her own backdrop pictures**: `data/backgrounds/<theme>.jpg` (or .png / .webp; data/ is never committed) becomes that theme's backdrop,
  served only from that folder (`/bg/<theme>`, letters only). With a picture, the drawn scene steps aside; the animations, the decorated
  orb and the panels stay on top. This is how a realistic scene, or a picture of a character she likes, can be used: she supplies it, for
  her own screen. (JARVIS's drawings stay original; a known character's helmet or face is not drawn in code.)
* **Stark**: the weather panel no longer slides under the activity panel (at her 1915 x 1046 screen); the helmet drawing (original, red and
  gold, a glowing visor) now sits exactly round the orb; seven target reticles instead of three, moving every 2.6 s and locking; a
  second, vertical scan line; a faint gold grid.
* **Christmas**: bright instead of dark blue: a twilight sky, a big glowing moon with Santa's sleigh and reindeer crossing it, snowy hills
  and pines, drifting fog, a gingerbread house with glowing windows and fairy lights, a full decorated tree (layered boughs with snow,
  shiny baubles, twinkling lights, a star), a snowman, presents and cookies; a string of glowing bulbs along the top; the orb wrapped in
  a garland of twinkling lights with snow on top and a red bow; every panel with candy-cane edges, snow on top, holly and a bauble.
  The markets now have their own space (top right) above the headlines. Snow falls at two depths (big soft flakes up close).

### 2026-11-28 (evening): Christmas with her own picture
* Her picture is in `data/backgrounds/xmas.jpg` (private). The layout follows it: the left stays clear (Santa and the tree), the orb in
  the open sky, the panels on the right and along the snow at the bottom, in warm see-through glass with a soft white glow.
* The sleigh was being pushed by its reindeer: now the reindeer are in front, pulling, with reins, galloping legs, a gentle bob and a
  trail of stardust behind the sleigh.
* Real six-armed snowflakes (turning slowly, catching the light) among the soft specks; a frame of bulbs all round the screen and a
  row of bulbs on every panel; four-pointed sparkles appearing everywhere; a shooting star every few seconds; a snowball now and then
  that bursts into powder.
* University calendar: its secret address now reads, but held no events yet (the Classroom copy had not filled it at that time).

### 2026-11-28 (evening, later): Christmas glass and layout, Stark weather
* Christmas: the yellow glass is gone; clear icy glass (lightly frosted, darkened just enough to read) with a white glow that gently
  pulses round every panel and on the headings. System is small, in the top-left corner above Santa; the tree, Santa, the cottages
  and the lake are uncovered; weather sits beside the orb under the moon; markets and headlines on the right; the calendar along the snow.
* Stark: the weather panel now runs down to the activity panel (no gap); its forecast fills the lower part.

### 2026-11-28 (evening, later still): Christmas orb restored, System top-left, light coloured glass
* The orb had shrunk (its column was made narrower) and its labels crowded it: the layout of the version she liked is back, so the orb
  is its full size again. Lesson: never change the orb size or its column in this theme.
* System sits small in the top-left corner; every panel is very light glass in its own festive colour (mint, gold, soft red, snow
  white, pine green, gingerbread) with a matching soft glow and heading colour.
* Christmas: no WAKE / BRAIN / VOICE / LINK labels round the orb (the orb itself untouched); the weather panel is a small card (today
  only) just above the calendar; "the weather for the next 5 days" still opens the full forecast sheet.

### 2026-11-29: her first start with Windows
* The screen not opening at sign-in was by design (it opens only when asked). New setting `startup.open_screen` (false by default).
* "Open vision studio coach" was a mishearing: aliases added. After a failed open, just the app name opens it (it went to chat, where the
  online brain said "opening it" without opening anything); the online brain is now told it cannot do things and to say so.
* Auto-start does not change hearing: the same program, models and microphone; the first wake was other talk in the room.
* Themes by voice: "switch to the Christmas theme" (and every other theme) already worked. A theme that does not exist ("switch to the New
  Year theme", "diwali theme", "change the theme to ocean") gets a witty no that names the real ones (five rotating lines); "what themes do
  you have" lists them. Nothing on the screen changes for an unknown theme.

### 2026-11-29: hearing and many more wordings (her log: "it is not understanding")
* Hearing: the FAST speech model now gets hint words of her usual commands too (it had none: "switch to the Stark theme" came out
  "which to the stark team"); the second opinion weighs 5 candidate sentences (beam 5). New settings: `stt.fast_prompt`, `stt.careful_beam`.
* Theme slips understood: "which to the stark team", "which do the next theme", "which team do Christmas", "switch teams".
* System status in many wordings ("analyze my system", "is my laptop okay", "run diagnostics", "my laptop is slow", ...); calendar ("do I
  have anything today", "what's coming up", "how does my week look", "what's my next event" (new: the next event), "what deadlines do I have");
  news ("top stories"), markets ("how are the markets doing"), WhatsApp ("how many unread messages"), "wifi status", "connect to wifi",
  "lock", "date please", "how long to reach Delhi", "tell me what's on the screen", "standby". Email: "instead, send it to Rahul".
* 265 wordings are now tests (`tests/test_wordings.py`). Sleep stays limited to wordings with "sleep" / "standby" (her rule).
