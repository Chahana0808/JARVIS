# START HERE (for a new Claude chat on the JARVIS project)

Written 2026-11-25. If you are a new chat, read this page first, then the files in the order below. Keep your first reply short.

## 1. What this project is, in five lines
* **JARVIS** is C's local-only, free voice assistant for her Windows 11 laptop (Lenovo IdeaPad, 16 GB, no GPU). She is called "C".
* Pipeline: microphone -> wake word -> Whisper -> rules first, a small local model (Ollama, qwen3 4B) second -> a skill acts -> Kokoro voice
  and an animated blue screen. Python 3.12 in `.venv`. Repo: private GitHub `Chahana0808/JARVIS`, folder `C:\VSCodes\Soul_Projects\JARVIS`.
* Phases 0 to 4 are done and merged into `main` (voice loop, apps, searches, weather/news/markets, system control, speed, Wi-Fi, brightness).
  Phase 5 (college portal) is shelved by her.
* **Phase 6 parts 1 and 3 were ACCEPTED by C and merged into `main` on 2026-11-25** (branch `phase-6-screen-reading`): part 1 *understanding the screen* and part 3
  *WhatsApp* (unread overview, read a chat, reply typed unsent and sent only after her spoken yes). It already worked once on her real
  WhatsApp (2026-11-24); nine rough edges from her log were fixed afterwards and are not yet re-tried live.
* **Email (Phase 6 part 2): C said go on 2026-11-25.** Branch `phase-6-email`: design first, show her the plan in a few lines, build only after her go-ahead. No phase after email until she says so.

## 2. Where we stopped, and what she is doing now (updated 2026-11-28)
**Everything through Phase 7 so far is merged into `main` and pushed (2026-11-28).** C is tired and will test later: email (Gmail sending,
never confirmed live), calendar, speaking rhythm, auto-start. **What is left in Phase 7: `docs/PHASE7_REMAINING.md`. Your first job in a new
chat: ask her how her tests went and read the logs she pastes; build nothing before she reports.** Test sheets: `docs/EMAIL_TEST_CHECKLIST.md`,
`docs/PHASE6_RETEST_CHECKLIST.md`. Her private files (never commit, never print): `config/local_*.yaml` (contacts, calendar addresses,
DeepSeek key, her name under emails), `data/` (her backdrop pictures).
* The online brain (DeepSeek) is IN USE since 2026-11-25: plain chat, and email writing with names / addresses / phone numbers hidden first.
  Everything else stays local. The Christmas theme is "perfect" by her (2026-11-28): do not change its orb, size or layout.
* Reading her pasted log: lines like `[heard] ...`, `[understood] intent {args} (via rules|careful|llm)`, `[jarvis] ...`. `(via llm)` on a
  command she meant as an action = a wording the rules missed (add it to the rules and tests). `[heard]` that is wrong = a microphone/Whisper
  mishearing (not a code bug; the "second opinion" often fixes it). `[overheard] ... STOP` = a stray "thank you" in the room stopped him.
* **Never copy her contacts' names, phone numbers or messages from a pasted log into the repo, tests, docs or memory.** Use made-up names
  (Sam, Priya, Rahul). The pre-commit audit once caught a real name in a test.
* When she accepts Phase 6: merge `phase-6-screen-reading` into `main` with `git merge --no-ff`, push, update `docs/ROADMAP.md`.

## 3. Decisions still open (hers)
* What to build next from `docs/PHASE7_REMAINING.md` (Mission theme creativity, calendar adding events by voice, the university
  calendar if still empty). Future scope she named: speaker verification, Telegram, Calculator keypresses, shut down / restart,
  "open Claude / ChatGPT and ask this", the college portal. She is happy with the voice (no change).

## 4. The documents (what each file holds), in the order to read
| Order | File | What it holds |
|---|---|---|
| 1 | `CLAUDE.md` | The hard rules and practical notes (loaded automatically in this folder): what you may and may not do, how to run tests, how to edit and commit safely |
| 2 | `docs/START_HERE.md` | This page: the situation, what to do first, what is open |
| 3 | `docs/PROJECT_SUMMARY.md` | The whole project in one document: journey, phases, what JARVIS can do, honest list of failures and limits, decisions waiting, rules, and **section 9: architecture** (components, models, libraries, file by file, safety layers) |
| 4 | `docs/PHASE6_CHECKLIST.md` | What C tests live now (screen understanding and WhatsApp), what should happen for each sentence |
| 5 | `docs/JOURNAL.md` | The diary: every phase, what was decided and why, bugs and lessons (read the **end** first: Phase 6 entries). Top: the decisions log |
| 6 | `docs/ROADMAP.md` | The plan: phase table with status, her feedback and wishlist and where each item landed |
| 7 | `docs/architecture.html` | The same architecture as colour diagrams (open in a browser) |
| 8 | `README.md` | How to run JARVIS and what each config file lets her change |
| Reference | `docs/UI_DESIGN_BRIEF.md` | How the animated screen must look and move |
| Reference | `docs/PHASE1_CHECKLIST.md`, `PHASE3_CHECKLIST.md`, `PHASE4_CHECKLIST.md` | Older live-test sheets (done) |
| Reference | `JARVIS_Feasibility_and_Architecture.md`, `benchmarks/PHASE0_REPORT.md` | The original plan and Phase 0 measurements (history, partly out of date; the summary above is current) |

Her memory notes (the user's memory folder, loaded automatically) hold her preferences: pace and brevity, the blue animated screen, the persona,
and the current state in one note.

## 5. How to work here (short)
* Run: `.\.venv\Scripts\python.exe -m jarvis --hud`. Tests: `.\.venv\Scripts\python.exe -m pytest -m "not slow"` (about 9,070, about a minute) and `-m slow`
  (13: voice replays plus one keyboard test). Run the quick tests before every commit.
* The microphone, speakers and her voice are not reachable from Claude's process: verify with tests and simulation, then ask her to test live.
* **Edit with the Edit/Write tools. Do not write Python patch code in a bash heredoc** (the shell layer halves backslashes and corrupts regexes);
  write patch scripts to a file with Write instead. Commit messages: write a file, `git commit -F`.
* Never send real keystrokes or clicks from a test or probe without the focus guard (`Hands.expect(pid)`); probes of her real WhatsApp may print
  layout and counts only.
* Every feature ships with: a short spoken summary, a screen sheet that closes itself, many tested wordings, a journal entry. Audit before every commit.
* Short turns. Report findings early. Ask before big builds, installs, downloads, or changing Windows settings.

## 6. Where the code is (map for finding things fast)
| Area | Files |
|---|---|
| The engine (listen loop, understanding ladder, running skills, every spoken flow) | `jarvis/engine.py` |
| Rules for sentences | `jarvis/router.py`, `jarvis/router_system.py` (system, folders, screen), `jarvis/router_whatsapp.py` (WhatsApp) |
| Skills | `jarvis/skills/` : `screen.py` (capture, read, understand), `whatsapp.py` (list, badges, chat, Messenger), `hands.py` (keyboard and mouse with the focus guard), `system.py`, `news.py`, `markets.py`, ... |
| The brain's jobs | `jarvis/llm.py` (chat, rewrite, classify, summarise, describe, explain) |
| Her wording and personality | `config/persona.yaml` (every ready-made line), `jarvis/persona.py` |
| The animated screen | `jarvis/hud/` (server, window) and `jarvis/hud/static/` (`hud.js`, `system.js`, `sheets.js`, `hud.css`) |
| Tests | `tests/` : `test_whatsapp.py`, `test_screen.py`, `test_phrasings.py` (the table of wordings), pipeline replays |

## 7. If she asks for email next (only when she says so)
The WhatsApp work is the template. Reuse: the draft-then-confirm flow (`_wa_draft`, `_answer_wa_draft`: nothing sent without a clear spoken yes,
"no" keeps the draft, "drop it" erases, "replace it with ..." changes it), the many-wordings approach (`router_whatsapp.py`), the sheets
(`system.js`), and the rule that private text goes only to the local model. Email needs no mouse or keyboard control: open Gmail's compose
window in the Chrome profile she picks (`jarvis/skills/chrome.py`) with the text filled in by URL, and let her press Send or say "send it" after a
spoken yes. Design it, show her the plan in a few lines, and wait for her go-ahead.

## 8. Saving her tokens
Her Claude plan runs out fast when one chat gets very long. Prefer a fresh chat per feature, read only the files you need (the summary and this page
carry the context), keep replies short, and do not re-read large files you have just edited.
