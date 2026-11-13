# Phase 3 live test: briefings and the JARVIS screen

Plug the laptop in. Start JARVIS **with the screen**:

```powershell
.\.venv\Scripts\python.exe -m jarvis --hud
```

A window with the JARVIS screen opens (its own window, not in your Chrome profiles). The orb says STANDBY. You can also
leave it out: the first weather / news / markets question opens the screen by itself.

## Say these (after "Hey Jarvis" or "Jarvis")

| Say | You should see and hear |
|---|---|
| "What's the weather for the next five days? Can I plan a trip?" | A sheet with today's weather and five day cards (green = good, amber = fair, red = avoid) and a "Trip check" line; JARVIS names the best days |
| "Will it rain in Goa this weekend?" | The Goa forecast; JARVIS answers about Saturday and Sunday |
| "Weather tomorrow" | The sheet, and one sentence about tomorrow |
| "Latest news on technology" | Headlines with topic tabs (click a tab to change topic); JARVIS reads two headlines |
| "What's the news?" / "India news" / "Sports news" | Top stories or that topic |
| "How is the stock market doing?" | Nifty 50, Sensex and your watchlist with 30-day lines; JARVIS gives the indices and the biggest mover |
| "How is Reliance doing?" / "How is TCS doing?" | Just that share |
| "Show me your screen" | The screen opens (or comes forward) |
| "How long does it take to get to Goa?" | The trip table (car, plane, bike, on foot) and then the numbered Chrome profile list; answer "first one" and the list goes away (the trip table stays up a little longer) |
| "Search the web for stock market news" | Still a Google search, not a briefing |

Also try the **colour button** (top right): Arc blue and Neon Violet. The choice is remembered.

## Look at

* The orb: standby is dim and slow; listening has ripples; processing spins fast; speaking pulses with a ring of bars.
* The side panels fill themselves (weather for your home city, markets, headlines) and refresh by themselves.
* A sheet closes by itself after a while, with the x, with Esc, or by clicking outside. While the pointer is over it, it stays.
* Unplug the internet and ask for the news: JARVIS should say the feed is unreachable, and nothing breaks.

## Tell me

* What to change in `config/briefings.yaml`: your **stock watchlist**, **news topics**, trip limits (how much rain is "avoid").
* Which theme you want as the default (`hud.theme` in `config/settings.yaml`).
* Anything that looks or moves wrong. Screenshots help.
* Yes or no to bundling two open-licence fonts (Orbitron and Rajdhani) so the lettering looks more film-like.

Preview without the microphone: `.\.venv\Scripts\python.exe -m jarvis --hud-demo` plays a scripted conversation with made-up data.
