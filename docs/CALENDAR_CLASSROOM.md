# Google Classroom deadlines in JARVIS

The university Google account hides the secret iCal address, so JARVIS copies Classroom deadlines through your personal account:
a small script in your university account (Google Apps Script, free, runs inside Google) copies them every hour into one calendar of
your personal account, and JARVIS reads that calendar like your others. The script: `docs/classroom_bridge.gs`.

## 1. In your PERSONAL Google account (calendar.google.com)
1. Left side, "Other calendars" **+** -> **Create new calendar** -> name it `University (Classroom)` -> Create.
2. Settings of that new calendar -> **Share with specific people** -> add your **university email** -> permission
   **"Make changes to events"** -> Send.
3. Same settings page, section **Integrate calendar**:
   * copy the **Calendar ID** (it ends in `@group.calendar.google.com`): you need it in step 2.3;
   * copy the **Secret address in iCal format**: you need it in step 3.

## 2. In your UNIVERSITY Google account
1. Open your university email once and accept the shared calendar if Google asks.
2. Go to **script.google.com** -> **New project**. Delete what is there, paste everything from `docs/classroom_bridge.gs`.
3. In the first line, replace `PASTE_THE_CALENDAR_ID_OF_YOUR_PERSONAL_CALENDAR_HERE` with the Calendar ID from 1.3 (keep the quotes).
4. Left side, **Services (+)** -> choose **Google Classroom API** -> **Add**.
5. At the top choose the function **install** -> **Run** -> **Review permissions** -> choose your university account -> **Allow**.
   It copies your deadlines straight away and then every hour by itself. Open your personal calendar: the deadlines are there
   (submitted ones start with a tick).

## 3. In JARVIS
Open `config/local_calendar.yaml` and put the secret address from 1.3 as the University entry's `url:` (replacing the public one).
Say "any deadlines this week" or "tell me about my day".

## If step 2.5 says "access blocked" / "this app is blocked"
Your university does not allow scripts or the Classroom API for students. Then the options are exporting the university calendar
by hand now and then (Settings -> Import & export -> Export, then `file:` in local_calendar.yaml), or Classroom's own e-mails.
