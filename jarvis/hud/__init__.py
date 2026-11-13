"""The JARVIS screen: a local web page (animated HUD) fed live by the assistant.

server.py  the tiny web server + live event feed (standard library only)
static/    the page itself: index.html, hud.css, hud.js
sample.py  made-up data, so the screen can be previewed without the network
"""
from .server import Hud

__all__ = ["Hud"]
