# JARVIS roadmap

Updated 2026-11-28. Phases 0 to 4 and Phase 6 are done and merged into `main` (Phase 6 email and the shared message writer merged 2026-11-28). Phase 5 (college portal) is set aside as future scope. **Phase 7 (polish) is in progress on branch `phase-7`.** The online brain (DeepSeek, behind a privacy gate) is in use for chat and email writing since 2026-11-25.
Everything here is local-only and free. "Needs yes" = needs C's approval first (installs,
downloads, or actions that change things).

| Phase | What | Status |
|---|---|---|
| 0 | Setup, benchmarks, choices | Done |
| 1 | Voice loop, opening apps, time/date/battery/maths, conversation, goodbyes, wake by "Jarvis" / "J" / "Hey J" | Done (live-tested 2026-11-13; wake by name works) |
| 2 | Searching sites; choosing the Chrome profile | Done (live-tested 2026-11-13) |
| 3 | Visual briefings: news, markets, weather, as a moving JARVIS-style screen (`docs/UI_DESIGN_BRIEF.md`) | Done (live-tested and accepted 2026-11-13: "doing pretty good, much better than before") |
| 4 | System control: what is open, close apps (confirmation, a warning when a task is running, only the terminal and the JARVIS screen protected), laptop status, read-only settings (internet, Wi-Fi, energy saver, hotspot, night light), Bluetooth, volume, lock only, folders in File Explorer, "stop" by meaning and "continue" | Done and accepted 2026-11-13. Left over from Phase 4: Calculator keypresses; shut down / restart / brightness; her re-test of "stop" at a normal volume (`docs/PHASE4_CHECKLIST.md`) |
| 5 | College portal: login, attendance, marks, timetable, holidays | **Set aside by C on 2026-11-14 (future scope).** Nothing is installed or stored for it. Notes for later: the login page is a plain form with no CAPTCHA (an OTP step can appear on re-login); the menu on the profile page lists every page address |
| 6 | Eyes and hands: understanding the screen; WhatsApp; email | **Done, merged 2026-11-28.** Screen understanding, WhatsApp (overview, read, reply, written messages), email (Gmail in her chosen profile, contacts file, DeepSeek-written drafts with names hidden, edits with memory, send after her yes), standby ("go to sleep" / space bar). Telegram: future scope |
| 7 | Polish: Claude/ChatGPT profiles, auto-start, themes, speaking rhythm, calendar | **In progress (branch `phase-7`).** Done: Claude/ChatGPT in the named profile, auto-start (on), five themes with their own layouts (Classic, Stark, Tron, Mission, Christmas) and a theme picker, speaking rhythm, calendar (university + personal + festivals merged; day, week, describe, kinds, free time; a 7-day panel in every theme). Future scope: speaker verification (code kept, off). Not wanted: voice change |

## Phase 3 feedback (C, 2026-11-13 evening) and where each item went

| She asked | Status |
|---|---|
| Orb "J" crooked, not centred | Done: the J is drawn as a path and measured dead-centre |
| Background "a little plain" | Done for now: radar, data streams, rulers, corner brackets, particles, orbit callouts, activity log. **More, denser and more technical later** (see below) |
| Blue theme loved, purple not | Blue stays the default. Violet left as it is, to be replaced or dropped later |
| "Show me your screen" did not come to the front | Done: finds the window and brings it forward (restores it if minimised) |
| Headlines were 22 hours old | Done: stories come from publishers' own feeds, newest first, with the time shown; a story many outlets cover counts as fresher |
| News: 2 to 3 stories from every angle, a few lines each | Done: "What's the news?" is a digest of world, India, politics, technology, business, sports |
| "Tell me more about this / about IBM" | Done: deep dive that reads the article itself plus other outlets' coverage; "the second one", "this one" and plain subjects all work |
| Screen should follow what he says, with loaders and transitions | Done: loading animation, the story being read lights up, live caption |
| Markets: all the graphs and a proper analysis in a new window | Done: charts with 20-day average, 1M/3M/6M, hover, day and 52-week ranges, RSI, trend, and a spoken and written technical read for each, plus the mood of the market |
| Say "stop" and he stops at once | Built, but **not reliable on her speakers** (her second test, 2026-11-13 night). Cause found; fix planned and parked at her request (see the journal, "night" entry). Replies are now short, so it is needed less |
| Replies too long; "the full picture, factual, analytical, visual, and summarised without feeling abrupt" | Done (2026-11-13 night): the screen carries everything; he speaks a 40 to 50 second summary with an opening and a closing line |
| Download fonts | Done: Orbitron and Rajdhani (SIL OFL), bundled offline |
| "Okay, can I plan a trip?" after the weather went to chat | Done: follow-up that reuses the last place |
| "How about Apple?" | Done: unknown companies are looked up (Yahoo search) and analysed like the rest |
| Voice less pausey and more human | Part done: one unbroken audio stream, no gaps between sentences or passages. **Natural delivery is Phase 7** |
| Work on the CSS as features are added | Standing rule, now in the working agreements: each feature ships with its screen design, checked in the browser pane |

**Later, once more features exist (Phase 7):** a denser, more technical main screen (more panels, live telemetry, map),
the voice (flow and choice), and a second look at the colour themes.

## C's wishlist (2026-11-13) and where each item lands

### 1. Do things in the real app, not behind its back (Phase 4; the means now exist)
*(2026-11-25: `jarvis/skills/hands.py` can now click and type in an app's window with a focus check before every key; it is used for WhatsApp. Calculator keypresses could reuse it. Still not built.)*
Today "open Calculator and calculate 5 times 10" opens Calculator but works the sum out in
code. C wants the keys actually pressed in the app, with the answer showing in its window.
- Plan: after opening, send the keystrokes to the Calculator window (Windows UI Automation or
  plain key presses). Same technique later for other apps.
- Needs yes: installing `pywinauto` (free).

### 2. Seeing the screen (Phase 4 basics, Phase 6 full)
C asked "which video is open on my YouTube screen?" and JARVIS could not say.
Cheap first, heavy only if needed:
1. **Window titles** (Phase 4): the title of the foreground Chrome window includes the page and
   video name. That alone answers "which video is playing?" with no AI vision. Free, instant.
2. **Reading text off the screen** (Phase 6): Windows has a built-in text reader (OCR). JARVIS
   can capture the screen, read it, and answer or summarise with the local model. Free, offline.
3. **Understanding pictures** (only if 1 and 2 aren't enough): a small local vision model.
   Memory is tight on this laptop (about 5 GB free), so this is last and needs a test first.
- Privacy: JARVIS looks at the screen only when asked. Nothing is saved or uploaded.

### 3. Email and messages written for C (Phase 6)
"Draft an email to X saying ..." and "open WhatsApp and message Jonathan that I'll be late".
- **Email:** the local model writes the draft; JARVIS opens a Gmail compose window (in the
  Chrome profile C picks) with it filled in. C reads it and presses Send herself, or says "send
  it" (a spoken yes is required before anything is sent).
- **WhatsApp (built 2026-11-24):** done the way a person would: JARVIS looks at the WhatsApp window (text by Windows' reader, the green unread badges by shape), opens a chat by clicking its row (or the search box), types the message into the chat's box **without sending**, brings WhatsApp forward and reads it back ("For Sam: I'll be late. Shall I send it?"). Only a clear spoken yes presses Enter; no leaves it, "drop it" erases it, "replace it with ..." changes it. Overview: "analyse my WhatsApp" counts unread messages by person and group. Clicking and typing are checked against the program in front before every key.
- Both are Tier 2 (outward-facing, can't be unsent). Expect them to break when an app updates.

### 4. Chrome profiles (done in Phase 2)
- "Open YouTube on my personal profile" uses that profile. With no profile named, JARVIS asks
  "Which profile? Personal, Work or College?" and carries on with the answer.
- C has 10 Chrome profiles; two share a name, so JARVIS asks when "that name" is ambiguous.
- Nicknames live in `config/local_chrome.yaml` (private, never committed).
- **Next for profiles:** logins. JARVIS never types passwords into chat. When a profile is
  logged out, it opens the sign-in page and waits.

### 5. Voice (Phase 7)
C did not like Lewis's voice live and asked to revisit it later: other Kokoro voices, speed,
or another free voice engine.

## Phase 2 as built
- Sites JARVIS can search: Google, YouTube, LinkedIn (people search when you add "person"),
  Wikipedia, Maps, Amazon, Flipkart, GitHub, Spotify, Gmail, Reddit, Stack Overflow.
  Add more in `config/sites.yaml`.
- Understands: "search how to bake bread on YouTube", "open LinkedIn and search Satya Nadella",
  "Google best laptops", "play despacito", "look up Taj Mahal on Wikipedia".
- Opening a website ("open YouTube") also goes through Chrome and the profile question.

## Profile choice, as changed after C's third live test (2026-11-13)
- JARVIS now only asks "Which profile?" aloud. The numbered list of profiles is printed on
  screen (and will appear on the HUD), and C answers "first", "second one", "number five",
  "the sixth", or a name or nickname. The numbering follows the `order:` list in
  `config/local_chrome.yaml`, so her five most-used profiles are 1 to 5.
- If the fast speech model mishears the answer, the more careful one gets a second try
  before he asks again.
- "Open Chrome" asks for a profile too, and "open Chrome on my extra profile" uses it.

## Maps and travel (C's request, 2026-11-13) â€” first version built
- "How long will it take to go from here to Mumbai" opens Google Maps directions and speaks rough times by car,
  plane, bike and on foot; the same figures print on screen. Maps shows the real routes.
- **Later, with the HUD (Phase 3):** an on-screen map C can zoom and pan, and the four modes side by side. That needs
  the interface, so it waits for Phase 3.
- Needs from C: set `home.city` in `config/settings.yaml` so "from here" has a starting point.

## Open question: a cloud brain (asked 2026-11-13)
C asked whether the slow answers are a system limit, and whether the DeepSeek API is safe.
- Slow answers are the laptop plus the local model: about 12 words a second on a 15 W
  processor, and the model takes several seconds to load the first time. Commands handled by
  rules are instant.
- DeepSeek: its published privacy policy says data is stored in China, prompts are collected,
  they are used to train and improve models, and no zero-retention option is described.
  See the journal for details. Decision pending with C.

## Future scope: "open Claude / ChatGPT and ask this" (C, 2026-11-25)
C wants "open Claude and search this" or "open ChatGPT and search that" to work like a person would do it:
- **Where it opens:** the installed app if there is one (Claude desktop), otherwise the website in Chrome (her chosen profile, her logged-in links such as `claude.ai/new` and `chatgpt.com`). Today the apps and sites open, but nothing is typed in them.
- **What goes in:** either her words exactly as spoken, or a prompt that JARVIS first tidies or summarises ("ask it about X, in a short answer") and then types into the AI's message box.
- **How:** the same hands as WhatsApp (`jarvis/skills/hands.py`: typing and clicking with the focus guard before every key, text typed unsent, sent only after her spoken yes). For the websites, a link such as `chatgpt.com/?q=...` may fill the prompt without typing at all (to check). A new chat in the Claude app needs a keystroke that has to be confirmed on her version.
- **Today:** "open Claude and start a new chat" opens the app and says the new chat is hers to press. Not started; only when she says.
