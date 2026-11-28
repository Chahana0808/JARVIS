# Phase 7: what is done, and what is left (2026-11-28)

Phase 7 work so far is merged into `main` (2026-11-28) so nothing is lost; C will test it and we continue from here.

## Done (built and tested here; C's live checks still to come)
* Claude / ChatGPT open in the Chrome profile she names; Claude app when no profile is named; "in Chrome" opens the website.
* Auto-start with Windows (ON): `JARVIS.cmd` in her Startup folder, `--startup`, a single copy only.
* Screen themes: Classic (unchanged, the technical J), Stark (red and gold, helmet drawing round the orb, reticles, scans), Mission,
  Christmas (her own picture `data/backgrounds/xmas.jpg`, light coloured glass panels with a glow, lights, real snowflakes, Santa's
  sleigh pulled by its reindeer, shooting stars, snowballs, no labels round the orb, a small today-only weather card). Tron removed.
  A one-click theme button. Her own backdrop pictures for any theme: `data/backgrounds/<theme>.jpg` (private).
* Speaking rhythm: trimmed sentences and natural pauses (`voice.pause_scale`).
* Calendar: university + personal + Indian holidays merged; "tell me about my day", week / month, describe, festivals / holidays,
  deadlines, exams, birthdays, "am I free"; reminders of what is due in the next 5 days; a 7-day panel in every theme.
* Google Classroom bridge (`docs/classroom_bridge.gs`, `docs/CALENDAR_CLASSROOM.md`) for university deadlines.

## Left to do / to check
1. **C's live tests** (she will do them):
   * Email (Phase 6 part 2): Gmail opening in the right profile and actually sending (never confirmed live); new-email vs edit,
     subject rewrites, "shorter", her name under the email, "draft an email that ..." asking who, misheard names.
     Checklist: `docs/EMAIL_TEST_CHECKLIST.md`.
   * Calendar: the spoken answers with her real calendars; the panel in each theme.
   * Speaking rhythm (not heard yet: could not be played from here).
   * Auto-start after a real restart of the laptop.
2. **University calendar is empty.** The secret address of the "University (Classroom)" calendar reads, but had 0 events on
   2026-11-28. Check in calendar.google.com whether the Classroom script copied anything (script.google.com -> Executions for
   errors); Google can also take hours to update a secret address. If the university blocks the script: export the calendar by
   hand (`file:` in `config/local_calendar.yaml`).
3. **Mission theme**: she said "later": more creativity, like Stark and Christmas got.
4. **Stark theme**: optional backdrop picture of her own (`data/backgrounds/stark.jpg`); the drawn helmet stays original.
5. **Calendar extras** she mentioned for later: adding events / reminders by voice ("remind me to ...", "add a meeting at 5"),
   and making the answers nicer "one by one".
6. **Future scope (not Phase 7 work unless she asks):** speaker verification (code kept, switched off, model never downloaded);
   Telegram adapter; a voice change (she is happy with the voice); "open Claude / ChatGPT and ask this" (typing the question in);
   Calculator keypresses; shut down / restart; the college portal (Phase 5).
