# Phase 4 live test: system control

Start JARVIS with the screen as usual (`.\.venv\Scripts\python.exe -m jarvis --hud`). Nothing in this list deletes or force-quits
anything. Windows are closed the polite way (like pressing the x), so an app with unsaved work asks you first.

## Say these (after "Hey Jarvis" or "Jarvis")

| Say | You should see and hear |
|---|---|
| "What's open?" / "What apps do I have open?" | A grid of open apps on the screen (the one in front is lit, protected ones are marked) and a short spoken list |
| "Which window is in front?" / "What am I looking at?" | The app in front (the JARVIS screen itself is skipped), with its page or file name |
| "Which video is playing?" (with a YouTube tab open) | The video title, read from the window title. Spotify's track shows the same way |
| "Close Calculator" (open it first) | It closes; the screen lists what is left |
| "Close Spotify and Zoom" | Both close (any that is not open is named) |
| **"Close Chrome"** | A **confirmation** (the list on screen, "say yes"). Say "no": nothing happens. Say it again and "yes": the browser windows close. The JARVIS screen is never closed |
| **"Turn off all the open apps and end all tasks"** | The list of what will close and what stays (the terminal JARVIS runs in, the JARVIS screen, File Explorer, Claude, VS Code); nothing closes until you say "yes". An app that asks "save changes?" is reported as still open, not forced |
| "Can you look at my storage?" / "How much RAM is free?" / "How's my laptop doing?" | Rings for processor, memory, storage, battery (amber and red when high), and one spoken line |
| "Is Bluetooth on?" then "Turn Bluetooth off" / "Turn Bluetooth on" | The state is read back from Windows before he says "done" |
| "Volume up" / "a little quieter" / "mute" / "set the volume to 40" | Uses the keyboard's volume keys (2 percent each); "mute" toggles |
| "Lock my laptop" | He says "Locking the screen" and Windows locks |
| "Turn off the screen" | The display goes off; touch a key to wake it |
| "Start the screen saver" | Your screen saver if one is set; otherwise he says so and turns the display off |

## Look at
* The new sheets: **Open apps**, **Close these apps?**, **This laptop**, and the single-line cards for Bluetooth and volume. They use the same blue style, rise in, and close by themselves.
* Anything you would like in the protected list: `config/system.yaml` (`protected:`).

## Not in this round
Wi-Fi, brightness, shut down and restart still answer "that's on my list" (they need a yes flow with a countdown). Reading the
screen's text comes in Phase 6.

## Tell me
* Names he says wrongly for your apps, or apps he cannot find ("close X" says it can't see X open).
* Whether the confirmation for "close everything" feels right, and whether VS Code and Claude belong on the protected list.
