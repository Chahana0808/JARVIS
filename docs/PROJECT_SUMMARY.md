# JARVIS: the project so far (summary written 2026-11-22, updated 2026-11-25)

A one-stop summary for C, and for any new chat that continues the work (**a new chat starts with `docs/START_HERE.md`**). The detailed diary is
`docs/JOURNAL.md`, the plan is `docs/ROADMAP.md`, how to run it is `README.md`. Private GitHub repository: `Chahana0808/JARVIS`.

## 1. What JARVIS is
A **local-only, free** voice assistant for C's Windows 11 laptop (Lenovo IdeaPad, 16 GB RAM, no graphics card). He listens for
"Hey Jarvis" (or "Jarvis", "J", "Hey J"), understands what she says, does it, answers in a calm, dry-witted British voice, and shows
it on an animated blue "film-style" screen.

How it works, in one line: *microphone -> wake word -> speech-to-text (Whisper) -> rules first, a small local language model second
-> a skill does the thing -> voice (Kokoro, "Lewis") and the screen reply.* No paid service, nothing leaves the laptop except
ordinary web requests (weather, news, market prices, maps).

## 2. The journey, in short
* **2026-11-11/12 Planning and Phase 0:** feasibility study, benchmarks of every model on her laptop, choices made (Whisper for
  hearing, Kokoro for the voice, Ollama with qwen3 4B as the brain, openWakeWord for the wake word). A friend's project ("Echo") was
  studied for ideas only (since deleted from the laptop).
* **Phase 1 (voice loop):** wake words, opening apps, time, date, battery, sums, conversation, goodbyes, a persona with nicknames.
* **Phase 2:** web searches on Google, YouTube, LinkedIn, Spotify and others in the Chrome profile she chooses (ten profiles, by
  number or name); trips and Google Maps.
* **Phase 3 (the screen):** weather with a trip verdict, a news digest with deep dives, market charts with a plain-language read,
  the animated blue screen. Her feedback shaped it: spoken answers became short summaries; "stop" and "continue".
* **Phase 4 (system control):** what is open, closing apps safely, laptop status, read-only settings, Bluetooth, Wi-Fi, volume,
  brightness, lock, folders. Then a polish round: pop-ups close by themselves; many ways of saying every command; the language
  model rewrites odd wordings so the rules can run them.
* **Speed round:** found why he felt slow (a cold language model took 18 s to answer), now warmed at start-up.
* **Phase 5 (college portal): set aside by C, future scope.** Everything installed for it was removed.
* **Housekeeping:** about 1.9 GB of caches and a friend's 212 MB zip deleted at her request.
* **Phase 6, part 1 (reading the screen):** built; her first live test (2026-11-22) found he read his own screen, picked the wrong
  window and read words instead of understanding. Fixed 2026-11-24: he now **interprets** the screen (two sentences) and offers to
  explain a searched topic.
* **Phase 6, part 3 (WhatsApp), built early at her request on 2026-11-24:** "analyse my WhatsApp" gives unread counts by person and
  group, reads a chat aloud, and writes a reply that is typed into the chat and sent **only after her spoken yes** (no, drop it and
  replace it with... also work). **Tried live once the same evening: it worked end to end** (overview, reading, typing, sending after her yes); nine rough edges from her log were fixed; waiting for her wider test together with part 1. Email (part 2) is next, after her test.

## 3. Phases at a glance
| Phase | What | Status |
|---|---|---|
| 0 | Setup, benchmarks, choices | Done |
| 1 | Voice loop, apps, time/date/battery/sums, chat, goodbyes, wake words | Done, live-tested |
| 2 | Web searches in a chosen Chrome profile, trips and maps | Done, live-tested |
| 3 | Weather, news, markets and the animated screen | Done, accepted |
| 4 | System control, stop/continue, aliases, speed, Wi-Fi and brightness | Done, accepted (Wi-Fi/brightness switching not yet tried live) |
| 5 | College portal | **Set aside by C (future scope)** |
| 6 | Eyes and hands | Part 1 (understand the screen) and part 3 (WhatsApp: unread overview, read, reply with confirmation) built on branch `phase-6-screen-reading`, **awaiting her live test**. Part 2 (email drafts) is next, not started |
| 7 | Polish: denser screen, natural voice, auto-start, calendar, speaker verification, voice choice | Not started |

## 4. What JARVIS can do today
Everything below also works with many wordings ("turn off the Bluetooth" = "turn Bluetooth off" = "bluetooth off"), with or without
"okay", "can you", "please".

**Everyday**
* Open apps and websites by name, several at once ("open WhatsApp, LinkedIn and Spotify"); open folders in File Explorer
  ("open the Pictures folder", "open downloads", "C drive").
* Time (also in other cities and countries), date, battery, arithmetic ("what's 20 percent of 150"), "do it again".
* Conversation with a British-butler personality (short answers, uses her name only sometimes); "what can you do?"; goodbyes,
  goodnight, "go to sleep", guest mode (no nicknames).

**Searching and travel**
* "Search X", "open YouTube and search X", "search X on LinkedIn", Spotify searches inside the Spotify app; he asks which Chrome profile
  (you answer "second one" or a name), or opens a site in a fixed profile.
* "How long does it take to get to Goa?": distance and times by car, bike, on foot and by plane, then Google Maps. Misheard place
  names are repaired.

**Briefings (with the screen)**
* **Weather:** today or 5 days, "will it rain in Goa this weekend", "can I plan a trip?" (green/amber/red per day).
* **News:** "what's the news" is a short spoken summary (about 40 s) of world, India, politics, technology, business and sports from
  publishers' own feeds, newest first, with every story on screen. "Tell me more about the second one" or "what happened with IBM"
  reads the article and other outlets' coverage.
* **Markets:** Nifty, Sensex and her watchlist as charts (1M/3M/6M) with a spoken and written technical read (trend, RSI, levels);
  "how about Apple?" looks up any company. A technical read, never financial advice.
* **"Stop"** (also "that's enough", "I'm done", "thank you Jarvis", the red STOP button, Esc) and **"continue"** to resume.

**Her laptop**
* What is open, which window is in front, which video or song is playing (from window titles).
* Close one app, several, the one in front, or everything. Only the terminal JARVIS runs in and his own screen are protected; an app
  that looks busy (not responding, heavy, running a command) gets "do you still want me to close it?"; "close everything" asks first.
* Storage, memory, processor, battery; read-only questions about internet and Wi-Fi name, energy saver, hotspot, night light,
  airplane mode, Bluetooth state.
* Switch Bluetooth and Wi-Fi on/off (read back from Windows), join a saved Wi-Fi by name, volume (set, up, down, mute), screen
  brightness, **lock the screen** (the only thing he does to the display).
* "Show me your screen / where are you" brings his animated screen to the front.
* **What's on my screen / read my screen / summarise this** (Phase 6 part 1, on its branch): he picks the right window (never his
  own screen or the terminal), and says in two sentences what it is about; after a Google search he offers to explain the topic
  (a tutor-style sheet). "Word for word" gives the exact text. Untested by her since the fixes.
* **WhatsApp** (Phase 6 part 3, on its branch, untested by her): "analyse my WhatsApp", "how many unread messages", "who messaged
  me" count unread messages by person and group (shown on the screen) and offer to read them; "read Sam's messages", "what does he
  want" read a chat; "tell him I'll do it later" types it into the chat, opens WhatsApp for her to see it, reads it back and sends
  **only after a spoken yes**. "No" leaves it unsent, "drop it" erases it, "replace it with ..." changes it.

**The screen:** an animated blue Iron-Man-style display: a glowing orb that shows listening/thinking/speaking, radar and data
streams, live system rings, weather, markets, headlines and an activity log. Sheets pop up for each answer and **leave by
themselves** after he has spoken. Fonts Orbitron and Rajdhani are bundled.

## 5. Where JARVIS fails or needs improvement (honest list, most important first)
1. **Speed.** A warm answer takes 2 to 3 s (the local model writes about 10 words a second on her laptop); a cold start was 18 s
   (now warmed in the background); "summarise this" takes about 10 s. On battery everything is slower, and when her memory is nearly
   full (it reached 95 percent with Chrome, Claude and WhatsApp open) it is slower still. **Her decision is pending on the brain**:
   keep local, a smaller local model, or a cloud model for chat only (Claude Haiku is my recommendation; it is paid and not local).
2. **Hearing.** Whisper often mishears names, search words and "Jarvis"; the follow-up window (8 s after a reply) picks up
   background voices and videos and answers them ("Hey Douglas", "Which are this?"). A headset helps; a stricter follow-up window or
   speaker recognition (Phase 7) would fix it.
3. **"Stop" is good, not perfect.** It needs no shouting now and understands meaning, but a laptop-speaker echo cannot be fully
   separated from her voice without proper echo cancellation (tried and dropped: no reliable timing from her sound driver); ambient
   "thank you" can stop him by mistake. Tune `interrupt.margin` in `config/settings.yaml`.
4. **The voice is not human.** Kokoro "Lewis" sounds flat with odd pauses and the replies are not "flowy". Natural delivery and a
   choice of voice are Phase 7.
5. **The chat brain is small.** The local 4B model gives short, sometimes odd or wrong answers; it also sometimes claims it cannot do
   something it can. Anything factual should come from a skill, not from chat.
6. **Not tried live yet:** Wi-Fi on/off and joining, brightness switching, reading the screen, and whether Windows' audio API can
   read the volume on her laptop (the log showed it used the volume keys for up/down/mute; the reason is now logged). Night-light
   and hotspot reading are unverified against her real settings.
7. **Missing on purpose or for later:** Calculator keypresses (typing into the real Calculator); shut down, restart (they say "on my
   list"); email drafts (Phase 6 part 2); calendar; auto-start with Windows; the college portal (shelved).
7a. **WhatsApp limits (new, untested live):** he sees only text and the green unread badges, never pictures, so photos in a chat
   are not understood; "who is a group" is a guess from the last message ("Sender: text"); muted chats (grey badge) are not counted;
   only the chats on screen are counted, with a scroll down when the Chats icon says more are unread; the chat list layout was
   measured on her laptop (dark theme, 1920 pixels wide) and a WhatsApp update can break the clicking; a message is typed exactly
   as she said it (capital first letter). The typing and clicking has been proven only against a fake WhatsApp and Windows' own
   input call; **the first real send should be tried on a chat with herself.**
8. **Fragile by nature:** Google News link decoding is unofficial and can break (falls back to summaries); market data comes from
   Yahoo and is sometimes stale for a symbol; reading the screen sees only visible English text; app-name matching can miss unusual
   names.
9. **The screen** is good but plain compared with her wish for a "denser, more technical" display; the violet theme is unpolished
   and may be dropped; the layout was verified by measurement and a 1024-pixel preview rather than on her full-size screen.
10. **Understanding wordings.** Rules cover about 600 phrasings x 15 paddings; the language-model rewrite caught 21 of 24 odd
    paraphrases in a live try but adds about a second and can guess wrong (it is never allowed to close everything or open apps).
11. **How I work (lessons):** report findings early and briefly; no hours-long builds without a check-in; keep disk and memory low
    (no unneeded installs, clear caches). Tests are about 9,070 quick checks plus 13 slow ones (12 replays of her recorded voice and one real-keyboard check) and use no
    memory when JARVIS runs; they are how changes are verified without her voice.

## 6. Decisions waiting for C
* **The brain** (item 1 above).
* Whether she has tested screen understanding and WhatsApp (`docs/PHASE6_CHECKLIST.md`) and wants them merged into `main`.
* Whether to go on to **Phase 6 part 2 (email)**: she said email comes after this test. **Nothing moves to the next phase until she
  clearly says so.** The hybrid brain was evaluated and she said **not now**.
* Later: the second colour theme, a new voice, whether to bring the college portal back.

## 7. Rules we agreed (the working agreements)
* Everything is written in `docs/JOURNAL.md`; commits go to the **private** GitHub repo; secrets, recordings, logs, models and her
  personal data stay out of git (the `.gitignore` is audited before every commit).
* Local-only and free: no paid service without her yes; ask before installing, downloading or changing Windows settings.
* Passwords never go through chat. Anything outward-facing (sending email or a message, closing apps) needs her spoken yes.
* `main` = accepted work; one branch per phase; merged with `--no-ff` after she accepts. Phases end with her live test.
* Every feature: a short spoken summary, a screen sheet that closes itself, many tested wordings, a journal entry.
* Short turns; tell her what was found as soon as it is known.

## 8. If we start a new chat (what carries over)
A new chat does **not** remember our conversation. It starts with: (1) the saved memory notes (`MEMORY.md` and its files: her
preferences, the rules above, the current state), (2) `CLAUDE.md` in the project folder, which points to `docs/START_HERE.md` and this file, and
(3) the code, `docs/JOURNAL.md`, `docs/ROADMAP.md` and the git history. Together that is enough to continue without losing anything that matters.
To resume, open the new chat in `C:\VSCodes\Soul_Projects\JARVIS` and say: **"Read docs/START_HERE.md and follow it. Then ask me how my Phase 6
test went. Do not start any new phase until I say so."** (`docs/START_HERE.md` also lists which document holds what.)

## 9. Architecture: how JARVIS is built and where your command goes

*(A prettier, colour version of the main diagrams is `docs/architecture.html`. Open it in Chrome.)*

### 9.1 The whole system on one page
```
   YOU speak                                                                       YOU hear and see
      |                                                                                  ^
      v                                                                                  |
+---------------+    +-----------------+    +------------------+    +-----------------------------------+
| 1. EARS       |    | 2. UNDERSTAND   |    | 3. DO            |    | 4. REPLY                          |
|               |    |                 |    |                  |    |                                   |
| microphone    |    | RULES  (fast,   |    | SKILLS           |    | WORDS : ready-made lines, or the  |
| wake word     |--->|  free, exact)   |--->|  open apps       |--->|         language model's reply    |
| voice detect. |    | LLM REWRITE     |    |  search + maps   |    | VOICE : Kokoro "Lewis" -> speaker |
| speech->text  |    |  ("say it       |    |  weather / news  |    | SCREEN: animated blue screen      |
|               |    |   another way") |    |  / markets       |    |         (a local web page shown   |
|  audio_in.py  |    | LLM CHAT        |    |  system control  |    |          in a Chrome app window)   |
|  wake.py      |    |                 |    |  read the screen |    |                                   |
|  listen.py    |    |  engine.py      |    |  jarvis/skills/  |    |  speak.py  persona.py  hud/       |
|  stt.py       |    |  router*.py     |    |                  |    |                                   |
|               |    |  llm.py         |    |                  |    |  interrupt.py = "stop" listener   |
+-------+-------+    +--------+--------+    +---------+--------+    +-----------------------------------+
        |                     |                       |
        v                     v                       v
  speech models         OLLAMA (a separate      WINDOWS itself (ctypes, PowerShell,
  (Whisper, wake        program on this         WMI, netsh), CHROME, and a few public
   word, VAD) run       laptop) running the     web look-ups (weather, news, share
   inside Python        qwen3 4B model          prices, maps)
```
**Everything runs on your laptop.** The only things that go out to the internet are plain look-ups for weather, news, share prices,
place names and maps. Your voice, your commands and your conversation never leave the machine.

### 9.2 Every component, in layers (what, which file, which model or library)
```
LAYER                 COMPONENT                  FILE                         MODEL / LIBRARY USED
--------------------  -------------------------  ---------------------------  ----------------------------------------
HEARING               Microphone input           jarvis/audio_in.py           sounddevice (80 ms chunks, 16 kHz)
                      Wake word "Hey Jarvis"     jarvis/wake.py               openWakeWord (hey_jarvis model, ONNX)
                      "Jarvis"/"J" name check    jarvis/wake.py               Whisper tiny.en (checks short sentences)
                      Where speech starts/ends   jarvis/listen.py             Silero VAD (ONNX, onnxruntime)
                      Speech to text             jarvis/stt.py                faster-whisper (CTranslate2): base.en first,
                                                                              small.en second opinion, tiny.en for checks
--------------------  -------------------------  ---------------------------  ----------------------------------------
UNDERSTANDING         The main loop + decisions  jarvis/engine.py             plain Python (threads, queues)
                      Rules: sentence -> command jarvis/router.py             regular expressions + RapidFuzz (fuzzy match)
                      Rules for system control   jarvis/router_system.py      regular expressions
                      "Say it another way"       jarvis/llm.py (rewrite)      Ollama + qwen3 4B (JSON answer)
                      Conversation               jarvis/llm.py (chat)         Ollama + qwen3 4B
                      Summaries of screen text   jarvis/llm.py (summarise)    Ollama + qwen3 4B
                      Personality + ready lines  jarvis/persona.py            config/persona.yaml (PyYAML)
--------------------  -------------------------  ---------------------------  ----------------------------------------
DOING (skills)        Open apps and websites     skills/apps.py, web.py       Start-menu list + config/apps.yaml, RapidFuzz
                      Chrome profiles            skills/chrome.py             reads Chrome's own profile list
                      Trips and maps             skills/travel.py             Open-Meteo place search; Google Maps link
                      Weather                    skills/weather.py            Open-Meteo (free web service)
                      News                       skills/news.py, article.py   publishers' RSS feeds, Google News search
                      Markets                    skills/markets.py            Yahoo Finance (free web service)
                      Weather+news+markets glue  skills/briefings.py          builds what is shown and what is said
                      Time, date, battery, sums  skills/basics.py, maths.py   psutil, Python
                      Time in other cities       skills/timezones.py          Python datetime + a table of places
                      System control             skills/system.py             ctypes (Windows), PowerShell (Bluetooth, Wi-Fi,
                                                                              hotspot, volume), WMI (brightness), netsh, psutil
                      Folders in Explorer        skills/folders.py            Windows shell shortcuts
                      Read the screen            skills/screen.py             Windows screen copy (GDI) + Windows' built-in
                                                                              text reader (Windows.Media.Ocr) via PowerShell
--------------------  -------------------------  ---------------------------  ----------------------------------------
REPLYING              The voice                  jarvis/speak.py              Kokoro v1.0 (kokoro-onnx + onnxruntime),
                                                                              voice "bm_lewis", played with sounddevice
                      Stop listener              jarvis/interrupt.py          Silero VAD + Whisper tiny.en + an echo model
                      The screen (server)        jarvis/hud/server.py         Python http.server; Server-Sent Events
                      The screen (page)          jarvis/hud/static/           HTML + CSS + plain JavaScript, canvas;
                                                                              fonts Orbitron and Rajdhani
                      Bring the screen forward   jarvis/hud/window.py         ctypes (Windows)
                      Action log                 jarvis/audit.py              logs/audit.jsonl (one line per command)
--------------------  -------------------------  ---------------------------  ----------------------------------------
SETTINGS              Everything you can edit    config/*.yaml                settings, persona, apps, sites, chrome,
                                                                              briefings, system (+ private local_*.yaml)
```

### 9.3 Which model does what (and what each costs)
| Job | Model | Size on disk | Runs where | Typical speed on your laptop |
|---|---|---|---|---|
| Wake word "Hey Jarvis" | openWakeWord `hey_jarvis_v0.1` (+ melspectrogram, embedding models) | a few MB | inside Python (onnxruntime) | always on, tiny processor use |
| Is someone speaking? | Silero VAD (two copies: one for commands, one for the stop listener) | 2 MB | inside Python (onnxruntime) | instant |
| Hear every command | Whisper **base.en** via faster-whisper | 141 MB | inside Python (CTranslate2, 8 threads) | about 0.8 s |
| Second opinion / names / searches | Whisper **small.en** | 464 MB (loaded only when needed) | inside Python | about 2.4 s |
| Wake and "stop" checks | Whisper **tiny.en** | 75 MB | inside Python | about 0.4 s |
| **The brain** | **qwen3:4b-instruct-2507, 4-bit (q4_K_M)** through **Ollama** | 2.4 GB (2.7 GB in memory) | a separate program, Ollama, on this laptop (`127.0.0.1:11434`) | writes about 10 words a second; 2 to 3 s per reply warm, about 18 s if it had to start cold |
| The voice | Kokoro v1.0 (int8) + voice pack, voice `bm_lewis` | 88 MB + 27 MB | inside Python (onnxruntime) | faster than real time, so it can be prepared while he talks |
| Reading text off the screen | Windows' own text reader (English) | built into Windows | Windows | about 1 s |

**The language model (the "LLM") is qwen3 4B, run locally by Ollama.** It does exactly four jobs: (1) *chat* in his personality (two
short sentences), (2) *say it another way*: turn an oddly worded request into one of 30 exact commands that the rules then run,
(3) the old *classifier* for time/date/battery/goodbye hints and "open ..." requests, (4) *summarise* screen text in two sentences.
It never decides facts, numbers or actions on its own: skills compute those. It is loaded and warmed in the background when JARVIS
starts and kept in memory for 30 minutes (`llm.keep_alive`).

### 9.4 The journey of one spoken command
```
 you: "Hey Jarvis, close Calculator"
  |
  | 1. HEAR          microphone -> audio_in.py -> 80 ms chunks, always flowing
  v
  | 2. WAKE          wake.py: openWakeWord scores each chunk for "Hey Jarvis"           instant
  v                  (score 0.5+ wakes him; 0.15-0.5 is double-checked by Whisper tiny.en)
  | 3. RECORD        listen.py: Silero VAD finds where you start and stop talking
  v
  | 4. TRANSCRIBE    stt.py: Whisper base.en turns the audio into text                   ~0.8 s
  v                  "Close calculator."
  | 5. UNDERSTAND    engine.handle(): rules first (router.py / router_system.py)         instant
  v                  -> Command(close_apps, names=["calculator"])      (see 9.5 for the full ladder)
  | 6. DECIDE        engine._close_request(): find the window, protected? busy? needs a yes?
  v
  | 7. DO            skills/system.py: ask the window to close (WM_CLOSE, like pressing the x)
  v
  | 8. WORDS         persona.py picks one of several ready-made lines: "Calculator closed."
  v
  | 9. SPEAK         speak.py: Kokoro makes the audio, the Player streams it to the speaker
  v                  interrupt.py listens for "stop" while he talks
  | 10. SHOW         hud/server.py sends events to the screen; a sheet draws, then leaves by itself
  v
  | 11. LOG          audit.py appends one line to logs/audit.jsonl (what was heard, understood, said)
  v
  | 12. AGAIN?       an 8-second follow-up window: talk again without the wake word
```

### 9.5 How he decides what you meant: the understanding ladder
Every sentence goes down this ladder and stops at the first step that understands it (`engine.handle()`):
```
  a sentence arrives (already turned into text)
        |
        v
  [A] Is he waiting for an answer?  (which Chrome profile? close these apps? yes/no?)  --yes--> treat it as that answer
        |no
        v
  [B] RULES (router.py, router_system.py): regular expressions, instant, free, exact
        | covers: quit/sleep/stop/continue/again, goodbyes, open apps and folders, searches, trips, weather, news,
        | markets, time/date/battery/sums, show the screen, read/summarise the screen, what's open, close apps,
        | status, Bluetooth, Wi-Fi, volume, brightness, lock, settings questions ... (about 600 phrasings x 15 paddings tested)
        |no match
        v
  [C] FOLLOW-UPS: "tell me more about the second one", "how about Apple?", "can I plan a trip?"  (uses what was just shown)
        |no
        v
  [D] SECOND OPINION: re-listen with the bigger Whisper (small.en, 2.4 s) and try the rules again
        |    (also used to double-check app names and search words, because they are often misheard)
        |no
        v
  [E] "SAY IT ANOTHER WAY" (only if it sounds like a request): the LLM rewrites it as a known command; the RULES run that
        |    safeguards: never "close everything", never opens apps or searches this way
        |nothing
        v
  [F] CLASSIFIER (only for time/date/battery/goodbye hints and "open ..."): the LLM names the intent
        |no
        v
  [G] CHAT: the LLM answers in his personality (two short sentences), streamed to the voice as it is written
```
Steps A to D are free and fast. E to G use the brain (about 1 s for E, 2 to 3 s for G).

### 9.6 What runs at the same time while he talks
```
  MAIN THREAD (engine)        decides, runs the skill, hands the reply to the voice
  VOICE THREAD (Kokoro)       prepares the NEXT sentence while the current one plays (so there are no gaps)
  SOUND-CARD THREAD           pulls audio from the Player queue; records how loud he is (used to tell his echo from you)
  STOP-LISTENER THREAD        reads the microphone, Silero VAD, Whisper tiny.en, echo model: "stop" / "that's enough" / "I'm done"
  SCREEN SERVER THREADS       tiny web server on 127.0.0.1:8765: pushes events to the screen (Server-Sent Events)
  SCREEN (Chrome window)      the page draws the orb, sheets and charts; its STOP button and Esc call back into JARVIS
  SYSTEM SAMPLER THREAD       every 2 s publishes processor, memory and battery to the screen's rings
  OLLAMA (separate program)   holds the qwen3 model in memory; answers when JARVIS asks
  WARM-UP THREAD (at start)   loads the model and reads its fixed prompts once, so the first answer is not 18 s
```

### 9.7 Where the information comes from
```
  inside the laptop                          the internet (plain look-ups only, nothing personal sent)
  -----------------                          ---------------------------------------------------------
  Windows (windows, volume, Bluetooth,       api.open-meteo.com ........ weather and place search
   Wi-Fi, brightness, battery, folders)      publishers' RSS feeds ...... BBC, The Verge, TechCrunch, NDTV, The Hindu,
  Chrome (your 10 profiles)                    Times of India, Indian Express, Al Jazeera, Mint, Economic Times, ESPNcricinfo
  Ollama (the brain)                         news.google.com ........... news search for other subjects
  your config files and logs                 query1.finance.yahoo.com .. share prices and company search
                                             google.com/maps ........... the route page, opened in your own Chrome profile
```

### 9.8 The safety layers (why he does not do something silly)
* **Rules before the brain:** anything that does something is decided by exact rules or by rules re-checking the brain's rewrite.
* **Tiers:** 0 = only reads or answers; 1 = a reversible action you asked for; 2 = needs your spoken "yes" ("close everything").
* **Closing apps:** polite close only (never a kill); the terminal JARVIS runs in and his own screen are protected; a busy app gets a
  second "still close it?"; an app showing "save changes?" is reported, not forced.
* **Read back before claiming:** Bluetooth and Wi-Fi are switched, then read from Windows again before he says "done".
* **Limits on purpose:** lock is the only thing he does to the display; settings other than Bluetooth, Wi-Fi, volume and brightness
  are read-only; volume never goes above 100.
* **Privacy:** the screen reader looks only when asked and deletes its picture at once; the log keeps what was heard and done but
  never screen text (for WhatsApp: only counts and message lengths, never a name or a message); the language model that understands
  a chat is the local one; no passwords exist anywhere in the project; secrets, recordings, logs and models are kept out of git.
* **Keyboard and mouse (WhatsApp):** used only inside WhatsApp, which is brought to the front first; **before every single click
  or key the program in front is checked again** and everything stops if it is not WhatsApp; Enter is pressed only after her spoken
  yes, only if the open chat is still the one the message was typed for; weak words ("right", "good", "and") never count as a yes;
  a new command in the middle leaves the draft unsent.

### 9.9 The libraries (installed in `.venv`), and what each is for
| Library | Version | What it is for |
|---|---|---|
| faster-whisper (+ ctranslate2) | 1.2.1 (4.9.0) | speech to text (Whisper models, fast on CPU) |
| kokoro-onnx | 0.6.1 | the voice (text to speech) |
| onnxruntime | 1.31.1 | runs the ONNX models: Kokoro, openWakeWord, Silero VAD |
| openwakeword | 0.6.0 | the "Hey Jarvis" wake word |
| sounddevice, soundfile | 0.5.6, 0.14.0 | microphone input, speaker output, reading and writing audio files |
| numpy, scipy | 2.5.4, 1.18.1 | audio arithmetic, resampling |
| ollama (Python client) | 0.6.3 | talks to the Ollama program that runs the brain |
| psutil | 7.2.2 | battery, memory, processor, processes |
| PyYAML | 6.0.3 | reads the `config/*.yaml` files |
| RapidFuzz | 3.14.6 | fuzzy matching of app, place and profile names |
| pytest | 9.2.0 | the automatic checks |
| *Python standard library* | 3.12 | urllib (web look-ups), http.server (the screen), threading, ctypes (Windows calls), subprocess (PowerShell, netsh), re, json, xml, html, concurrent.futures |

Programs outside Python: **Ollama** (runs the brain), **Google Chrome** (your profiles, and the window that shows the JARVIS screen),
**PowerShell** (Windows radios, audio, OCR), Windows APIs (user32, gdi32, dwmapi, kernel32, WMI, the registry, netsh).
The screen's front end is plain JavaScript, CSS and HTML: no frameworks.

### 9.10 File by file
| File | Lines | What it does |
|---|---|---|
| `jarvis/__main__.py` | 110 | starts JARVIS (`python -m jarvis`, options `--hud`, `--type`, `--dry-run` ...) |
| `jarvis/engine.py` | 1,974 | **the heart**: the listen loop, the understanding ladder, running skills, briefings, confirmations, closing apps, understanding the screen, the WhatsApp conversations |
| `jarvis/router.py` | 733 | the rules for everyday commands, cleaning of what was heard, wake-word spellings, goodbyes |
| `jarvis/router_system.py` | 352 | the rules for system control, the screen, folders, reading the screen (many wordings) |
| `jarvis/llm.py` | 352 | the brain's four jobs (chat, rewrite, classify, summarise), warm-up |
| `jarvis/persona.py` | 180 | his personality: lines with variations, when to use your name |
| `jarvis/wake.py` | 192 | the three ways of waking him |
| `jarvis/listen.py` | 105 | recording one command (voice detector) |
| `jarvis/audio_in.py` | 105 | the microphone (and WAV files for tests) |
| `jarvis/stt.py` | 68 | Whisper: fast, careful, verify |
| `jarvis/speak.py` | 314 | the voice and the sound player (gapless, can stop at once) |
| `jarvis/interrupt.py` | 253 | listening for "stop" while he talks |
| `jarvis/audit.py`, `settings.py` | 35, 52 | the action log; reading the settings |
| `jarvis/skills/system.py` | 751 | windows, closing, status, settings, Bluetooth, Wi-Fi, volume, brightness, lock |
| `jarvis/skills/news.py`, `article.py` | 378, 115 | feeds, ranking, merging the same story, reading articles |
| `jarvis/skills/markets.py` | 309 | prices, averages, RSI, plain-language read |
| `jarvis/skills/briefings.py` | 270 | weather + news + markets: screen data and the short spoken script |
| `jarvis/skills/screen.py` | 313 | capture a window (the window paints itself, so nothing on top is in the picture), read its text, pick the prose, turn a chat into you/them lines |
| `jarvis/skills/whatsapp.py` | 692 | WhatsApp: the unread badges read by shape, the chat list and open chat read from where text sits, name matching, the Messenger (look, open, read, type a draft, send) with its safety checks |
| `jarvis/skills/hands.py` | 207 | keyboard and mouse through Windows' SendInput, with a per-keystroke check that the right program has the keyboard; a pretend version for tests |
| `jarvis/router_whatsapp.py` | 266 | the many ways of asking about WhatsApp, reading a chat, writing to someone, and the short forms ("what does he want", "tell him ...") |
| `jarvis/skills/apps.py`, `web.py`, `chrome.py` | 205, 77, 185 | apps, search addresses, Chrome profiles |
| `jarvis/skills/travel.py`, `weather.py`, `timezones.py` | 158, 131, 116 | trips and maps, forecast, other cities' time |
| `jarvis/skills/basics.py`, `maths.py`, `folders.py` | 144, 120, 56 | time/date/battery, sums, folders |
| `jarvis/hud/server.py`, `window.py`, `sample.py` | 225, 74, 202 | the screen's server, bringing it forward, demo data |
| `jarvis/hud/static/` | 1,376 | `index.html`, `hud.js` (orb, events, sheets), `sheets.js` (news, markets), `system.js` (system sheets), `hud.css`, fonts |
| `config/` | | `settings.yaml` (models, timings, screen), `persona.yaml` (every ready-made line), `apps.yaml`, `sites.yaml`, `chrome.yaml`, `briefings.yaml`, `system.yaml`; `local_*.yaml` are private |
| `tests/` | 5,969 | 19 test files: phrasings, router, system, screen, WhatsApp (about 450 checks), stop listener, briefings, pipeline replays of your recorded voice |
| `scripts/` | | Phase 0 benchmarks and recorders (microphone test, speech and wake-word comparisons) |
| `docs/` | | `START_HERE.md` (new-chat handoff), `JOURNAL.md` (diary), `ROADMAP.md`, `PROJECT_SUMMARY.md` (this file), `UI_DESIGN_BRIEF.md`, live-test checklists, `architecture.html` |
| `models/`, `cache/`, `data/`, `logs/` | | downloaded models (800 MB speech + the Ollama store 2.4 GB elsewhere), spoken-line cache, working files, `audit.jsonl`: all kept out of git |

### 9.11 Three commands, traced
1. **"What's the weather in Goa this weekend?"** -> wake -> base.en -> **rules** (`parse_weather`: place Goa, weekend, rain) ->
   `briefings.weather()` asks Open-Meteo for the place and the forecast -> the screen gets the forecast sheet; one short spoken
   answer (`weather.spoken`) -> Kokoro -> speaker -> the sheet leaves a few seconds after he finishes.
2. **"Get Claude out of here"** -> base.en -> no rule -> small.en second opinion -> no rule -> it sounds like a request, so the **LLM
   rewrites** it as "close claude" -> the **rules** run that -> `system.match("claude")` -> is it busy (processor, commands running)?
   -> if yes he asks "still want me to close it?" and waits for your "yes" -> polite close -> "Claude closed."
3. **"Why is the sky blue?"** -> no rule, no second-opinion match, not a request -> **chat**: Ollama / qwen3 4B writes two short
   sentences in his personality, each sentence is spoken as soon as it is finished while the next is still being written.

### 9.12 Where the speed is lost (so you know what to improve)
| Step | Time | Fix |
|---|---|---|
| Hearing you (Whisper base) | about 0.8 s | already the fast model; a headset gives cleaner audio |
| Second opinion (Whisper small) | about 2.4 s, only when the rules missed | a stricter first pass |
| **The brain, per reply** | **2 to 3 s warm; 10 s to summarise; 18 s if cold** | **a faster model or a cloud model (your decision)** |
| The voice | faster than real time | already pipelined |
| Everything else (rules, skills, screen) | milliseconds to about 1 s | nothing to gain |
Battery mode and a nearly full memory (95 percent with Chrome, Claude and WhatsApp open) make every step slower.
