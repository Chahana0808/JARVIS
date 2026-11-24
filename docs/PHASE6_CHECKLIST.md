# Phase 6 live test, part 1: understanding the screen (second round)

Start JARVIS as usual. Open something in front (WhatsApp, a Google search, a web page, an email), keep a few other windows open,
and the JARVIS screen in front once, then say:

| Say | Should happen |
|---|---|
| "What's on my screen" / "Read my screen" / "Summarise this" / "What is this about?" | "Let me look", then **two sentences saying what it is about**, e.g. "You are searching for max pooling. The top answer says...". Takes about 10 s |
| ... on a Google search | He then asks "Would you like me to explain <the search>?" |
| "Yes" | "Let me put that together", then an explanation (definition, steps, example, the point) spoken, and a sheet if the JARVIS screen is open. About 30 s |
| "No" / "no thanks" | "Very well." Nothing else happens |
| ... on WhatsApp | Who the chat is with and what it is about, who spoke last. No "last seen", times or chat list. He cannot see pictures |
| "What's in WhatsApp" / "What's on Chrome" | Reads that app's window even if it is not in front |
| Any of the above with the JARVIS screen or the terminal in front | He reads the next window down, never himself |
| "What's in the terminal" | "That's off limits for me" |
| "Read it word for word" | The exact text, about a hundred words, then offers the rest; "continue" reads on |
| "What's happening on my screen" | The same as "what's on my screen" (not the news) |

What to know:
* He looks only when asked. One window is copied, read by Windows' text reader, and the picture is deleted at once. The log keeps
  the app's name and the number of words, never the text. The local model only; nothing leaves the laptop.
* Windows' text reader knows English only; it reads what is visible, not what is scrolled out of view.
* He cannot see pictures, so images in a chat are not understood. The explanation is words, steps and a small example, not drawn diagrams.

Tell me: any window he picked wrongly (say which apps were open), a description that was wrong or too thin (say the app, not the content), and how long it felt.
