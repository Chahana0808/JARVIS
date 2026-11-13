# JARVIS roadmap

Updated 2026-11-13. Phases 0, 1 and 2 are done; Phase 3 is built (branch `phase-3-briefings`) and waiting for C's live test.
Everything here is local-only and free. "Needs yes" = needs C's approval first (installs,
downloads, or actions that change things).

| Phase | What | Status |
|---|---|---|
| 0 | Setup, benchmarks, choices | Done |
| 1 | Voice loop, opening apps, time/date/battery/maths, conversation, goodbyes, wake by "Jarvis" / "J" / "Hey J" | Done (live-tested 2026-11-13; wake by name works) |
| 2 | Searching sites; choosing the Chrome profile | Done (live-tested 2026-11-13) |
| 3 | Visual briefings: news, markets, weather, as a moving JARVIS-style screen (`docs/UI_DESIGN_BRIEF.md`) | Built, waiting for C's live test (`docs/PHASE3_CHECKLIST.md`). Open: her watchlist / topics / theme, fonts (needs yes) |
| 4 | System control: Bluetooth, screen saver, battery, close apps; Calculator keypresses; first screen reading | |
| 5 | College portal: login, attendance, marks, leave | |
| 6 | Eyes and hands: reading the screen; messaging; email | |
| 7 | Polish: orb HUD, auto-start, calendar, speaker verification, voice choice | |

## C's wishlist (2026-11-13) and where each item lands

### 1. Do things in the real app, not behind its back (Phase 4)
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
- **WhatsApp:** the desktop app can open a chat with text filled in, but finding "Jonathan"
  means driving the app's search box, which is fragile. JARVIS will read the message back
  ("Message Jonathan: I'll be late for the party. Send it?") and send only after a spoken yes.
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
