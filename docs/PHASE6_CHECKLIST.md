# Phase 6 live test, part 1: reading the screen

Start JARVIS as usual. Open something with text in front (a web page, a document, an email), then say:

| Say | Should happen |
|---|---|
| "Read this" / "What does this say?" / "Read my screen" | "Reading from Google Chrome", then the page's text aloud, without menu words, tabs and buttons. After about a hundred words he stops and offers the rest |
| "Continue" | He reads on from where he stopped. "Stop" (or the Stop button, or Esc) cuts him off as usual |
| "Summarise this" / "What is this about?" / "Give me the gist" | "Let me read it", then two sentences. **This takes about 10 seconds with the local brain** (20 the first time) |
| "Read this" with the JARVIS screen in front | He reads the window behind it, never his own screen |

What to know:
* He looks only when asked. A picture of the one window is taken, read by Windows' own text reader, and deleted at once. The log keeps the app's name and the number of words, never the text.
* Windows' text reader on this laptop knows English only.
* It reads what is visible in the window, not what is scrolled out of view.

Tell me: text he skipped that he should have read, or junk he read that he should have skipped (say which app).
