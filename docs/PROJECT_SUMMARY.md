# JARVIS: the project so far (summary written 2026-11-22)

A one-stop summary for C, and for any new chat that continues the work. The detailed diary is `docs/JOURNAL.md`, the plan is
`docs/ROADMAP.md`, how to run it is `README.md`. Private GitHub repository: `Chahana0808/JARVIS`.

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
* **Phase 6, part 1 (reading the screen):** built, **waiting for her live test**.

## 3. Phases at a glance
| Phase | What | Status |
|---|---|---|
| 0 | Setup, benchmarks, choices | Done |
| 1 | Voice loop, apps, time/date/battery/sums, chat, goodbyes, wake words | Done, live-tested |
| 2 | Web searches in a chosen Chrome profile, trips and maps | Done, live-tested |
| 3 | Weather, news, markets and the animated screen | Done, accepted |
| 4 | System control, stop/continue, aliases, speed, Wi-Fi and brightness | Done, accepted (Wi-Fi/brightness switching not yet tried live) |
| 5 | College portal | **Set aside by C (future scope)** |
| 6 | Eyes and hands | Part 1 (read/summarise the screen) built on branch `phase-6-screen-reading`, **awaiting her test**. Part 2 email drafts and part 3 WhatsApp not started |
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
* **Read this / what does this say / summarise this** (Phase 6 part 1, on its branch, untested by her).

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
   list"); email drafts and WhatsApp messages (Phase 6 parts 2 and 3); calendar; auto-start with Windows; the college portal
   (shelved).
8. **Fragile by nature:** Google News link decoding is unofficial and can break (falls back to summaries); market data comes from
   Yahoo and is sometimes stale for a symbol; reading the screen sees only visible English text; app-name matching can miss unusual
   names.
9. **The screen** is good but plain compared with her wish for a "denser, more technical" display; the violet theme is unpolished
   and may be dropped; the layout was verified by measurement and a 1024-pixel preview rather than on her full-size screen.
10. **Understanding wordings.** Rules cover about 600 phrasings x 15 paddings; the language-model rewrite caught 21 of 24 odd
    paraphrases in a live try but adds about a second and can guess wrong (it is never allowed to close everything or open apps).
11. **How I work (lessons):** report findings early and briefly; no hours-long builds without a check-in; keep disk and memory low
    (no unneeded installs, clear caches). Tests are about 8,600 quick checks plus 12 replays of her recorded voice and use no
    memory when JARVIS runs; they are how changes are verified without her voice.

## 6. Decisions waiting for C
* **The brain** (item 1 above).
* Whether she has tested screen reading and wants it merged into `main`.
* Whether to go on to **Phase 6 part 2 (email)**. **Nothing moves to the next phase until she clearly says so.**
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
preferences, the rules above, the current state), (2) `CLAUDE.md` in the project folder, which points to this file, and (3) the code,
`docs/JOURNAL.md`, `docs/ROADMAP.md` and the git history. Together that is enough to continue without losing anything that matters.
To resume, open the new chat in `C:\VSCodes\Soul_Projects\JARVIS` and say: **"Read CLAUDE.md and docs/PROJECT_SUMMARY.md, then tell me
where we are. Do not start the next phase until I say so."**

## 9. Map of the project
| Where | What |
|---|---|
| `jarvis/engine.py` | The loop: listen, understand, act, reply; also the briefing and system-control handlers |
| `jarvis/router.py`, `router_system.py` | The rules that turn sentences into commands (many wordings) |
| `jarvis/llm.py` | The local language model: chat, "say it another way", summaries, warm-up |
| `jarvis/skills/` | apps, web, chrome profiles, travel, weather, news, article, markets, system, folders, screen, timezones, maths |
| `jarvis/hud/` | The animated screen: a small local web server and the page (`static/`) |
| `jarvis/interrupt.py`, `speak.py`, `stt.py`, `wake.py`, `listen.py` | Stop listener, voice, hearing, wake word |
| `config/` | Her settings: `settings.yaml`, `persona.yaml`, `apps.yaml`, `briefings.yaml`, `system.yaml` (private Chrome/home files stay out of git) |
| `docs/` | Journal, roadmap, UI brief, live-test checklists, this summary |
| `tests/` | The automatic checks (including replays of her recorded voice) |
| `models/`, `cache/`, `data/`, `logs/` | Downloaded models, spoken-line cache, working files, action log: all kept out of git |

Run it: `.\.venv\Scripts\python.exe -m jarvis --hud` (add `--type` to type instead of speak). Check it:
`.\.venv\Scripts\python.exe -m pytest -m "not slow"`.
