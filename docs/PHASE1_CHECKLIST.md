# Phase 1 voice checklist (for C to run)

Claude can replay recordings but cannot hear the live microphone or the speakers, so
this part is yours. It takes about ten minutes. **Plug the laptop in first**: on
battery everything is about three times slower.

## Start JARVIS

```powershell
cd C:\VSCodes\Soul_Projects\JARVIS
.\.venv\Scripts\python.exe -m jarvis
```

Wait for `[sleeping] say "Hey Jarvis"` (about 15 seconds the first time). Stop it any
time with **Ctrl+C**, or by saying "Hey Jarvis, goodbye".

The window shows what JARVIS is doing: `[wake]`, `[heard] ...`, `[understood] ...`,
`[jarvis] ...`. If something goes wrong, copy those lines to Claude.

## The ten checks

| # | Say | Expected |
|---|---|---|
| 1 | "Hey Jarvis" (then wait) | Lewis answers "Yes, C?" or similar within about 2 seconds |
| 2 | ...then "What time is it?" | The correct time, spoken |
| 3 | "Hey Jarvis, open Calculator" (one breath) | Calculator opens; Lewis confirms |
| 4 | "Hey Jarvis, open WhatsApp, LinkedIn and Spotify" | All three open; "All three are up" or similar |
| 5 | Right after a reply, without the wake word: "What's my battery?" | Battery percentage (the follow-up window lasts 8 seconds) |
| 6 | "Hey Jarvis, open YouTube" | YouTube opens in your browser |
| 7 | "Hey Jarvis, open Photoshop" (not installed) | "I couldn't find photoshop..." and nothing opens |
| 8 | "Hey Jarvis, turn off Bluetooth" | An honest "not yet, that comes in phase 4" |
| 9 | "Hey Jarvis, tell me a joke" | A short joke in JARVIS's manner (first one takes several seconds while the model loads) |
| 10 | Talk normally for a minute without saying his name | He stays asleep |

Extras worth trying:
- Plain "Jarvis" (no "Hey"). Expected to work on the headset and be hit-or-miss on the laptop mic.
- "Guest mode on" then a command: no pet names. "Guest mode off" restores them.
- Try checks 1 to 5 once on the headset and once on the laptop mic with speakers.

## What to tell Claude afterwards

For each check: worked / didn't, and roughly how long the reply took. Also:
1. Does Lewis sound right at this speed and volume?
2. Did he ever wake when he shouldn't, or cut you off mid-sentence?
3. Are the pet names too frequent, too rare, or about right?
4. Is the 8-second follow-up window useful or annoying?

## If it misbehaves

| Problem | Try |
|---|---|
| Wrong microphone | `.\.venv\Scripts\python.exe -m jarvis --list-devices`, then add `--device <number>` |
| Doesn't wake | Speak a little closer; or lower `wake.threshold` to 0.4 in `config/settings.yaml` |
| Wakes by itself | Raise `wake.threshold` to 0.6 |
| Cuts you off too early | Raise `listen.end_silence_s` to 1.0 |
| No microphone handy | `.\.venv\Scripts\python.exe -m jarvis --type` and type the commands instead |
