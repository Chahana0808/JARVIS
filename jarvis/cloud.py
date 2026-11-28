"""The optional online brain (DeepSeek) for plain conversation, and the gate that decides when it may be used.

THE RULE: only an ordinary chat or "explain this" question, with nothing personal in it, may ever leave this laptop. Everything else
(screen reading, WhatsApp, email, files, system status, rewriting commands, classifying) stays on the local model, always: those
callers never come through here at all. The gate below is a second lock on the one path that can go out: it keeps a question local
if it mentions her contacts, messages, screen, files, accounts, numbers, addresses, or anything about her own machine or life.

What is sent to the cloud: the fixed persona prompt (no personal data), the earlier turns of this chat that passed the same gate,
and the one question. Never the date/time/battery note, never her name, never anything read from the screen.
"""
import json
import os
import re
import urllib.request
from collections import deque

from .settings import CONFIG, load_yaml

# Words that make a question personal, or about her own machine, accounts or screen. Any one of them keeps it local.
_PRIVATE_WORDS = re.compile(
    r"\b(?:whatsapp|gmail|e-?mails?|mails?|inbox|messages?|texts?|dm|chats?|contacts?|screen|window|windows|tabs?|clipboard|"
    r"files?|folders?|documents?|downloads?|desktop|passwords?|otp|pin|passcode|login|bank|account|card|salary|"
    r"laptop|computer|pc|system|battery|wi-?fi|bluetooth|volume|brightness|storage|memory|ram|cpu|"
    r"profile|calendar|appointments?|meetings?|schedule|reminders?|"
    r"mom|mum|mother|dad|father|wife|husband|boyfriend|girlfriend|partner|sister|brother|friend|friends|boss|manager|"
    r"colleague|teacher|professor|doctor|therapist|diagnos\w+|medication|prescription|health|"
    r"my|mine|myself|our|ours|home|house|address|location)\b",
    re.IGNORECASE)
_PRIVATE_SHAPES = re.compile(
    r"[\w.+-]+@[\w-]+\.\w+"            # an email address
    r"|\b(?:https?://|www\.)\S+"       # a link
    r"|\+?\d[\d\s-]{6,}\d"             # a phone or account number
    r"|\b\d{5,}\b",                    # any long number
    re.IGNORECASE)


def _private_names() -> set[str]:
    """Names and places she keeps in her own private files: any of them in a question keeps it local."""
    names: set[str] = set()
    try:
        from .compose import name_parts

        for who in (load_yaml("local_contacts") or {}):
            names.update(name_parts(str(who)))
        home = str(load_yaml("local_home").get("city") or "").lower()
        names.update(part for part in home.split() if len(part) > 2)
    except Exception:
        pass
    return names


def privacy_check(text: str, names: set[str] | None = None) -> str:
    """"" if the question is safe to send; otherwise a short reason why it must stay on this laptop."""
    if _PRIVATE_SHAPES.search(text):
        return "contains an address, link or number"
    word = _PRIVATE_WORDS.search(text)
    if word:
        return f"mentions '{word.group(0).lower()}'"
    spoken = set(re.findall(r"[a-z']+", text.lower()))
    for name in (_private_names() if names is None else names):
        if name in spoken:
            return "mentions a name from her private files"
    return ""


class CloudBrain:
    """Streams a chat reply from DeepSeek's OpenAI-style API (plain urllib, nothing to install)."""

    URL = "https://api.deepseek.com/chat/completions"

    def __init__(self, cfg=None):
        self.cfg = cfg
        self.last_reason = ""            # why the last question stayed local (for the [timing] line)
        self.failed_at = 0.0             # when the service last failed: we do not retry for a minute

    # ---- configuration
    @property
    def enabled(self) -> bool:
        return bool(getattr(self.cfg, "enabled", False)) if self.cfg is not None else False

    @property
    def model(self) -> str:
        return str(getattr(self.cfg, "model", "deepseek-chat"))

    def api_key(self) -> str:
        """The key lives only in the environment variable DEEPSEEK_API_KEY or in config/local_deepseek.yaml (never committed)."""
        key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        if not key:
            key = str((load_yaml("local_deepseek") or {}).get("api_key") or "").strip()
        return "" if key.lower().startswith(("paste", "your", "sk-xxx")) else key

    def usable(self) -> str:
        """"" if the online brain is switched on, has a key and has not just failed; otherwise why not."""
        import time

        if not self.enabled:
            return "online brain is off"
        if not self.api_key():
            return "no API key yet"
        if self.failed_at and time.monotonic() - self.failed_at < 60:
            return "online brain failed a moment ago"
        return ""

    def allowed(self, text: str, needs_now: bool = False) -> bool:
        """May THIS question go to the cloud? Sets last_reason when it may not."""
        self.last_reason = self.usable()
        if not self.last_reason:
            self.last_reason = privacy_check(text)          # (the time note holds only the date and time now: nothing private)
        return not self.last_reason

    def complete(self, messages: list[dict], max_tokens: int, timeout: float | None = None) -> str:
        """The whole reply as one text (for writing the body of a message). Raises on any trouble."""
        saved = getattr(self.cfg, "timeout_s", 8)
        try:
            if timeout is not None and self.cfg is not None:
                self.cfg.timeout_s = timeout
            return "".join(self.stream(messages, max_tokens)).strip()
        finally:
            if timeout is not None and self.cfg is not None:
                self.cfg.timeout_s = saved

    # ---- the call
    def stream(self, messages: list[dict], max_tokens: int):
        """Yield the reply text piece by piece. Raises on any trouble (the caller then falls back to the local model)."""
        body = json.dumps({"model": self.model, "messages": messages, "stream": True, "temperature": 0.75,
                           "max_tokens": max_tokens}).encode()
        request = urllib.request.Request(self.URL, data=body, method="POST", headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {self.api_key()}"})
        timeout = float(getattr(self.cfg, "timeout_s", 8))
        with urllib.request.urlopen(request, timeout=timeout) as response:
            for raw in response:
                line = raw.decode("utf-8", "ignore").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    delta = json.loads(data)["choices"][0]["delta"].get("content") or ""
                except (ValueError, KeyError, IndexError):
                    continue
                if delta:
                    yield delta

