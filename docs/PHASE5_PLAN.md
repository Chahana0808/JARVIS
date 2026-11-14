# Phase 5 plan: the college portal (GSFC University)

Started 2026-11-14 on branch `phase-5-college-portal`. Nothing is built yet: this page is the plan and the questions that block it.

## What C wants (from the roadmap)
Log in, then attendance, marks and applying for leave, by voice, with the answer on the JARVIS screen like every other skill
(a sheet that leaves by itself, a short spoken summary, many ways of saying it, tested).

## What is known (public information only)
* Portal: `https://dcs.gsfcuniversity.ac.in/academic/index.aspx` (an ASP.NET page; already in `config/apps.yaml`, and opens in her GSFC Chrome profile).
* The login form is plain: fields `txt_uname` and `txt_password`, button `btn_login`, the usual ASP.NET hidden state fields. **No CAPTCHA on the form.**
* The page also has a "Confirm" step that takes an OTP (`txt_OTP`, `btn_ReLogin`), which looks like the "you are logged in elsewhere" re-login. If it appears, JARVIS cannot pass it for her: he will say so and she enters the OTP.

## Two ways to do it
| | A. Plain web requests (recommended) | B. Drive Chrome (Playwright) |
|---|---|---|
| Install | `keyring` only (to keep the password in Windows Credential Manager) | `keyring` and `playwright` (uses her installed Chrome, no extra browser) |
| Speed and weight | 1 to 2 seconds, no window, almost no memory | 5 to 10 seconds, a browser window or a hidden browser |
| Robustness | Needs the page's forms and tables read once (see "What I need") | Follows what a person clicks, so survives layout changes better |
| Risk | The ASP.NET form fields change rarely, but a change breaks it until fixed | Heavier, slower, and Chrome profile handling |
Both keep the password out of chat, the repository and the logs.

## Rules for this phase (carried from the working agreements and the architecture plan)
* **Her password never goes through chat, the language model or git.** She types it once into a local setup script (`getpass`), which stores it in Windows Credential Manager. Nothing else ever sees it.
* **Reading** attendance and marks is Tier 0 (a spoken answer and a sheet).
* **Applying for leave is Tier 2:** JARVIS reads back the dates, type and reason and waits for a spoken "yes"; it starts as a **dry run** (fills the form, does not submit) until she says it is right.
* Her own account only, the saved session reused instead of logging in again and again, no polling, read-only first.
* **Open question, hers to answer:** does the college allow automated access to her own portal account? JARVIS does what she would do by hand, but the policy is the college's. Check the portal's terms or ask the IT office.

## What I need from C
1. **The policy check** above (a yes, or "I'll ask").
2. **Which of A or B**, and a yes to install `keyring` (and `playwright` for B). Both are free and local.
3. **What she wants to ask for.** Attendance overall and per subject? "Am I below 75 percent anywhere?" "Can I skip tomorrow?" Marks and results (semester, CGPA)? Timetable? Fees? Leave: which leave types, and what must a request contain (dates, reason, anything attached)?
4. **Page samples, so I never need her password.** After she logs in herself, on each page she wants (attendance, marks, the leave form), use the browser's *Save page as... (Webpage, HTML only)* into `data/portal-samples/` (git-ignored, local only). They contain her personal numbers, so they stay on her laptop; I read them only to learn the page structure and then write and test the readers against them. If she would rather not share them, the alternative is describing the pages (screenshots with the personal parts hidden).
5. A look at how she logs in today: username format (enrolment number? email?), and whether the portal usually logs her out or asks for the OTP.

## Build order once those are answered
1. `jarvis/skills/portal.py` and a one-time `scripts/portal_setup.py` (store the login). Login and session reuse, with the OTP case handled honestly.
2. Attendance: spoken summary plus a sheet (a ring for the overall percentage, a bar per subject, amber under 75 percent).
3. Marks and results.
4. Leave: the form filled in as a dry run first, then submit behind the spoken confirmation.
5. Aliases and tests for every command (the standing rule), the checklist for her live test, journal, commit, merge.
