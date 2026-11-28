/**
 * Google Classroom -> a calendar in your PERSONAL Google account, so JARVIS can read your deadlines.
 *
 * Why: the university account does not give out a secret iCal address, so JARVIS cannot read it directly. This little script runs
 * inside your university Google account (script.google.com, free), once an hour, reads the due dates of your Classroom work, and
 * copies them into one calendar of your personal account (which JARVIS already reads). It only READS Classroom, and only WRITES
 * into that one calendar. Submitted work is marked with a tick; work that disappears from Classroom is removed.
 *
 * Setup (once), see docs/CALENDAR_CLASSROOM.md:
 *   1. Personal account: make a new calendar "University (Classroom)", share it with your university email ("Make changes to events"),
 *      copy its Calendar ID, paste it below.
 *   2. University account: script.google.com -> New project -> paste this file -> Services (+) -> "Google Classroom API" -> Add.
 *   3. Choose the function "install" -> Run -> allow the permissions. It syncs now and then every hour by itself.
 */
const TARGET_CALENDAR_ID = 'PASTE_THE_CALENDAR_ID_OF_YOUR_PERSONAL_CALENDAR_HERE';
const DAYS_AHEAD = 90;            // how far ahead to copy deadlines
const DAYS_BEHIND = 7;            // and keep this many days of past ones

function syncClassroom() {
  const cal = CalendarApp.getCalendarById(TARGET_CALENDAR_ID);
  if (!cal) throw new Error('Calendar not found. Share it with this university account first ("Make changes to events").');
  const day = 24 * 60 * 60 * 1000, now = new Date();
  const from = new Date(now.getTime() - DAYS_BEHIND * day), until = new Date(now.getTime() + DAYS_AHEAD * day);

  const existing = {};
  cal.getEvents(from, until).forEach(function (e) { const key = e.getTag('classroomId'); if (key) existing[key] = e; });
  const seen = {};

  let coursePage;
  do {
    const courses = Classroom.Courses.list({ studentId: 'me', courseStates: ['ACTIVE'], pageToken: coursePage });
    (courses.courses || []).forEach(function (course) {
      let workPage;
      do {
        const work = Classroom.Courses.CourseWork.list(course.id, { courseWorkStates: ['PUBLISHED'], pageToken: workPage });
        (work.courseWork || []).forEach(function (cw) {
          if (!cw.dueDate) return;                                   // no due date: nothing to put on a calendar
          const d = cw.dueDate, t = cw.dueTime || {};
          const due = new Date(Date.UTC(d.year, d.month - 1, d.day, t.hours || 18, t.minutes || 29));   // Classroom times are UTC
          if (due < from || due > until) return;
          const mine = (Classroom.Courses.CourseWork.StudentSubmissions.list(course.id, cw.id, { userId: 'me' }).studentSubmissions) || [];
          const done = mine.some(function (s) { return s.state === 'TURNED_IN' || s.state === 'RETURNED'; });
          const title = (done ? '✓ ' : '') + cw.title + ' due (' + course.name + ')';
          const key = course.id + ':' + cw.id;
          seen[key] = true;
          const start = new Date(due.getTime() - 30 * 60 * 1000);
          const e = existing[key];
          if (e) {
            if (e.getTitle() !== title) e.setTitle(title);
            if (e.getEndTime().getTime() !== due.getTime()) e.setTime(start, due);
          } else {
            const made = cal.createEvent(title, start, due, { description: cw.alternateLink || '' });
            made.setTag('classroomId', key);
          }
        });
        workPage = work.nextPageToken;
      } while (workPage);
    });
    coursePage = courses.nextPageToken;
  } while (coursePage);

  Object.keys(existing).forEach(function (key) { if (!seen[key]) existing[key].deleteEvent(); });
}

/** Run this once: it syncs now, then every hour by itself. */
function install() {
  ScriptApp.getProjectTriggers().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('syncClassroom').timeBased().everyHours(1).create();
  syncClassroom();
}
