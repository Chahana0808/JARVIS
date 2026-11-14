# Phase 4 live test: system control (second round)

Start JARVIS with the screen as usual (`.\.venv\Scripts\python.exe -m jarvis --hud`). Windows are closed the polite way (like
pressing the x), so an app with unsaved work asks you first. Only the terminal JARVIS runs in and the JARVIS screen are protected.

## Say these (after "Hey Jarvis" or "Jarvis")

| Say | You should see and hear |
|---|---|
| "What's open?" / "Which window is up right now?" / "Which video is playing?" | The open apps on the screen and a short spoken answer; the video title comes from the window title |
| "Close Calculator" | It closes at once (idle apps need no question) |
| **"Close Claude"** (while a task is running in it) | **"Claude is running bash, powershell. Do you still want me to close it?"** Yes closes it, no leaves it |
| "Close File Explorer" | It closes (it is no longer protected) |
| **"Close everything" / "Turn off all the open apps and end all tasks"** | The list on screen and one "say yes". After the yes he closes everything calm, then asks again about any app that looks busy. The terminal and the JARVIS screen stay |
| "Close Chrome" | A confirmation first (browsers can lose tabs), then the busy check |
| "Can you look at my storage?" / "How much RAM is free?" / "How's my laptop doing?" | Rings on the screen and one spoken line |
| **"Is my internet on?" / "Which Wi-Fi am I connected to?"** | Online or not, and the Wi-Fi name and signal |
| **"Is my energy saver on?" / "Is my hotspot on?" / "Is night light on?" / "Is airplane mode on?"** | Read from Windows. Asking him to *change* one is declined ("I only read it") |
| "Is Bluetooth on?" then "Turn Bluetooth on" / "off" | Read back from Windows before he says "done" |
| "Volume up" / "a little quieter" / "mute" / "unmute" / "set the volume to 40" | The real level is read from Windows ("Volume is at 52 percent"). If Windows will not give the audio controls he uses the volume keys and says so on screen |
| "Lock my laptop" | He says "Locking the screen" and Windows locks. **Turning the screen off and the screen saver are gone**: he politely declines |
| **"Open the Pictures folder" / "Open my downloads" / "Open file explorer and open the pictures folder in it"** | File Explorer opens at that folder (Windows' own shortcuts for the usual ones, your own folders by name, "C drive") |

## "Stop" and "continue"

| Do | Should happen |
|---|---|
| While he reads the news or the market, say **"stop"**, **"that's enough"**, **"I'm done"**, **"thank you Jarvis"** (at a normal volume this time) | He cuts off at once and says "Of course" or similar. The terminal prints `[overheard] ... → STOP` |
| Press **STOP** on the screen (it appears while he speaks) or **Esc** | The sure way: he stops at once |
| After he stops, say **"continue"**, **"continue with the news"**, **"carry on"**, **"where were we"** | He picks up from the passage he was cut off in |
| Watch the terminal while he talks | `[overheard] “...” → ignored: his own voice` or `heard, not a stop` lines show what the listener heard. **Paste those lines if "stop" ever fails** |

If his own voice ever stops him, raise `interrupt.margin` in `config/settings.yaml` (1.4 now; try 2.0). If "stop" is missed, lower it (try 1.1) or use the headset.

## Tell me
* Whether "stop" works at a normal volume now (and the `[overheard]` lines if not).
* Whether the busy warning feels right (it looks at processor use and commands running underneath).
* Whether night light, hotspot and energy saver read correctly for how you have them set.
* Anything he cannot find or says wrongly.

## Added 2026-11-14 (third round)
* **Pop-ups leave by themselves** a few seconds after he finishes speaking; a question (which profile? close these apps?) vanishes the moment you answer; pointing at one keeps it open. Change the waits under `hud:` in `config/settings.yaml`.
* **System answers (what's open, status, settings, Bluetooth, volume, folders, closing) never bring the JARVIS screen up** by themselves. Weather, news, markets and "show me your screen" still do.
* **Say it your own way**: "show me yourself", "where are you", "turn off the Bluetooth", "get Claude out of here", "I can't hear you", "how much room is left on my hard drive"... If a rule does not know the wording the language model rewrites it and the rules run it (the terminal prints `(understood as)`). Tell me any wording that still fails.
