# Retest sheet: what changed after the second live test (2026-11-25)

Start JARVIS (`.\.venv\Scripts\python.exe -m jarvis --hud`), plugged in. After each line he should do what the right column says. Paste the terminal when done,
especially every `[timing]`, `[note]` and `[wake?]` line. Use made-up names if you share anything.

## 1. Timing (nothing to say special: just talk normally for 10 commands)
| Say | Look for in the terminal |
|---|---|
| "What time is it" | `[timing]` line with `act+speak` and `total` |
| "Why is the sky blue" (a chat question) | `chat first sentence`, `model: first word after ..s, then .. words/s`, `memory ..% used` |
| Three chat questions in a row (with Chrome, Claude, WhatsApp open) | Does `first word after` grow? Is `memory` above 85%? |
| "What's on my screen" | a `[timing] screen:` line: capture + read, and the model's interpretation |

## 2. Volume
| Say | Should happen |
|---|---|
| "What's my volume" / "How loud is it" / "Check the volume level" | Says the level, or says Windows will not report it. **The volume does not change.** A `[note] volume: could not read the level (<reason>)` line: send me it |
| "Set the volume to 40" / "Volume max" / "Mute" / "Unmute" / "Turn it up" | Still work as before |

## 3. System and settings
| Say | Should happen |
|---|---|
| "Tell me about my system" / "What about my system" / "System" | Laptop status (processor, memory, storage, battery) |
| Open Settings yourself, then "Close settings" | Closes it. If not: a `[note] close: ... the apps I can see are [...]` line |
| "How many Chrome profiles are open" / "Which Chrome profiles are open" | Counts Chrome windows and names the profiles |

## 4. Opening Claude and ChatGPT
| Say | Should happen |
|---|---|
| "Open ChatGPT" / "Open chat GPT" / "Open chat GPT on Chrome" | Asks which profile, opens chatgpt.com |
| "Open Claude" / "Open Cloud" | Opens the Claude app |
| "Open Claude and start a new chat" / "Open Claude for a new chat" | Opens it and says the new chat is yours to press (typing into it is future scope) |

## 5. Stop
| Say | Should happen |
|---|---|
| "How long to go from here to Rajkot", then at "Which Chrome profile?" say "stop" / "that's enough" / "never mind" | The question is dropped ("Very well") |
| During a news or market reading: "stop" | Stops (as before) |

## 6. Waking
| Say | Should happen |
|---|---|
| Just "Jay" (then a pause) | Wakes him. If not, a `[wake?] heard '...'` line shows how it was written: send it |
| "Hey Jay", "Jarvis", "Hey Jarvis" | Wake (as before) |

## 7. WhatsApp
| Do | Should happen |
|---|---|
| Type a name in WhatsApp's search box and leave it, then "Analyse my WhatsApp" | He clears the search and counts your real unread chats |
| Close WhatsApp, then "Analyse my WhatsApp" | "WhatsApp wasn't open, so I'm opening it", then the overview |
| Overview with a group that has unread messages | "... from N chats: X people and Y groups" with the groups counted as groups. If a group is called a person, tell me what its last line looked like (no names) |
| Read a chat where someone sent an Instagram or other link | He says "an Instagram reel" / "a link", never the address. Photos are not understood |
| "Send a message to <a real contact>" | "What should I say?", then your words, then he asks before sending |
| "Send a message to <a name not in your chats>" | "What should I say?", then "I can't find <name>", nothing typed |
| "Send a message to Sam", then say the same sentence again | The second one is a new command, not typed as the message |
| "Tell him I'll be late" when no chat is open | "Which chat is it for?", then say the name |

## 8. Speed to compare (write the numbers down)
Chat reply total before: about 13-29 s; "how much time will it take me": 35 s; "what's on my screen": 26-43 s. Nothing was sped up yet, only measured. These numbers decide what I speed up next.
