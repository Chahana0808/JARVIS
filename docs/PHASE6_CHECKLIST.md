# Phase 6 live test: understanding the screen, and WhatsApp

**Tried live once on 2026-11-24: the unread overview, reading, typing and sending all worked.** Start JARVIS as usual (`.\.venv\Scripts\python.exe -m jarvis --hud`). Keep WhatsApp open (the desktop app) and a few other windows.

## A. Understanding the screen (second round)
| Say | Should happen |
|---|---|
| "What's on my screen" / "Read my screen" / "Summarise this" / "What is this about?" | "Let me look", then **two sentences saying what it is about**. About 10 s |
| ... on a Google search | He then asks "Would you like me to explain <the search>?" |
| "Yes" | A spoken explanation (definition, steps, example, the point) and a sheet if the JARVIS screen is open. About 30 s |
| "No" | "Very well." |
| With the JARVIS screen or the terminal in front | He reads the next window down, never himself |
| "What's in the terminal" | "That's off limits for me" |
| "Read it word for word" | The exact text, about a hundred words, then offers the rest; "continue" reads on |

## B. WhatsApp: what is unread
| Say | Should happen |
|---|---|
| "Analyse my WhatsApp" / "What does my WhatsApp have" / "Give me analytics on WhatsApp" / "Summarise my WhatsApp screen" | "Let me look", then e.g. "You have 10 unread messages in 4 chats: 2 people and 2 groups", the names, "Shall I read them out?". The screen (if open) shows the people and groups with their counts |
| "How many unread messages do I have" / "From how many people do I have unread messages" / "Who messaged me" / "Any new messages" | The same overview |
| "Yes" / "Read them" | Opens the first unread chat, reads its new messages aloud, then "Shall I read the next one, <name>?" |
| "Read Sam's messages" / "What did Sam say" / "Read cricket gang" | Opens that chat and reads its new messages |
| "Summarise Sam's messages" | Two sentences about the chat (local model) |

## C. WhatsApp: writing back (the part that sends)
**First try this on a chat with yourself, or a friend who will not mind.** Nothing is sent without your spoken yes.

| Say | Should happen |
|---|---|
| after reading a chat: "Tell him I'll do it later" / "Reply that I'll do it later" | He opens WhatsApp, the text appears in the chat's box (not sent), and he says "Here's what I've typed for Sam: I'll do it later. Shall I send it?" |
| "Tell Sam that I'm on my way" / "Message Sam I'm on my way" | Same, for Sam, even if Sam's chat is not open |
| "Yes" / "Go ahead" / "Send it" / "Okay" | Enter is pressed; "Sent." |
| "No" | Not sent, the text stays in the box, and you can still say "replace it with ..." or "drop it" |
| "Drop it" / "Delete it" / "Scrap it" | The box is emptied |
| "Write a message to Sam on WhatsApp" / "Message Sam" | "What should I say?", and your next words are the message |
| "Replace it with I'll call you tonight" / "No, say I'll call you tonight" | The box is changed and he asks again |
| something else entirely ("what time is it") | He answers it and leaves the draft unsent |

## What to watch for (tell me)
* Does he click the **right chat**? Does the text land in the **right box**? (If WhatsApp does not come to the front he says so and types nothing.)
* Does the unread count match what you see? Are groups called people, or the other way round? Muted chats are not counted.
* Wording he did not understand (say the exact words), and how long each step felt.
* He sees text and badges only, never pictures. A photo in a chat is not understood.

Privacy: he looks only when you ask; the log keeps counts and message lengths, never names or messages; chat text is understood by the
local model only.
