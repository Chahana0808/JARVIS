"""The HUD's web server.

* GET /                the screen (static/index.html and friends)
* GET /events          a live stream (server-sent events): state changes, what was said, briefings
* GET /api/...         data the screen can ask for by itself: news topic tabs, markets, weather
Everything is on 127.0.0.1 only, so nothing outside this laptop can reach it.
"""
import re
import json
import queue
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import psutil

STATIC = Path(__file__).parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "application/javascript; charset=utf-8", ".svg": "image/svg+xml", ".woff2": "font/woff2",
         ".woff": "font/woff", ".ttf": "font/ttf", ".png": "image/png", ".ico": "image/x-icon",
         ".json": "application/json"}
REPLAYED = ("state", "briefing", "loading", "focus", "choices", "travel", "system", "ambient")   # a new window gets the latest of each


class Hud:
    def __init__(self, port: int = 8765, theme: str = "arc", providers: dict | None = None, config: dict | None = None):
        self.port, self.theme = port, theme
        self.providers = providers or {}          # name -> function(**query), filled in by the engine
        self.config = config or {}                # sent to the page: home city, news topics...
        self.clients: list[queue.Queue] = []
        self.snapshot: dict[str, dict] = {}
        self.lines: list[dict] = []               # the last few things said, replayed to new windows
        self.server: ThreadingHTTPServer | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ events
    def publish(self, kind: str, data: dict | None = None):
        """Send an event to every open screen. Harmless when no screen is open."""
        event = {"kind": kind, "data": data or {}, "t": round(time.time(), 2)}
        with self._lock:
            if kind in REPLAYED:
                self.snapshot[kind] = event
            if kind == "briefing":
                self.snapshot.pop("loading", None)        # the loading animation is over
            if kind == "loading" and not (data or {}).get("what"):
                self.snapshot.pop("loading", None)
            elif kind == "emit" and (data or {}).get("state") in ("heard", "jarvis"):
                self.lines = (self.lines + [event])[-12:]
            clients = list(self.clients)
        for q in clients:
            try:
                q.put_nowait(event)
            except queue.Full:
                pass                              # a stuck window must not block JARVIS

    def replay(self) -> list[dict]:
        with self._lock:
            return list(self.snapshot.values()) + list(self.lines)

    # ------------------------------------------------------------------ the server
    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def start(self) -> str:
        """Start serving in the background (tries the next few ports if one is busy). Returns the address."""
        hud = self
        handler = type("Handler", (_Handler,), {"hud": hud})
        for port in range(self.port, self.port + 10):
            try:
                self.server = _Server(("127.0.0.1", port), handler)
                self.port = self.server.server_address[1]
                break
            except OSError:
                continue
        else:
            raise OSError("no free port for the JARVIS screen")
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        threading.Thread(target=self._sample_system, daemon=True).start()
        return self.url

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

    def _sample_system(self):
        """CPU, memory and battery for the dials, every two seconds."""
        psutil.cpu_percent(None)
        while self.server is not None:
            battery = psutil.sensors_battery()
            self.publish("system", {"cpu": round(psutil.cpu_percent(None)), "ram": round(psutil.virtual_memory().percent),
                                    "battery": round(battery.percent) if battery else None,
                                    "plugged": bool(battery.power_plugged) if battery else None})
            time.sleep(2)

    def show(self, profile_dir: Path | None = None, front: bool = True) -> bool:
        """Make sure the screen is on the desktop: open its window if there is none, and (if `front`)
        bring it above whatever else is open, even from the taskbar or behind other apps."""
        from . import window

        hwnd = window.find_window()
        if hwnd is None:
            if not self.open_window(profile_dir):
                return False
            hwnd = window.wait_for_window(10)
        if hwnd and front:
            window.bring_to_front(hwnd)
        return True

    def open_window(self, profile_dir: Path | None = None) -> bool:
        """Open the screen as an app-style Chrome window with its own clean profile (so it
        never touches your own Chrome profiles)."""
        from ..skills.chrome import chrome_exe

        exe = chrome_exe()
        if not exe:
            return False
        args = [exe, f"--app={self.url}", "--window-size=1320,840", "--no-first-run", "--no-default-browser-check",
                "--disable-extensions", "--disable-sync",
                # keep the throw-away profile small: without these Chrome fills it with about 190 MB of its own downloads
                "--disable-component-update", "--disable-background-networking", "--disable-default-apps",
                "--disable-features=OptimizationHints,OptimizationGuideModelDownloading,Translate,MediaRouter"]
        if profile_dir:
            profile_dir.mkdir(parents=True, exist_ok=True)
            args.append(f"--user-data-dir={profile_dir}")
        try:
            subprocess.Popen(args)
            return True
        except OSError:
            return False


class _Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        """A window closing, the screen locking or the laptop sleeping drops its connection: that is not worth a traceback."""
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError, OSError)):
            return
        super().handle_error(request, client_address)


class _Handler(BaseHTTPRequestHandler):
    hud: Hud = None                               # set by Hud.start()
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):                 # keep the terminal quiet
        pass

    def _json(self, payload, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/events":
            return self._events()
        if url.path == "/api/config":
            return self._json({"theme": self.hud.theme, **self.hud.config})
        if url.path.startswith("/api/"):
            return self._api(url.path[5:], {k: v[0] for k, v in parse_qs(url.query).items()})
        if url.path.startswith("/bg/"):
            return self._background(url.path[4:])
        return self._static(url.path)

    def _background(self, name: str):
        """A theme's backdrop picture that she chose (data/backgrounds/<theme>.jpg / .png / .webp, never committed)."""
        from ..settings import ROOT

        folder = ROOT / "data" / "backgrounds"
        found = next((folder / f"{name}{ext}" for ext in (".jpg", ".jpeg", ".png", ".webp")
                      if re.fullmatch(r"[a-z]{2,12}", name) and (folder / f"{name}{ext}").is_file()), None)
        if found is None:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = found.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", {".png": "image/png", ".webp": "image/webp"}.get(found.suffix.lower(), "image/jpeg"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _api(self, name: str, query: dict):
        provider = self.hud.providers.get(name)
        if provider is None:
            return self._json({"error": "unknown"}, 404)
        try:
            self._json(provider(**query))
        except Exception as exc:                  # a feed was down, a place unknown...
            self._json({"error": f"{type(exc).__name__}: {exc}"}, 502)

    def _static(self, path: str):
        relative = "index.html" if path in ("/", "") else path.lstrip("/")
        target = (STATIC / relative).resolve()
        if STATIC.resolve() not in target.parents and target != STATIC.resolve() or not target.is_file():
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", TYPES.get(target.suffix.lower(), "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _events(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        q: queue.Queue = queue.Queue(maxsize=200)
        with self.hud._lock:
            self.hud.clients.append(q)
        try:
            for event in self.hud.replay():
                self._send(event)
            while True:
                try:
                    self._send(q.get(timeout=15))
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionError, OSError):
            pass
        finally:
            with self.hud._lock:
                if q in self.hud.clients:
                    self.hud.clients.remove(q)

    def _send(self, event: dict):
        self.wfile.write(f"data: {json.dumps(event, ensure_ascii=False)}\n\n".encode("utf-8"))
        self.wfile.flush()
