# Email (Phase 6 part 2): what to try

Before you start: put real people in `config/local_contacts.yaml` (one per line, `name: email`; or `name: {email: ..., whatsapp: ...}`).
Optional: `config/local_email.yaml` with `sign_name: C` puts your name under "Kind regards,". Start JARVIS and watch the terminal:
`[mail]` lines say which brain wrote the body, `[brain]` lines cover chat.

First tests: send to YOURSELF (add yourself as a contact), and say "open it in Gmail" before you ever say yes.

| Say | Expect |
|---|---|
| "Write an email to <name> about how AI is changing the world today" | "Writing that up", then subject + first sentence + "Shall I send it?"; screen shows the whole email; terminal: `body written by the ONLINE brain` |
| "Make it shorter" / "make it more formal" / "make it longer" | changed draft, asks again |
| "Also mention the deadline" / "don't mention the price" / "I do not want this" (asks which part) | edited draft |
| "Change the subject to quarterly review" / "send it to <other name> instead" | subject / person changes, no model call |
| "No" ... later "also mention X in the email" | the draft is still remembered (30 minutes) and is edited |
| "Open it in Gmail" | Gmail opens filled in, in your chosen profile, NOT sent |
| "Yes" (or "send it") | asks which Chrome profile if you did not name one, opens Gmail, presses send, "Sent" |
| "Send an email to <name> saying I will be late tomorrow" | your own words made formal, LOCAL brain only (slower) |
| "Send an email to <name> about my health" | personal word: written locally; terminal says why |
| "Send an email to <name>" | asks what it should say; then say "about the new office layout" |
| "Send an email to nobody-in-the-file about x" | says it has no such contact, writes nothing |
| "Drop it" | draft thrown away |
| "Write an email to <name> about ... from my work profile" | that profile is used without asking |

Things to report: Gmail opened in the wrong profile; Ctrl+Enter did not send (then "sent unsure" is said); the compose window was
not found in time; any wording that was not understood.

## WhatsApp (the same composer)

| Say | Expect |
|---|---|
| "Send a message to <chat> describing how AI is changing the world today" | the model writes 2 to 4 short sentences (online brain for a general topic), WhatsApp opens the chat and types it, he reads it and asks "Shall I send it?" |
| "Make it shorter" / "more casual" / "longer" / "don't mention X" | the same message is rewritten and typed again (still unsent) |
| "Replace it with ..." / "drop it" / "no" | exactly as before (your own words, nothing from the model) |
| "Yes" | sent; he checks the box emptied |
| "Tell <chat> I will be late" | unchanged: your own words, no model |
| "Send a message to <chat> about the notes" | unchanged: typed as you said it (only "describing / explaining / summarising / regarding / about how-why-what" asks the model to write) |

A chat name that differs from how you say it can be put in `config/local_contacts.yaml`: `sam: {email: ..., whatsapp: "Sam Work"}`.
Telegram is not built yet (it needs its own adapter; the writing, the draft memory and the changes are shared).
