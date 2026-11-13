# JARVIS UI design brief

Written 2026-11-12 from C's request and three inspiration images (kept locally in
`design/inspiration/`, not in git because they are other people's artwork). This brief
governs every screen JARVIS shows. The dashboard itself is built in Phase 3.

## The request, in C's words

"Very JARVIS-like: techy and advanced looking UI ... smooth CSS transitions and impressive
components on the screen, if possible keep it interactive and moving too."

## What the inspiration images have in common

| Image | What it shows | What we take from it |
|---|---|---|
| `01_blue_ring_hud` | Deep navy grid; the word JARVIS inside concentric glowing rings, dotted tick circles, arc segments; small radial widgets joined by thin connector lines; a bar chart | **The core "orb"**: concentric rings around a centre, connector lines and nodes, grid backdrop |
| `02_dense_desktop_hud` | A full desktop HUD: central radial launcher, big clock/date tiles, system monitors, live graphs, app shortcut list | **Information density**: many small live panels around a centre; launcher arcs; system stats |
| `03_neon_violet_dashboard` | Card grid with cut corners; circular gauges (CPU, storage), large clock ring, sparklines, weather card, media player, quick-launch dial, calendar, notifications | **Card system**: angled-corner panels, ring gauges with big numbers, sparklines, weather/briefing cards |

## Design language

- **Background:** near-black navy (about `#050914`) with a faint grid and a soft radial glow behind the core. Never flat grey or white.
- **Colour themes (switchable by voice or setting):**
  - *Arc* (default, images 1–2): cyan `#22d3ee` and electric blue `#3b82f6` on navy.
  - *Neon Violet* (image 3): magenta `#e946ff` and violet `#8b5cf6` with cyan highlights.
  - Meaning colours stay fixed in both: green = good/up, red = bad/down, amber = caution.
- **Shapes:** concentric rings, arcs and dotted tick circles; panels with cut (angled) corners and thin glowing borders; thin connector lines ending in small nodes.
- **Type:** a techno display face for titles and big numbers, a clean sans for text, a mono face for data. Everything must work offline, so fonts are bundled locally (candidates: Orbitron / Rajdhani / Exo 2, open-licensed; a one-time download that needs C's yes). Fallback already on Windows: Bahnschrift and Consolas.
- **Numbers first:** big figures, ring gauges, sparklines and green/red arrows. C should not have to read paragraphs.

## Motion (the "alive" part)

| Element | Behaviour |
|---|---|
| Core orb | Always moving: rings rotate at different speeds and directions. It shows JARVIS's state: **sleeping** (slow, dim), **listening** (bright, rings pulse with mic level), **thinking** (fast spin, arc sweep), **speaking** (waveform ripples in time with the voice) |
| Panels | Slide and fade in with easing when a briefing arrives; rearrange smoothly; gentle border "scan" shimmer |
| Numbers | Count up to their value; gauges sweep to position; sparklines draw themselves left to right |
| Background | Slow drifting grid/particles; occasional data "ticks" along connector lines |
| Interaction | Hover glow and lift on cards; click a card to expand it; click the orb to talk (same as the wake word); theme switch with a cross-fade |

## Screens

1. **Idle HUD:** orb in the centre; around it, clock/date, weather now, battery, CPU/RAM gauges, today's agenda, last few commands.
2. **Briefing views:** news (headline cards), markets (index tiles with sparklines and a watchlist), weather (five day cards with a good/okay/avoid trip verdict).
3. **Conversation strip:** what JARVIS heard and what it said, as a live transcript.
4. **Confirmation overlay:** for risky actions, a clear panel listing what will happen and "say yes to confirm".

## Technical rules

- A local web page (HTML + CSS + a little JavaScript, canvas for the orb) served by the Python backend and opened in a Chrome app window. No Electron (saves about 300 MB RAM).
- The backend pushes state and data over a local WebSocket (`127.0.0.1` only).
- Animate with CSS transforms and opacity so it stays smooth on integrated graphics; pause animations when the window is hidden; respect "reduce motion".
- Works fully offline; no CDN links.
- Target: under about 150 MB RAM for the window, and no noticeable CPU use while idle.

## Rules that came from C's own feedback (2026-11-13)

1. **Every feature gets its place on the screen.** When a skill is added, design how it looks and moves in the same style
   (sheet or panel, loading animation, entrance transitions, the thing being spoken about lighting up) and look at it in the
   browser pane before calling the feature done. The CSS is expected to keep changing as features are added.
2. **Blue (Arc) is the theme.** Neon Violet was tried and she does not like it; it stays available but is not to be polished,
   and may be replaced by another palette later.
3. **The screen should get denser and more technical as JARVIS gains features** ("a lot of things on my screen"). The idle
   screen now has radar, data streams, rulers, corner brackets, particles, orbit labels and an activity log; expect more
   panels later (a map, live telemetry, calendar, system control states).
4. The big sheets (news digest, deep dive, markets) are whole windows, not cards: they stay up while JARVIS reads and close
   a couple of minutes after he finishes.

## As built (Phase 3)

* Files: `jarvis/hud/static/index.html`, `hud.css`, `hud.js` (orb, panels, events), `sheets.js` (news, markets, loader, focus, caption), `system.js` (Phase 4: open apps, "close these?" confirmation, laptop status rings, one-line action card),
  `fonts/` (Orbitron and Rajdhani, SIL OFL, with their licences). Server: `jarvis/hud/server.py` (events over Server-Sent
  Events, not WebSockets: simpler, standard library only). Window handling: `jarvis/hud/window.py`.
* Events the page understands: `state` (orb mood), `emit` (transcript and activity log), `loading`, `briefing` (weather, news,
  digest, deepdive, markets), `focus` (which story or chart is being read), `choices`, `travel`, `system`.
* Orb moods: standby, listening (ripples), processing (fast counter-rotation), speaking (pulsing core and audio-bar ring).
* Preview with made-up data: `python -m jarvis --hud-demo`.

## Open choices for C

1. Which colour theme to keep as the second one (or none): decide after more features exist.
