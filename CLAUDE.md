# JARVIS (C's local voice assistant for Windows)

**New chat? Read `docs/START_HERE.md` first** (the situation, what to do first, which file holds what), then `docs/PROJECT_SUMMARY.md`, then the
end of `docs/JOURNAL.md` and `docs/ROADMAP.md`. Memory notes in the user's memory folder hold her preferences.

## Hard rules
* **Do not start the next phase until C clearly says so.** Ask before big builds; report findings in a few lines; short turns.
* Local-only and free. Ask before installing, downloading, or changing Windows settings. Passwords never through chat.
* Keep disk and memory low: no unneeded packages or downloads, clear caches after installs.
* Private GitHub repo: audit before every commit (no secrets, recordings, logs, personal data); journal every phase; one branch per
  phase, merged into `main` with `--no-ff` only after she accepts.
* Every feature: short spoken summary, a screen sheet that closes itself, many tested wordings (`tests/test_phrasings.py`,
  `tests/test_screen.py`, `tests/test_whatsapp.py`), a journal entry. The JARVIS screen must not come to the front unless she asked. She is
  called "C".
* Outward or irreversible actions (sending, closing everything) need her spoken yes.
* **Her contacts' names, phone numbers and messages in pasted logs are private: never copy them into the repo, tests, docs or memory.** Use
  made-up names.

## Practical notes
* Windows 11, PowerShell/Git Bash. Python 3.12 in `.venv`: run `.\.venv\Scripts\python.exe -m jarvis --hud`; tests
  `.\.venv\Scripts\python.exe -m pytest -m "not slow"` (about 9,070, about a minute) and `-m slow` (13: voice replays and one keyboard test).
* **Edit files with the Write/Edit tools, not bash heredoc Python:** the shell layer halves backslashes (`\\b` became a backspace
  character in regexes, `\\1` a control character). Write patch scripts to a file if a script is needed; check new files for control characters.
* Commit messages: write to a file and use `git commit -F`; end with the Co-Authored-By trailer given in the session.
* The microphone and audio service are not reachable from Claude's own process, so voice behaviour cannot be heard here; use
  simulation and tests, and her live test logs (she pastes terminal output).
* Her config edits are hers (e.g. `hud.grace_seconds`); keep them.
* **Never send real keystrokes or clicks from a test or probe without the focus guard** (`Hands.expect(pid)`, which stops the moment another
  program has the keyboard). On 2026-11-24 an unguarded probe typed into her Chrome because focus had moved. The real-hardware typing test in
  `tests/test_whatsapp.py` is marked slow and skips unless its own window has the keyboard. Probes of her real WhatsApp print layout and counts
  only (letters masked), never names or messages.
