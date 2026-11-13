# Phase 3 live test: briefings and the JARVIS screen

Plug the laptop in. Start JARVIS **with the screen**:

```powershell
.\.venv\Scripts\python.exe -m jarvis --hud
```

A window with the JARVIS screen opens (its own window, not in your Chrome profiles). The orb says STANDBY. You can also
leave `--hud` out: the first weather / news / markets question opens the screen by itself and brings it to the front.

## Say these (after "Hey Jarvis" or "Jarvis")

| Say | You should see and hear |
|---|---|
| "What's the weather for the next five days?" then "Okay, can I plan a trip?" | The forecast; then the trip check for the same place (green = good, amber = fair, red = avoid) |
| "Will it rain in Goa this weekend?" | The Goa forecast; JARVIS answers about Saturday and Sunday |
| **"What's the news?"** | A loading animation, then a window of the top stories of every section, newest first, each with a few lines. JARVIS gives a **short summary (about 40 seconds)**: the lead story of each section, and **the story he is reading lights up**, with a caption along the bottom. The rest is on screen |
| "Latest news on technology" / "India news" / "Sports news" / "Political news" | One topic, newest first |
| **"Tell me more about the second one"** / "tell me more about this" | A deep dive: the lead story's own opening paragraphs and what other outlets say |
| **"What happened with IBM?"** / "latest news on Microsoft" | Any subject, explained the same way |
| **"How is the stock market doing?"** | A window with every chart (Nifty, Sensex and your watchlist), the market mood, and a written read of each. He speaks a **short summary (about 40 seconds)**: the mood, each index, the strongest and weakest share. Move the pointer over a chart; try 1M / 3M / 6M |
| "How is Reliance and Apple doing?" then "How about TCS?" | Just those; Apple is looked up by name |
| "Show me your screen" | The screen comes to the front, **even if other apps are covering it** or it is minimised |
| "How long does it take to get to Goa?" | The trip table, then the numbered Chrome profile list; answer "first one" |
| **While he is reading, say "stop"** | He cuts off at once and says "Of course" or similar. Then say "tell me more about this" |
| "Search the web for stock market news" | Still a Google search, not a briefing |

## Look at

* The orb: the J is exactly in the middle; standby is dim and slow, listening has ripples, processing spins fast, speaking pulses with a ring of bars.
* The background: radar, scrolling data columns, rulers, corner brackets, drifting particles, WAKE / BRAIN / VOICE labels around the orb, an activity log on the left.
* The lettering is now Orbitron and Rajdhani.
* The news and market windows stay up while he reads and close by themselves a couple of minutes after (Esc, the x, or click outside also close them; the pointer over a window keeps it open).
* Unplug the internet and ask for the news: JARVIS says the feed is unreachable and the loading animation goes away.

## Tell me

* **Is the spoken summary the right length?** Change it in `config/briefings.yaml` (`digest_spoken`, `digest_summary_chars`, `spoken_summary_chars`, `deep_chars`).
* **Does "stop" work with your speakers?** (Known to be unreliable after the 2026-11-13 test; being fixed. See the journal.) If his own voice sometimes stops him, raise `interrupt.margin` in `config/settings.yaml` (try 3.0); if "stop" is often missed, lower it (try 1.6), or use the headset. Turn it off with `interrupt.enabled: false`.
* Whether the digest is the right length. Change the sections and the number of stories in `config/briefings.yaml` (`digest`, `digest_per_topic`, `spoken`).
* Your real **stock watchlist** and news feeds.
* Anything that looks or moves wrong. Screenshots help.

Preview without the microphone: `.\.venv\Scripts\python.exe -m jarvis --hud-demo` plays a scripted conversation with made-up data.
