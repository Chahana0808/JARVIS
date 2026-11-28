"""The engine: the loop that listens, understands, acts and replies.

    sleeping --"Hey Jarvis"--> listening --> understanding --> acting --> speaking
        ^                                                                    |
        +---------- (8 s follow-up window: talk again without the wake word) +
"""
import collections
import contextlib
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import numpy as np
import psutil

from . import router
from .audit import AuditLog
from .interrupt import BargeIn, is_stop
from .listen import Recording, gain_for, load_vad, record_command
from . import llm
from .llm import Brain, BrainOffline, SkillRequested
from .persona import Persona, join_names
from .router import Command
from .settings import CONFIG, ROOT, load_settings, load_yaml
from .hud import window as hud_window
from .skills import basics, chrome, folders, hands as hands_skill, markets, news, screen, timezones, travel, web
from .skills import whatsapp as wa_skill
from .engine_mail import MailMixin
from .engine_calendar import CalendarMixin
from .compose import parse_edit
from .cloud import privacy_check
from .skills.apps import AppIndex, Match, find_all, open_apps_split, open_uri
from .skills.briefings import BriefingError, Briefings
from .skills.system import BROWSERS, DryApi, SystemControl
from .speak import Voice
from .stt import Transcriber

_DICTATING = re.compile(r"\b(?:e-?mails?|mail|message|whatsapp|text)\b.*\b(?:to|that|saying|about|because|regarding|telling|asking|"
                        r"mention|describing|explaining|containing)\b|^\W*(?:also |and )?(?:mention|add|say|write|tell (?:him|her|them))\b", re.I)
# Desktop apps that are also websites: named with a Chrome profile (or "in Chrome"), the website opens in that profile.
WEB_TWINS = {"claude": "https://claude.ai/new", "chatgpt": "https://chatgpt.com", "whatsapp": "https://web.whatsapp.com",
             "spotify": "https://open.spotify.com", "telegram": "https://web.telegram.org", "microsoft teams": "https://teams.microsoft.com",
             "outlook": "https://outlook.live.com", "notion": "https://www.notion.so", "slack": "https://app.slack.com",
             "discord": "https://discord.com/app", "perplexity": "https://www.perplexity.ai", "zoom": "https://app.zoom.us",
             "linkedin": "https://www.linkedin.com", "instagram": "https://www.instagram.com", "netflix": "https://www.netflix.com"}
_COUNT_PHRASES = {2: "Both", 3: "All three", 4: "All four", 5: "All five"}
# The clock is only handed to the language model when the question is about time or dates: given it every time, the
# small model kept announcing "The time is now 8:58 AM" after unrelated answers (seen in C's live log).
_TIME_TALK = re.compile(r"\b(?:time|date|day|today|tonight|tomorrow|yesterday|week|weekend|month|year|morning|afternoon|evening|"
                        r"night|late|early|clock|o'?clock|birthday|schedule|holiday|monday|tuesday|wednesday|thursday|friday|"
                        r"saturday|sunday|january|february|march|april|may|june|july|august|september|october|november|december)\b",
                        re.IGNORECASE)
# What the language model's "say it another way" may lead to (everything else must be asked for in words the rules know)
_REWRITE_OK = {"show_hud", "windows", "close_apps", "open_folder", "status", "setting", "bluetooth", "volume", "screen", "resume",
               "time", "date", "battery", "farewell", "briefing_weather", "briefing_news", "briefing_markets",
               "wifi", "brightness"}
_YES = re.compile(r"(?:(?:yes|yeah|yep|yup|sure|ok|okay|please|absolutely|definitely|why not|go on|go ahead|do|explain(?: it| that| this| please)?|"
                  r"tell me(?: more)?|that would be (?:nice|great|good)|i(?:'d| would) like that)[\s,]*)+")
_NO = re.compile(r"(?:no|nope|nah|not now|no thanks?|no thank you|never ?mind|that'?s (?:ok|okay|fine|all)|skip(?: it)?|cancel|stop|leave it)(?: please)?")
_WA_YES = re.compile(r"(?:(?:yes|yeah|yep|yup|yea|sure|ok|okay|alright|all right|please|absolutely|definitely|affirmative|fine|good|great|"
                     r"perfect|correct|right|that'?s (?:right|good|fine|correct)|looks good|sounds good|go ahead|go on|send it|send that|"
                     r"send the message|send it off|send away|send|proceed|confirm(?:ed)?|do it|fire away|ship it|"
                     r"and send it|and send|and|then|now)[\s,]*)+")
_WA_STRONG_YES = re.compile(r"\b(?:yes|yeah|yep|yup|yea|sure|ok|okay|alright|all right|absolutely|definitely|affirmative|go ahead|go on|send|"
                            r"proceed|confirm|confirmed|do it|fire away|ship it|looks good|sounds good|that'?s (?:right|good|fine|correct))\b")
_WA_READ_YES = re.compile(r"(?:(?:yes|yeah|yep|yup|sure|ok|okay|please)[\s,]+)*(?:read|play)(?: them| it| those| these| all| the messages| them all)?"
                          r"(?: out| aloud| to me| out loud)*(?: please)?")
_WA_NO = re.compile(r"(?:no|nope|nah|not yet|not now|wait|hold on|hold it|stop|negative|no thanks?|no thank you|don'?t(?: send(?: it)?)?|"
                    r"do not(?: send(?: it)?)?|leave it|keep it|not that|never ?mind|that'?s (?:ok|okay|fine|all)|skip(?: it)?)"
                    r"(?: please| yet| now| for now)?")
_WA_DROP = re.compile(r"(?:(?:no|ok|okay|yes|please|just)[\s,]+)?(?:throw (?:it|that|this) away|(?:drop|discard|delete|erase|scrap|remove|clear|trash|abort|dismiss|bin|"
                      r"throw away|cancel|forget)(?: it| that| this| the message| the draft| the reply| the text| it all| everything| all| about it)?"
                      r"(?: please| now)?)|never ?mind|start over|start again")
_WA_REPLACE = [re.compile(pattern) for pattern in (
    r"(?:replace|change|swap|update|edit|rewrite|redo|fix)(?: (?:it|that|this|the (?:message|reply|text|draft)|the previous (?:message|reply|text)|"
    r"my (?:message|reply)))?(?: (?:with|to|by|into))?(?: (?:this|the new|the following|that|my new) (?:reply|message|text|one|line))? (?P<text>.+)",
    r"(?:make it|make that|make the (?:message|reply)|say|write|type|put|use)\s+(?P<text>.+)",
    r"(?:(?:no|actually|instead|wait|sorry|oops|hmm|okay|ok)[\s,]+)+(?:say|write|type|put|send|tell (?:him|her|them)(?: that)?|make it|make that|"
    r"reply|let'?s say|how about|use|just say|it should (?:be|say|read))\s+(?P<text>.+)",
    r"(?:say|write|type|put|use|make it|make that|send|reply|tell (?:him|her|them)(?: that)?)\s+(?P<text>.+?)\s+instead",
    r"the (?:message|reply|text) (?:should|must|needs to) (?:be|say|read)\s+(?P<text>.+)",
    r"(?:instead(?: of that)?|rather)[\s,]+(?P<text>.+)",
)]
_WA_ADD = re.compile(r"(?:add|append|also say|and also say|and add|also add|add to (?:it|that|the message))\s+(?P<text>.+)")
_MY_SCREEN = "The JARVIS screen"             # how system.py names JARVIS's own window (always protected)
_SYSTEM_INTENTS = {"windows", "close_apps", "status", "screen", "bluetooth", "volume", "setting", "open_folder",
                   "not_allowed", "wifi", "wifi_connect", "brightness"}                 # Phase 4
_SETTING_LABELS = {"internet": "Internet", "wifi": "Wi-Fi", "energy_saver": "Energy saver", "hotspot": "Mobile hotspot",
                   "night_light": "Night light", "airplane": "Airplane mode"}
_SETTING_ICONS = {"internet": "◎", "wifi": "◎", "energy_saver": "⚡", "hotspot": "◉",
                  "night_light": "☾", "airplane": "✈"}
_REPEATABLE = {"open_apps", "web_search", "travel", "time", "date", "battery", "maths",
               "briefing_weather", "briefing_news", "briefing_markets"}   # "do it again" can redo these
# What the screen's glowing orb should be doing for each thing JARVIS reports.
_ORB = {"starting": "thinking", "sleeping": "sleeping", "standby": "sleeping", "stopped": "sleeping", "wake": "listening",
        "listening": "listening", "understood": "thinking", "jarvis": "speaking"}

# "send a message to <name> i will be late": words that show the end of the name and the start of the message itself.
_MESSAGE_WORDS = re.compile(r"\b(?:i|i'?ll|i'?m|i'?ve|we|we'?ll|you|u|are|is|will|can|could|would|please|hello|hi|hey|thanks|thank|"
                            r"happy|good|sorry|call|come|meet|let|don'?t|do|did|where|when|what|how|why)\b", re.IGNORECASE)

# Words that, said while he is waiting for an answer (which profile? from where?), mean "forget it" (not "thank you", which is no answer).
_MEANS_STOP = re.compile(r"\b(?:stop|enough|quiet|silence|pause|cancel|shush|hush|shut up|never ?mind|that will do|that'?ll do|i'?m done|"
                         r"that'?s all)\b", re.IGNORECASE)

# A sentence that stops on one of these words was cut off mid-thought (found in testing:
# "What time will it take me to travel from here to..." and a pause while thinking).
_UNFINISHED = re.compile(r"(?:\b(?:to|from|and|the|a|an|in|on|for|of|at|with|about|into|then|or|my|is|are|than|"
                         r"how|what|if|search|open)\b|\.\.\.|â€¦|,)[\s.]*$", re.IGNORECASE)


class Jarvis(MailMixin, CalendarMixin):
    def __init__(self, source=None, dry_run: bool = False, mute: bool = False, log: bool = True,
                 cfg=None, quiet: bool = False):
        """source   where audio comes from (None = typed text only)
        dry_run  understand and reply, but don't really open anything
        mute     make no sound
        """
        self.cfg = cfg or load_settings()
        self.source = source
        self.dry_run = dry_run
        self.quiet = quiet
        self.running = True
        self.persona = Persona()
        self.audit = AuditLog(enabled=log)
        self.apps = AppIndex().load()
        self.chrome_cfg = chrome.load_chrome_settings()
        self.chrome_aliases = self.chrome_cfg.get("aliases") or {}
        self.profiles = chrome.list_profiles()          # your Chrome profiles, read live
        # The numbering you can say ("second one"): your `order:` list in local_chrome.yaml first.
        self.profile_order = chrome.ordered(self.profiles, self.chrome_cfg.get("order"), self.chrome_aliases)
        self._pending = None                            # a question JARVIS has asked and is waiting on
        self.barge_vad = None                           # a second voice detector, for hearing "stop" while he talks
        self._barge = None
        self._barge_depth = 0
        self._speaker = None                            # her voiceprint check (speaker.py), loaded when listening starts
        self.standby = False                            # "go to sleep" / space bar: only "Hey Jarvis" wakes him (see standby.py)
        self._sleep_now = threading.Event()             # set the moment she asks: listening and the follow-up window stop
        self._awake = False                             # listening, thinking or talking (the space bar only counts then)
        self.recent_said = collections.deque(maxlen=8)  # his last few passages (to tell his echo from your voice)
        self.context = None                            # what was just shown: weather / news / markets (for follow-ups)
        self.hud = None                                # the JARVIS screen (see start_hud); None = no screen
        # Where trips start from ("here"): your city, set under `home:` in config/settings.yaml.
        # (A city you said aloud, "my home is X", is kept in the private file config/local_home.yaml.)
        self.home_city = str(load_yaml("local_home").get("city")
                             or getattr(getattr(self.cfg, "home", None), "city", "") or "").strip()
        self.last_command = None                        # for "do it again"
        self.resume = None                              # a briefing he was stopped in the middle of ("continue" picks it up)
        country = str(getattr(getattr(self.cfg, "home", None), "country", "") or "").strip().upper()
        self.geocode = lambda name: travel.geocode(name, country or None)   # place -> coordinates (tests replace this)
        # Weather, news and markets (config/briefings.yaml). Tests replace .briefings with offline fakes.
        self.briefings = Briefings(load_yaml("briefings"), geocode=lambda name: self.geocode(name),
                                   home_city=self.home_city)
        # System control (config/system.yaml). A dry run never touches a window, a radio or the volume.
        self.system = SystemControl(load_yaml("system"), api=DryApi() if dry_run else None)
        # Reading the screen (Phase 6). A dry run "reads" a fixed sample and never looks at the real screen.
        self.read_screen = screen.dry_read if dry_run else screen.read_window
        # WhatsApp (Phase 6, part 3): looking at the chats and, only when asked, clicking and typing. A dry run sees a made-up
        # window and has pretend hands that only write down what they would do.
        self.read_whatsapp = wa_skill.dry_read if dry_run else screen.read_window
        self.hands = hands_skill.DryHands() if dry_run else hands_skill.Hands()
        self.wa = None                                  # what WhatsApp was last found to hold: the chats, who is left to read, the open chat
        self.voice = Voice(self.cfg.voice, output_device=self.cfg.audio.output_device, mute=mute)
        self.brain = Brain(self.cfg.llm, self.persona)
        self.stt = Transcriber(self.cfg.stt)
        self.wake = None
        self.vad = None
        self.last = {}                      # the most recent audit record (handy for tests)
        self.stt_seconds = 0.0
        self.vad_gain = 1.0                 # microphone boost for the voice detector (set from your voice)
        self.events: list[tuple] = []       # everything emit() reported (tests read this; later the HUD)

        if getattr(self.cfg.performance, "priority", "normal") == "high":
            try:                            # keeps us on the fast CPU cores (Phase 0 finding)
                psutil.Process().nice(psutil.HIGH_PRIORITY_CLASS)
            except (psutil.Error, AttributeError):
                pass

    # ------------------------------------------------------------------ helpers
    @property
    def pending(self):
        return self._pending

    @pending.setter
    def pending(self, value):
        self._pending = value
        if value is None:
            self._to_hud("choices", {"items": []})      # the question is answered: clear the list on the screen

    def emit(self, state: str, detail: str = ""):
        """Report what JARVIS is doing: printed in the terminal, and sent to the screen if it is open."""
        self.events.append((state, detail))
        if state in ("wake", "listening", "heard", "understood"):
            self._awake = True
        elif state in ("sleeping", "standby", "stopped"):
            self._awake = False
        if not self.quiet:
            print(f"[{state}] {detail}".rstrip(), flush=True)
        self._to_hud("emit", {"state": state, "detail": detail})
        if state in _ORB:
            self._to_hud("state", {"orb": _ORB[state], "detail": detail})

    def _to_hud(self, kind: str, data: dict | None = None):
        if self.hud is not None:
            self.hud.publish(kind, data)

    def say(self, text: str, use_cache: bool = True):
        self.emit("jarvis", text)
        self.recent_said.append(text)
        with self._barge_in():
            self.voice.say(text, use_cache)
        self._to_hud("state", {"orb": "ready"})

    # ------------------------------------------------------------------ "stop"
    def _can_barge_in(self) -> bool:
        cfg = getattr(self.cfg, "interrupt", None)
        return (bool(getattr(cfg, "enabled", True)) and not self.voice.mute and self.barge_vad is not None
                and self.source is not None and bool(getattr(self.source, "live", False)))

    @contextlib.contextmanager
    def _barge_in(self):
        """While JARVIS talks, listen for you saying "stop". Nested uses share one listener, so a long
        briefing is covered from its first word to its last, including the gaps between passages."""
        if self._barge_depth == 0 and self._can_barge_in():
            cfg = getattr(self.cfg, "interrupt", None)
            self._barge = BargeIn(self.source, self.barge_vad, self.stt.verify, self._on_stop, lambda: list(self.recent_said),
                                  self.voice.output_level, gain=lambda: self.vad_gain,
                                  floor=float(getattr(cfg, "floor", 0.012)), margin=float(getattr(cfg, "margin", 1.4)),
                                  min_gap=float(getattr(cfg, "min_gap_seconds", 1.2)),
                                  out_window=getattr(self.voice.player, "level_between", None), report=self._overheard)
            self._barge.start()
        self._barge_depth += 1
        try:
            yield
        finally:
            self._barge_depth -= 1
            if self._barge_depth == 0 and self._barge is not None:
                self._barge.stop()
                self._barge = None

    # ------------------------------------------------------------------ standby ("go to sleep", the space bar)
    def _enter_standby(self):
        """Stop listening now. Until "Hey Jarvis" is heard, nothing else is written down or understood."""
        self.standby = True
        self.pending = None
        self._sleep_now.set()
        if self.wake is not None:
            self.wake.strict = True

    def _leave_standby(self):
        self.standby = False
        self._sleep_now.clear()
        if self.wake is not None:
            self.wake.strict = False

    def _her_voice(self, rec) -> bool:
        """Speaker verification: True if this recording is her voice (or the check is not set up, or it is too short to tell)."""
        if self._speaker is None:
            from .speaker import SpeakerCheck

            try:
                self._speaker = SpeakerCheck(getattr(self.cfg, "speaker", None))
            except Exception:
                self._speaker = SpeakerCheck(type("off", (), {"enabled": False})())
        if rec is None or not self._speaker.ready:
            return True
        try:
            ok = self._speaker.is_her(rec.audio, getattr(rec, "speech_s", None))
        except Exception:
            return True
        if not ok:
            self.emit("speaker", f"not your voice (match {self._speaker.last_score:.2f}, needs {self._speaker.threshold:.2f}): ignored")
        return ok

    def _space_pressed(self):
        """The space bar while he is awake: stop talking, stop listening, standby."""
        if self.voice.player.busy or self._barge_depth > 0:
            self.voice.interrupt()
        self._enter_standby()
        self.emit("standby", 'space bar: not listening now. Say "Hey Jarvis" to wake me')

    def _on_stop(self, heard: str):
        self.voice.interrupt()
        self.emit("interrupted", f"you said “{heard.strip()}”")

    def _stop_from_screen(self, **_):
        """The Stop button (or Esc) on the JARVIS screen: the sure way to cut him off."""
        speaking = self._barge_depth > 0 or self.voice.player.busy
        if speaking:
            self.voice.interrupt()
            self.emit("interrupted", "you pressed Stop on the screen")
        return {"stopped": bool(speaking)}

    def _overheard(self, text: str, what: str):
        """What the stop listener heard while he was talking, and what it did about it (shown in the terminal and the
        Activity panel, so a missed or a wrongly-heard "stop" can be understood)."""
        if text.strip():
            self.emit("overheard", f"“{text.strip()}” → {what}")

    # ------------------------------------------------------------------ the screen
    def start_hud(self, open_window: bool = True, front: bool = True) -> str | None:
        """Start the JARVIS screen (a local page) and, if asked, open it in its own window and bring it
        in front of other apps. Returns its address, or None when switched off in settings.yaml."""
        from .hud import Hud

        cfg = getattr(self.cfg, "hud", None)
        if not getattr(cfg, "enabled", True):
            return None
        if self.hud is None:
            self.hud = Hud(port=int(getattr(cfg, "port", 8765)), theme=str(getattr(cfg, "theme", "arc")),
                           providers={**self.briefings.providers(), "stop": self._stop_from_screen, "calendar": self._calendar_week},
                           config={"home": self.home_city, "topics": self.briefings.topics,
                                   "user": getattr(self.persona, "user_name", "C"),
                                   "voice": str(getattr(self.cfg.voice, "name", "")),
                                   "brain": str(getattr(self.cfg.llm, "model", "")), "wake": "hey_jarvis",
                                   "grace": [float(getattr(cfg, "grace_seconds", 4.5)),
                                             float(getattr(cfg, "grace_wide_seconds", 9))]})
            self.hud.start()
            self.hud.publish("state", {"orb": "sleeping"})
        if open_window:
            self.hud.show(ROOT / "data" / "hud-profile", front)
        return self.hud.url

    def _show_hud_for_briefing(self):
        """A briefing is best seen: open the screen if it isn't showing yet, and bring it in front of
        whatever else is open (never in dry-run tests). Both can be switched off in settings.yaml."""
        cfg = getattr(self.cfg, "hud", None)
        if self.dry_run or not getattr(cfg, "open_on_briefing", True):
            return
        self.start_hud(open_window=True, front=bool(getattr(cfg, "bring_to_front", True)))

    def start_audio(self):
        """Load everything the voice loop needs. Takes several seconds, once."""
        from .wake import WakeDetector

        self.emit("starting", "loading speech models...")
        battery = psutil.sensors_battery()
        if battery is not None and not battery.power_plugged:
            # Measured: on battery this laptop's CPU is throttled, and understanding a
            # command takes about 2.5 s instead of 0.7 s.
            self.emit("note", "running on battery: replies will be slower. Plug in for full speed.")
        if not llm.ollama_running():
            # Found in testing: Ollama (the language model's server) was not running, so chat said
            # "thinking engine offline". Start it now, in the background, so it is ready when needed.
            self.emit("note", "starting Ollama, the thinking engine...")
        threading.Thread(target=self.brain.warm_up, daemon=True).start()          # loads the model and reads its prompts, in the background
        self.stt.warm_up()
        self.wake = WakeDetector(self.cfg.wake, verify=self.stt.verify)
        self.vad = load_vad()
        if getattr(getattr(self.cfg, "interrupt", None), "enabled", True):
            self.barge_vad = load_vad()                 # its own, so it never disturbs the one that records your commands
        if not self.voice.mute:
            self.voice.warm_up()
            # Pre-make the short lines that must come out instantly.
            self.voice.prepare_lines(self.persona.ready_lines("wake_ack")
                                     + self.persona.ready_lines("didnt_catch")
                                     + self.persona.ready_lines("thinking"))

    def _transcribe(self, audio) -> str:
        """Fast speech-to-text, remembering how long it took (shown on screen)."""
        started = time.perf_counter()
        text = self.stt.fast(audio) if audio is not None else ""
        self.stt_seconds = time.perf_counter() - started
        return text

    def _is_dictation(self, text: str) -> bool:
        """She is dictating an email or a message (or answering one of the email questions): pauses to think are normal then."""
        kind = str((self.pending or {}).get("kind", ""))
        return kind.startswith("mail_") or kind in ("wa_compose", "wa_draft") or bool(_DICTATING.search(text or ""))

    def _extend_if_unfinished(self, rec, text: str):
        """If the sentence stopped mid-thought ("...travel from here to"), keep listening a moment
        and join what comes next. While she dictates an email or message, a pause of up to dictation_wait_s
        (2.5 s) does not end it: he keeps listening and joins the parts. Returns (recording, text)."""
        if rec is not None and self._is_dictation(text):
            wait = float(getattr(self.cfg.listen, "dictation_wait_s", 2.5))
            for _ in range(6):                                  # (at most six more parts)
                more = record_command(self.source, self.vad, self.cfg.listen, gain=self.vad_gain, start_timeout_s=wait,
                                      cancel=self._sleep_now.is_set)
                if more is None:
                    break
                rec = Recording(np.concatenate([rec.audio, more.audio]), rec.speech_s + more.speech_s)
            return rec, self._transcribe(rec.audio) if rec.audio is not None else text
        if rec is None or not _UNFINISHED.search(text.strip()):
            return rec, text
        more = record_command(self.source, self.vad, self.cfg.listen, gain=self.vad_gain, start_timeout_s=2.5)
        if more is None:
            return rec, text
        joined = Recording(np.concatenate([rec.audio, more.audio]), rec.speech_s + more.speech_s)
        return joined, self._transcribe(joined.audio)

    def _after_speaking(self):
        """Drop whatever the microphone picked up while JARVIS was busy or talking."""
        if self.source is not None:
            self.source.flush()
        if self.wake is not None:
            self.wake.reset()

    @staticmethod
    def _now_note() -> str:
        """The real date, time and battery, handed to the language model with each message."""
        now = datetime.now()
        note = f"{now.strftime('%A')} {now.day} {now.strftime('%B %Y')}, {basics.spoken_time(now)}."
        return note          # (no battery here: the model kept volunteering it in unrelated answers)

    def _unknown_apps(self, cmd: Command) -> list[str]:
        return [n for n in cmd.args.get("names", []) if not find_all(n, self.apps)]

    # ------------------------------------------------------------------ understanding
    def handle(self, text: str, audio=None, follow_up: bool = False) -> bool:
        """Understand one utterance, act on it and reply.

        Returns True if the follow-up window should stay open, False to go back to sleep.
        """
        started = time.perf_counter()
        if self.pending is not None:                    # JARVIS asked something: this is the answer
            return self._answer_pending(text, follow_up, audio)
        heard, heard_by = text, "fast"
        # Timing: how long each step of the understanding ladder took (printed as one [timing] line at the end).
        steps: list[tuple[str, float]] = []
        lap_at = started

        def lap(label: str):
            nonlocal lap_at
            now = time.perf_counter()
            steps.append((label, now - lap_at))
            lap_at = now

        self._chat_first = None
        self.voice.reset_interrupt()                    # a new command: forget any earlier "stop"
        cmd = self._route(heard, follow_up)
        if cmd is None:                                 # "tell me more", "how about Apple", "can I plan a trip"
            cmd = self._followup(heard, follow_up)
        lap("rules")

        # An "open ..." whose app name isn't recognised may just be misheard
        # ("what you studio called" for "Visual Studio Code"): get a second opinion.
        if cmd is not None and cmd.intent == "open_apps" and audio is not None and self._unknown_apps(cmd):
            self.voice.chime("thinking")
            careful = self.stt.careful(audio)
            lap("second-opinion(apps)")
            second = self._route(careful, follow_up)
            if (second is not None and second.intent == "open_apps"
                    and len(self._unknown_apps(second)) < len(self._unknown_apps(cmd))):
                self.emit("heard", f"{careful}   (second opinion)")
                heard, heard_by, cmd = careful, "careful", second
                cmd.source = "careful"

        # "close cities" (for "close settings"): when none of the named apps is open, the careful model may hear a name that is.
        if cmd is not None and cmd.intent == "close_apps" and audio is not None and not cmd.args.get("all") and cmd.args.get("names") \
                and not any(self.system.match(n) for n in cmd.args["names"]):
            self.voice.chime("thinking")
            careful = self.stt.careful(audio)
            lap("second-opinion(close)")
            second = self._route(careful, follow_up)
            if second is not None and second.intent == "close_apps" and any(self.system.match(n) for n in second.args.get("names", [])):
                self.emit("heard", f"{careful}   (second opinion)")
                heard, heard_by, cmd = careful, "careful", second
                cmd.source = "careful"

        # A search is only as good as its words, and the fast model misheard them in testing
        # ("stop my good news"), so double-check searches with the more accurate model.
        if cmd is not None and cmd.intent == "web_search" and audio is not None:
            self.voice.chime("thinking")
            careful = self.stt.careful(audio)
            lap("second-opinion(search)")
            second = self._route(careful, follow_up)
            if second is not None and second.intent == "web_search" and second.args != cmd.args:
                self.emit("heard", f"{careful}   (second opinion, for accuracy)")
                heard, heard_by, cmd = careful, "careful", second
                cmd.source = "careful"

        # Right after "I couldn't find X", just the app's name ("Visual Studio Code.") means: open it (it was going to chat, where the
        # online brain said "opening it" without opening anything).
        if cmd is None and time.monotonic() - getattr(self, "_open_missed", 0.0) < 60:
            name = router.clean(heard, follow_up).strip(" .")
            if name and len(name.split()) <= 5 and find_all(name, self.apps):
                cmd = Command("open_apps", {"names": [name]}, source="rules")
                self._open_missed = 0.0

        # Fast path: a plain question or small talk goes straight to conversation (no second opinion, no classifier).
        if cmd is None and router.looks_like_chat(heard):
            cmd = Command("chat", source="fast")

        # Slow path 1: no rule matched, so ask the careful speech model.
        if cmd is None and audio is not None:
            self.voice.chime("thinking")
            careful = self.stt.careful(audio)
            lap("second-opinion")
            if router.clean(careful, follow_up):
                if careful != heard:
                    self.emit("heard", f"{careful}   (second opinion)")
                heard, heard_by = careful, "careful"
                cmd = self._route(heard, follow_up)
                if cmd:
                    cmd.source = "careful"

        # Slow path 1b: "say it another way". If no rule understood the sentence but it sounds like a request, the language model
        # rewrites it as one of the commands the rules know ("get Claude out of here" -> "close claude"), and the RULES run that.
        rewrite_tried = False
        if cmd is None and router.clean(heard, follow_up) and router.might_be_a_command(heard):
            rewrite_tried = True
            cmd = self._rewritten(heard, follow_up)
            lap("rewrite")
            if cmd is not None:
                heard_by = "rewritten"

        # Slow path 2: the language model.
        if cmd is None:
            if not router.clean(heard, follow_up):
                self.say(self.persona.line("didnt_catch"))
                return True
            # One model call is enough: when "say it another way" has already looked at the sentence and found no command in it,
            # only an "open ..." (the old classifier knows misheard app names) or a time/date/battery/goodbye hint is asked again.
            wants_classifier = router.has_skill_hint(heard) or (
                router.looks_actionable(heard) and (not rewrite_tried or re.match(r"(?:open|launch|start|run)\b", router.clean(heard, follow_up))))
            cmd = self._ask_brain_to_route(heard) if wants_classifier else Command("chat", source="llm")
            if wants_classifier:
                lap("classifier")

        decided_at = time.perf_counter()
        self.emit("understood", f"{cmd.intent} {cmd.args or ''} (via {cmd.source})")
        said = router.strip_wake_words(heard, follow_up)
        then = ""
        try:
            if cmd.intent == "chat":
                reply, skill = self._chat(said)
                keep_listening, result = True, {}
                if skill:
                    # The model realised this is really a request for a skill ("what's the
                    # clock showing?" -> time). Run the real skill so the answer comes from code.
                    night = bool(re.search(r"\b(?:night|bed|sleep|tired)\b", said.lower()))
                    cmd = Command(skill, {"kind": "night" if night else "bye"} if skill == "farewell" else {},
                                  source="llm")
                    self.emit("understood", f"{cmd.intent} (the language model recognised the meaning)")
                    reply, keep_listening, result, then = self._execute(cmd, said)
            else:
                reply, keep_listening, result, then = self._execute(cmd, said)
        except Exception as exc:              # a skill crashed: say so, log it, carry on
            reply, keep_listening, result = self.persona.line("error"), True, {"error": repr(exc)}
            self.say(reply)

        if self.voice.interrupted:                       # you said "stop" while he was talking
            self.voice.reset_interrupt()
            if self.persona.rng.random() < 0.7:
                self.say(self.persona.line("interrupted", address=False))
            result = {**(result or {}), "interrupted": True}
            keep_listening = True                        # you probably have something else to say
        if cmd.intent in _REPEATABLE and "error" not in (result or {}):
            self.last_command = cmd                      # what "do it again" will redo
        self._print_timing(steps, started, decided_at, cmd)
        self.last = self.audit.write(
            heard=heard, heard_by=heard_by, intent=cmd.intent, args=self._log_args(cmd), tier=cmd.tier,
            source=cmd.source, result=result, reply=reply, dry_run=self.dry_run,
            seconds=round(time.perf_counter() - started, 2))

        if then:                              # "open calculator AND calculate 5 x 5": now the second half
            return self.handle(then, follow_up=follow_up)
        return keep_listening

    def _print_timing(self, steps, started: float, decided_at: float, cmd: Command):
        """One terminal line saying where the seconds went for this command. Terminal only (not the screen, not the log)."""
        now = time.perf_counter()
        parts = [f"hear {self.stt_seconds:.1f}s"]
        parts += [f"{label} {secs:.1f}s" for label, secs in steps if secs >= 0.05 or label != "rules"]
        parts.append(f"=> understood after {decided_at - started:.1f}s")
        first = getattr(self, "_chat_first", None)
        if first is not None:
            parts.append(f"chat first sentence {first:.1f}s")
            source = getattr(self.brain, "last_source", "local")
            why = "" if source == "online" else (f" ({self.brain.cloud.last_reason})" if self.brain.cloud.last_reason else "")
            parts.append(f"brain: {source}{why}")
            stats = getattr(self.brain, "last_stats", None) or {}
            if stats.get("tokens"):                              # where the model's time went: waiting to start, or writing slowly
                rate = stats["tokens"] / max(stats["gen_s"] - stats["first_token"], 0.05) if stats["tokens"] > 1 else 0.0
                parts.append(f"model: first word after {stats['first_token']:.1f}s, then {rate:.0f} words/s")
            parts.append(f"memory {psutil.virtual_memory().percent:.0f}% used")
        parts.append(f"act+speak {now - decided_at:.1f}s")
        parts.append(f"total {now - started:.1f}s")
        self.last_timing = " | ".join(parts)
        if not self.quiet:
            print(f"[timing] {self.last_timing}  ({cmd.intent}, via {cmd.source})", flush=True)

    def _rewritten(self, text: str, follow_up: bool = False) -> Command | None:
        """The language model's "say it another way" (see llm.Brain.rewrite). Only commands that are safe to reach this way are
        accepted: never "close everything" (that needs your own clear words), never anything that opens an app or searches."""
        try:
            said = self.brain.rewrite(router.strip_wake_words(text, follow_up))
        except BrainOffline:
            return None
        if not said:
            return None
        cmd = router.route_rules(said, follow_up=True)
        if cmd is None or cmd.intent not in _REWRITE_OK or (cmd.intent == "close_apps" and cmd.args.get("all")):
            return None
        # The model once turned "what's my volume" into "set the volume to 50" and changed it. A level is only ever set when the
        # person actually said a number or a level word.
        if cmd.intent == "volume" and cmd.args.get("action") == "set" and not re.search(
                r"\d|\b(?:max|maximum|full|half|zero|minimum|min|hundred|fifty|twenty|thirty|forty|sixty|seventy|eighty|ninety|ten)\b",
                text.lower()):
            return None
        self.emit("heard", f"{said}   (understood as)")
        cmd.source = "llm"
        return cmd

    def _ask_brain_to_route(self, text: str) -> Command:
        try:
            answer = self.brain.route(text)
        except BrainOffline:
            return Command("brain_offline", source="llm")
        intent = answer.get("intent", "chat")
        if intent == "open_apps":
            return Command("open_apps", {"names": [a for a in answer.get("apps", []) if a]}, tier=1, source="llm")
        if intent in ("time", "date", "battery", "chat"):
            return Command(intent, source="llm")
        if intent == "farewell":
            return Command("farewell", {"kind": "bye"}, source="llm")
        return Command("cant_yet", source="llm")

    # ------------------------------------------------------------------ acting
    def _execute(self, cmd: Command, text: str):
        """Do the thing and speak. Returns (reply, keep_listening, result_for_the_log, then).

        'then' is a second command to run afterwards ("... and calculate 5 x 5"), or "".
        """
        p = self.persona
        keep, result, then = True, {}, ""

        if cmd.intent == "open_apps":
            names = list(cmd.args.get("names", []))
            then = cmd.args.get("then", "")
            if then and find_all(then, self.apps):        # "...and what's app" is an app, not a question
                names.append(then)
                then = ""
            # Chrome itself is opened like a website: in the profile you name, or the one you pick.
            wants_chrome, rest = False, []
            for spoken_name in names:
                found_apps = find_all(spoken_name, self.apps)
                if len(found_apps) == 1 and found_apps[0].kind == "app" and found_apps[0].name == "Google Chrome":
                    wants_chrome = True
                else:
                    rest.append(spoken_name)
            if cmd.args.get("profile") or cmd.args.get("browser"):
                # "Open Claude on my work profile" / "in Chrome": an app that is also a website (Claude, ChatGPT, WhatsApp...) opens as
                # the WEBSITE in that Chrome profile, not as the desktop app (C, 2026-11-28).
                kept, twins = [], []
                for spoken_name in rest:
                    found_apps = find_all(spoken_name, self.apps)
                    url = next((WEB_TWINS[a.name.lower()] for a in found_apps if a.kind == "app" and a.name.lower() in WEB_TWINS), None)
                    if url:
                        twins.append(Match("web", found_apps[0].name, url))
                    else:
                        kept.append(spoken_name)
                rest = kept
            else:
                twins = []
            opened, missing, sites = open_apps_split(rest, self.apps, self.dry_run)
            sites = twins + sites
            if wants_chrome:
                sites.insert(0, Match("web", "Google Chrome", "chrome://newtab"))
            result = {"opened": opened, "missing": missing}
            if sites:
                # Websites open in Chrome, in the profile you named (or the one you pick).
                def finish(profile, sites=sites, opened=opened, missing=missing):
                    for site in sites:
                        chrome.open_url(site.target, profile.dir if profile else None, self.dry_run)
                    return (self._open_reply(opened + [s.name for s in sites], missing),
                            {"sites": [s.name for s in sites], "profile": profile.name if profile else None})

                reply, extra = self._with_profile(cmd.args.get("profile") or self._site_profile_hint(sites), finish)
                result.update(extra or {})
            else:
                reply = self._open_reply(opened, missing, bool(names))
                self._open_missed = time.monotonic() if missing and not opened else 0.0   # (the next words may just be the app's name)
                if then and opened and re.match(r"^(?:search|look up|find|google)\b", then):
                    # "open WhatsApp and search <a contact>": searching inside another app means typing
                    # into it, which JARVIS can't do yet. Say so instead of searching Google.
                    reply += " " + p.line("no_search_in_app", app=opened[-1], address=False)
                    then = ""
                if cmd.args.get("new_chat") and opened:
                    reply += " " + p.line("no_new_chat", app=opened[-1], address=False)
        elif cmd.intent == "web_search":
            site, query = cmd.args["site"], cmd.args["query"]
            url = web.search_url(site, query)
            app_uri = web.app_search_uri(site, query)
            app = self.apps.find(web.app_name(site)) if app_uri else None
            if app is not None and app.kind == "app":
                # The site has a desktop app that can search by itself (Spotify): search INSIDE
                # the app. No Chrome, so no profile question.
                open_uri(app_uri, self.dry_run)
                reply = p.line("search_done", site=app.name, query=query)
                result = {"site": site, "query": query, "app": app.name}
            else:
                def finish(profile, url=url, site=site, query=query):
                    chrome.open_url(url, profile.dir if profile else None, self.dry_run)
                    return (self.persona.line("search_done", site=web.site_name(site), query=query),
                            {"url": url, "profile": profile.name if profile else None})

                reply, extra = self._with_profile(cmd.args.get("profile"), finish)
                result = {"site": site, "query": query, **(extra or {})}
        elif cmd.intent == "search_what":
            site = cmd.args.get("site") or ("google" if cmd.args.get("profile") else None)
            if site:                                     # "open LinkedIn and search": ask what, then search there
                self.pending = {"kind": "query", "site": site, "profile": cmd.args.get("profile"), "tries": 0}
                reply = p.line("search_what_site", site=web.site_name(site), address=False)
            else:
                reply = p.line("search_what")
        elif cmd.intent == "travel":
            reply, result = self._travel(cmd)
        elif cmd.intent in ("briefing_weather", "briefing_news", "briefing_markets"):
            reply, result = self._briefing(cmd)
            if result.pop("_spoken", False):                 # a script: already read aloud, story by story
                return reply, keep, result, then
        elif cmd.intent == "screen_read":
            reply, result = self._screen_read(cmd)
            if result.pop("_spoken", False):
                return reply, keep, result, then
        elif cmd.intent in ("wa_summary", "wa_read", "wa_reply"):
            reply, result = self._whatsapp(cmd, text)
            if result.pop("_spoken", False):
                return reply, keep, result, then
        elif cmd.intent in ("compose", "compose_edit", "mail_sign"):          # writing an email: the draft, the changes, the send
            reply, result = (self._compose(cmd, text) if cmd.intent == "compose" else self._mail_sign(cmd) if cmd.intent == "mail_sign"
                             else self._mail_edit(cmd.args["kind"], cmd.args.get("text", ""), text))
            if result.pop("_spoken", False):
                return reply, keep, result, then
        elif cmd.intent == "resume":
            reply, result = self._resume()
            if result.pop("_spoken", False):
                return reply, keep, result, then
        elif cmd.intent in _SYSTEM_INTENTS:
            reply, result = self._system(cmd)
            if result.pop("_spoken", False):                 # said already (an action that follows its own words)
                return reply, keep, result, then
        elif cmd.intent == "show_hud":
            shown = self.dry_run or self.start_hud(open_window=True)
            reply = p.line("hud_opened" if shown else "hud_unavailable", address=False)
            result = {"hud": self.hud.url if self.hud else None}
        elif cmd.intent == "set_home":
            city = cmd.args["city"].title()
            self._save_home(city)
            reply = p.line("home_saved", city=city, address=False)
        elif cmd.intent == "repeat":
            if self.last_command is None:
                reply = p.line("nothing_to_repeat")
            else:                                        # do the last thing again, in full
                return self._execute(self.last_command, text)
        elif cmd.intent == "time":
            place = cmd.args.get("place")
            zones = timezones.place_times(place) if place else None
            if place and zones is None:
                # A place with no time zone on file: let Google answer it.
                return self._execute(Command("web_search", {"site": "google", "query": f"time in {place}"},
                                             tier=1, source=cmd.source), text)
            if zones:                                    # "what time is it in London / the US"
                if len(zones) == 1:
                    name, local = zones[0]
                    values = basics.time_values(local, p.rng)
                    values.pop("late")
                    reply = p.line("time_place", place=name, **values)
                else:
                    parts = [f"{basics.spoken_time(when)} in {name}" for name, when in zones]
                    reply = p.line("time_place_many", list=join_names(parts))
                result = {"place": place}
            else:
                values = basics.time_values(rng=p.rng)   # a different wording each time
                late = values.pop("late")
                use_late = late and p.lines.get("time_late") and p.rng.random() < 0.5
                reply = p.line("time_late" if use_late else "time", **values)
        elif cmd.intent == "date":
            reply = p.line("date", **basics.date_values())
        elif cmd.intent == "battery":
            info = basics.battery()
            result = info or {}
            if not info:
                reply = p.line("battery_unknown")
            else:
                key = ("battery_low" if info["low"] else "battery_full" if info["full"]
                       else "battery_charging" if info["charging"] else "battery_unplugged")
                reply = p.line(key, percent=info["percent"])
        elif cmd.intent == "maths":
            result = dict(cmd.args)
            if "error" in cmd.args:
                reply = p.line("maths_zero" if cmd.args["error"] == "zero" else "maths_error")
            else:
                reply = p.line("maths", **cmd.args)
        elif cmd.intent == "capabilities":
            reply = p.line("capabilities", address=False)
        elif cmd.intent == "not_yet":
            if cmd.args.get("phase") is None:                # set aside for now (the college portal), not scheduled
                reply = p.line("on_hold", feature=cmd.args.get("feature", "That"))
            else:
                reply = p.line("not_yet", **cmd.args)
        elif cmd.intent == "cant_yet":
            reply = p.line("cant_yet")
        elif cmd.intent == "guest_mode":
            p.guest_mode = bool(cmd.args.get("on", True))
            reply = p.line("guest_on" if p.guest_mode else "guest_off", address=False)
        elif cmd.intent == "cancel":
            reply, keep = p.line("cancel"), False
        elif cmd.intent == "calendar":                     # her calendars, merged (Phase 7)
            reply, result = self._calendar(cmd, text)
            if result.pop("_spoken", False):
                return reply, keep, result, then
        elif cmd.intent == "hud_theme":                    # the screen's look (Phase 7): CLASSIC, STARK, TRON, MISSION
            name = cmd.args.get("name", "next")
            themes = "Classic, Stark, Mission and Christmas"
            if name == "unknown":                         # a theme that does not exist (yet): a witty no, and the ones there are
                reply = p.line("theme_unknown", asked=cmd.args.get("asked", "that").title(), themes=themes, address=False)
            elif name == "list":
                reply = p.line("theme_list", themes=themes, address=False)
            else:
                self._to_hud("theme", {"name": name})
                label = {"arc": "Classic", "stark": "Stark", "mission": "Mission", "xmas": "Christmas"}.get(name)
                reply = p.line("theme_named" if label else "theme_next", theme=label or "", address=False)
            result = {"theme": name}
        elif cmd.intent == "autostart":                   # starting with Windows (Phase 7): one file in her Startup folder
            from . import autostart

            action = cmd.args.get("action", "status")
            if action == "on":
                if not self.dry_run:
                    autostart.turn_on()
                reply = p.line("autostart_on", address=False)
            elif action == "off":
                removed = autostart.turn_off() if not self.dry_run else True
                reply = p.line("autostart_off" if removed else "autostart_was_off", address=False)
            else:
                reply = p.line("autostart_is_on" if autostart.is_on() else "autostart_is_off", address=False)
            result = {"autostart": action}
        elif cmd.intent == "sleep":
            reply, keep = p.line("sleep"), False
            self._enter_standby()
        elif cmd.intent == "quit":
            reply, keep = p.line("goodbye"), False
            self.running = False
        elif cmd.intent == "farewell":
            # "Bye", "goodnight", "see you later"... A late-night bye sometimes gets a goodnight too.
            night = cmd.args.get("kind") == "night"
            hour = datetime.now().hour
            if not night and (hour >= 22 or hour < 5) and p.rng.random() < 0.4:
                night = True
            reply, keep = p.line("goodnight" if night and p.lines.get("goodnight") else "goodbye"), False
            action = getattr(getattr(self.cfg, "goodbye", None), "action", "quit")
            result = {"action": action}
            # Only a goodbye matched by the rules may shut JARVIS down. When it was the
            # language model's guess, he just says goodbye and sleeps: in testing the model
            # took "I hate saying goodbye to weekends" for a goodbye.
            if action == "quit" and cmd.source != "llm":
                self.running = False
        elif cmd.intent == "brain_offline":
            reply = p.line("llm_offline")
        else:
            reply = p.line("didnt_catch")

        self.say(reply)
        return reply, keep, result, then

    def _open_reply(self, opened: list[str], missing: list[str], had_names: bool = True) -> str:
        """What to say after opening things (varied wording, see config/persona.yaml)."""
        p = self.persona
        if not had_names:
            return p.line("open_what")
        if opened and missing:
            return p.line("opened_some", apps=join_names(opened), missing=join_names(missing))
        if len(opened) == 1:
            return p.line("opened_one", app=opened[0])
        if opened:
            return p.line("opened_many", apps=join_names(opened),
                          count_phrase=_COUNT_PHRASES.get(len(opened), "All of them"))
        return p.line("not_found", missing=join_names(missing))

    # ------------------------------------------------------------------ briefings
    def _context_fresh(self, seconds: float = 300) -> dict | None:
        """What was just shown (weather / news / markets), if it was in the last few minutes."""
        ctx = self.context
        return ctx if ctx and time.monotonic() - ctx["at"] < seconds else None

    def _remember(self, kind: str, **info):
        self.context = {"kind": kind, "at": time.monotonic(), "stories": [], "focus": None, **info}

    def _story(self, ref):
        """The story she means by "this one", "the second one"..., from the last news shown."""
        ctx = self._context_fresh()
        stories = (ctx or {}).get("stories") or []
        if not stories:
            return None
        if ref == "this":
            focus = ctx.get("focus")
            return next((s for s in stories if s.get("id") == focus), stories[0])
        try:
            return stories[ref]
        except (IndexError, TypeError):
            return None

    def _followup(self, text: str, follow_up: bool = False) -> Command | None:
        """Short sentences that depend on what was just shown: "can I plan a trip?" (after the weather),
        "how about Apple?" (after the markets), "tell me more about this / the second one / IBM" (after the news)."""
        t = router.clean(text, follow_up)
        found = router.parse_followup(t) if t else None
        if not found:
            return None
        ctx, kind = self._context_fresh(), found["kind"]
        if kind == "trip":
            place = ctx.get("place") if ctx and ctx["kind"] == "weather" else None
            return Command("briefing_weather", {"place": place, "days": 5, "when": None, "trip": True, "rain": False},
                           source="context")
        if kind == "deep":                                   # "what happened with X": needs no context for a subject
            if "subject" in found:
                return Command("briefing_news", {"topic": found["subject"], "deep": True}, source="context")
            kind = "more"
        if kind == "about":
            if not ctx:
                return None
            subject = found["subject"]
            if ctx["kind"] == "markets":
                return Command("briefing_markets", {"symbols": markets.find_symbols(subject, router._market_aliases()),
                                                    "names": router.unknown_company_names(f"how about {subject}",
                                                                                          router._market_aliases())},
                               source="context")
            if ctx["kind"] == "weather":
                return Command("briefing_weather", {"place": subject, "days": 5, "when": None, "trip": False, "rain": False},
                               source="context")
            return Command("briefing_news", {"topic": subject}, source="context")
        if kind == "more" and ctx and ctx["kind"] in ("news", "digest", "deep"):
            if "subject" in found:
                return Command("briefing_news", {"topic": found["subject"], "deep": True}, source="context")
            return Command("briefing_news", {"deep": True, "ref": found["ref"]}, source="context")
        if kind == "more" and ctx and ctx["kind"] == "markets" and "subject" in found:
            aliases = router._market_aliases()
            return Command("briefing_markets", {"symbols": markets.find_symbols(found["subject"], aliases),
                                                "names": router.unknown_company_names(f"how about {found['subject']}", aliases)},
                           source="context")
        return None

    def _briefing(self, cmd: Command):
        """Weather, news or markets: fetched while the screen shows a loading animation, put on the
        screen, and read aloud (the news story by story, each lit up on the screen as it is read)."""
        p, a = self.persona, cmd.args
        kind = cmd.intent.split("_", 1)[1]
        wait_line, heavy = None, False
        if kind == "weather":
            label = "weather"

            def work():
                return self.briefings.weather(a.get("place"), a.get("days"), a.get("when"), a.get("trip", False),
                                              a.get("rain", False))
        elif kind == "news":
            topic = news_topic = a.get("topic")
            if a.get("deep"):
                story = self._story(a["ref"]) if "ref" in a else None
                if "ref" in a and story is None:
                    return p.line("no_story", address=False), {"error": "no_story"}
                label, heavy, wait_line = "digging deeper", True, "deep_wait"

                def work():
                    return self.briefings.news_deep(subject=None if story else str(topic), story=story)
            elif news_topic is None:
                label, heavy, wait_line = "the news", True, "news_wait"
                work = self.briefings.news_digest
            elif news.is_topic(news.canonical_topic(news_topic)) or news.canonical_topic(news_topic) is None:
                label = f"{news.canonical_topic(news_topic)} news"

                def work():
                    return self.briefings.news(news_topic)
            else:                                           # "news on IBM": any other subject is explained in depth
                label, heavy, wait_line = f"{news_topic}", True, "deep_wait"

                def work():
                    return self.briefings.news_deep(subject=str(news_topic))
        else:
            label = "markets"

            def work():
                return self.briefings.markets(a.get("symbols"), a.get("names"))

        pool = ThreadPoolExecutor(max_workers=1)
        future = pool.submit(work)                           # the network work starts now...
        self._show_hud_for_briefing()                        # ...while the screen comes up in front
        self._to_hud("state", {"orb": "thinking", "detail": f"fetching {label}"})
        self._to_hud("loading", {"what": label})
        if heavy and wait_line and not future.done():
            self.say(p.line(wait_line, address=False))       # a spoken "one moment" covers the wait
        try:
            data, script = future.result()
        except BriefingError as exc:
            self._to_hud("loading", {"what": None})
            key = {"no_place": "weather_no_place", "unknown_place": "weather_unknown_place",
                   "nothing": "news_nothing", "unknown_company": "markets_unknown"}.get(exc.kind, f"{kind}_offline")
            return p.line(key, place=str(exc).title(), name=str(exc), address=False), {"error": exc.kind}
        finally:
            pool.shutdown(wait=False)

        stories = ([s for sec in data.get("sections", []) for s in sec["items"]] if data["type"] == "digest"
                   else [data["lead"]] + data["items"] if data["type"] == "deepdive" else data.get("items", []))
        self._remember({"digest": "digest", "deepdive": "deep"}.get(data["type"], data["type"]), stories=stories,
                       place=data.get("place"), symbols=[q["symbol"] for q in data.get("indices", []) + data.get("stocks", [])])
        self._to_hud("briefing", data)
        shown = data.get("place") or data.get("topic") or data.get("subject") or data["type"]
        if isinstance(script, str):                          # weather: one short answer, said by the caller
            intro = p.line("briefing_intro", address=False) + " " if p.rng.random() < 0.4 else ""
            return intro + script, {"briefing": kind, "shown": shown}
        # A short spoken summary, framed so it neither starts nor ends abruptly: the screen carries the detail
        intro, outro = {"digest": ("news_intro", "news_outro"), "news": (None, "screen_outro"),
                        "deepdive": (None, "deep_outro"), "markets": ("markets_intro", "markets_outro")}.get(
                            data["type"], (None, None))
        if intro:
            script = [{"say": p.line(intro, address=False), "focus": None}] + script
        if outro:
            script = script + [{"say": p.line(outro, address=False), "focus": None}]
        spoken = self._speak_script(script, data)
        return spoken, {"briefing": kind, "shown": shown, "stories": len(stories), "_spoken": True}

    def _screen_targets(self, name: str | None = None) -> list[dict]:
        """The windows worth reading, best first: never the JARVIS screen and never the terminal he runs in (both are protected),
        so he cannot end up reading his own words. A named app ("what's in WhatsApp") wins; otherwise the window in front, then
        the rest from the top of the stack down."""
        usable = [a for a in self.system.apps() if not a["protected"]]
        if name:
            return [a for a in self.system.match(name) if not a["protected"]][:1]
        return sorted(usable, key=lambda a: not a["front"])          # (stable: z-order is kept among the rest)

    def _screen_read(self, cmd: Command):
        """"What's on my screen" / "read this" / "summarise this page": the window is captured (it paints itself, so nothing lying over
        it is in the picture), read by Windows' text reader and the picture deleted. By default he INTERPRETS it (a chat: who with and
        what about; a search: what was searched and what it says) and offers to explain the topic; only "word for word" reads the
        exact text. The log keeps the app's name and a word count, never the text."""
        p, mode, asked = self.persona, cmd.args.get("mode", "describe"), cmd.args.get("app")
        began = time.perf_counter()
        candidates = self._screen_targets(asked)
        if not candidates and (asked or not self.dry_run):
            if asked and self.system.match(asked):                   # open, but it is the terminal or the JARVIS screen
                return p.line("screen_private", app=asked, address=False), {"error": "protected"}
            return (p.line("screen_no_app", app=asked, address=False) if asked else p.line("screen_nothing", address=False)), {"error": "no_window"}
        page, target = None, None
        for target in (candidates or [None]):
            try:
                page = self.read_screen(target["hwnds"][0] if target else 0, browser=bool(target) and target["exe"] in BROWSERS)
                break
            except screen.ScreenError as exc:
                if exc.kind != "no_window":                          # (a minimised window: try the next one down)
                    return p.line("screen_failed", address=False), {"error": exc.kind}
        if page is None:
            return p.line("screen_failed", address=False), {"error": "no_window"}
        name = target["name"] if target else "the screen"
        captured = time.perf_counter()
        if page["words"] < 4 and len(page.get("raw", [])) < 4:
            return p.line("screen_empty", app=name, address=False), {"app": name, "words": 0}
        log = {"app": name, "words": page["words"], "mode": mode}
        if mode == "describe":
            info = screen.describe_input(name, target["exe"] if target else "", target["titles"][0] if target else "", page)
            self.say(p.line("screen_wait", address=False))
            try:
                seen = self.brain.describe(info["kind"], info["title"], info["text"])
            except BrainOffline:
                seen = {"summary": "", "topic": ""}
            if not self.quiet:                                       # where the seconds went (the [timing] line only has the total)
                described = time.perf_counter()
                self._show_brain("screen text never leaves this laptop")
                print(f"[timing] screen: capture + read the text {captured - began:.1f}s | the model's interpretation "
                      f"{described - captured:.1f}s ({page['words']} words in)", flush=True)
            if seen["summary"]:
                self.say(seen["summary"])
                topic = info["hint"] or seen["topic"]
                if topic:                                              # "Want me to explain max pooling?"
                    self.say(p.line("screen_offer", topic=topic, address=False))
                    self.pending = {"kind": "explain", "topic": topic, "tries": 0}
                    log["offered"] = True
                return f"(described {name}: {page['words']} words)", {**log, "_spoken": True}
            self.say(p.line("screen_basic", app=name, title=info["title"] or name, address=False))   # no brain: say what it is, offer the words
            return f"(named {name})", {**log, "mode": "named", "_spoken": True}
        pieces = screen.passages(page["text"])
        script = [{"say": p.line("screen_intro", app=name, address=False), "focus": None}]
        script += [{"say": piece, "focus": None} for piece in pieces]
        upto, used = 1, 0
        for piece in pieces:                                 # about a hundred words, then offer the rest
            if used and used + len(piece.split()) > 110:
                break
            used += len(piece.split())
            upto += 1
        self._speak_script(script, None, upto=upto)
        if self.resume and not self.voice.interrupted:
            self.say(p.line("screen_more", address=False))
        return f"(read {used} of {page['words']} words from {name})", {**log, "read": used, "_spoken": True}

    def _answer_explain(self, text: str, follow_up: bool) -> bool:
        """"Want me to explain max pooling?" - yes explains it, no drops it, a new command is not swallowed."""
        pending, p = self.pending, self.persona
        t = router.clean(text, follow_up)
        if _YES.fullmatch(t):
            self.pending = None
            topic = pending["topic"]
            reply, result = self._explain(topic)
            self.last = self.audit.write(heard=text, intent="explain", args={"topic": topic}, result=result, reply=reply, dry_run=self.dry_run)
            return True
        if _NO.fullmatch(t):
            self.pending = None
            self.say(p.line("explain_no", address=False))
            return True
        if router.route_rules(text, follow_up) is not None:
            self.pending = None
            return self.handle(text, None, follow_up)
        pending["tries"] += 1
        if pending["tries"] >= 2:
            self.pending = None
            return False
        self.say(p.line("confirm_unclear", address=False))
        return True

    def _explain(self, topic: str):
        """A tutor-style explanation of a topic: written by the language model, shown as a sheet (definition, steps, example, the point)
        and spoken in about a minute. Only a topic (never screen text) is given to the model."""
        p = self.persona
        self._to_hud("loading", {"what": f"explaining {topic}"})
        self.say(p.line("explain_wait", address=False))
        try:
            data = self.brain.explain(topic)
        except BrainOffline:
            data = {}
        self._to_hud("loading", {"what": None})
        if not data:
            reply = p.line("explain_failed", address=False)
            self.say(reply)
            return reply, {"error": "no_explanation"}
        sheet = {"type": "explain", "topic": topic, **data}
        self._to_hud("briefing", sheet)                          # (drawn only if the JARVIS screen is already open)
        script = [{"say": data["definition"], "focus": None}]
        script += [{"say": f"{('First', 'Second', 'Third', 'Fourth', 'Finally')[i]}, {step[0].lower() + step[1:]}" if i < 4 else step, "focus": None}
                   for i, step in enumerate(data["steps"][:4])]
        if data.get("takeaway"):
            script.append({"say": data["takeaway"], "focus": None})
        spoken = self._speak_script(script, sheet)
        return spoken, {"explained": topic, "steps": len(data["steps"])}

    # ------------------------------------------------------------------ WhatsApp (Phase 6, part 3)
    def _route(self, text: str, follow_up: bool = False) -> Command | None:
        """The rules, after the short WhatsApp forms ("what does he want", "tell him I'll do it later", "next one") which only make
        sense while WhatsApp was just talked about."""
        if self._mail_fresh() and (edit := self._mail_context_command(router.clean(text, follow_up))):
            return edit                                          # "also mention ... in the email", "send the email"
        if self._wa_fresh():
            t = router.clean(text, follow_up)
            found = router.parse_whatsapp_context(t) if t else None
            if found is not None and self._wa_name_known(found):
                return found
        return router.route_rules(text, follow_up)

    def _wa_name_known(self, cmd: Command) -> bool:
        """A short form that names someone ("what does the fox say", "what did Priya say") only counts when that is a chat she has."""
        names = [r["name"] for r in (self.wa or {}).get("rows", [])]
        who = cmd.args.get("who")
        if cmd.intent == "wa_read" and who and who != "next":
            return bool(wa_skill.match_name(who, names))
        if cmd.intent == "wa_reply" and cmd.args.get("rest"):
            return wa_skill.split_name_and_text(cmd.args["rest"], names) is not None
        if cmd.intent == "wa_reply" and who:
            return bool(wa_skill.match_name(who, names))
        return True

    def _wa_fresh(self, seconds: float = 600) -> bool:
        return bool(self.wa) and time.monotonic() - self.wa["at"] < seconds

    def _log_args(self, cmd: Command) -> dict:
        """What the log keeps of a command: never a name or a message from WhatsApp, only that it happened and how long it was."""
        if cmd.intent == "wa_reply":
            return {"text_chars": len(str(cmd.args.get("text") or cmd.args.get("rest") or ""))}
        if cmd.intent == "wa_read":
            return {"mode": cmd.args.get("mode"), "named": bool(cmd.args.get("who"))}
        if cmd.intent == "calendar":
            return {"mode": cmd.args.get("mode"), "when": cmd.args.get("when"), "kinds": cmd.args.get("kinds")}
        if cmd.intent in ("compose", "compose_edit"):                  # never a name, address or the words of an email in the log
            return {"channel": cmd.args.get("channel"), "kind": cmd.args.get("kind"), "content_chars": len(str(cmd.args.get("content") or cmd.args.get("text") or ""))}
        return cmd.args

    def _messenger(self):
        dry, cfg = self.dry_run, getattr(self.cfg, "whatsapp", None)
        return wa_skill.Messenger(
            self.system, self.read_whatsapp, self.hands,
            front=(lambda hwnd: True) if dry else hud_window.bring_to_front,
            origin=(lambda hwnd: (0, 0)) if dry else screen.real_origin,
            sleep=(lambda seconds: None) if dry else time.sleep,
            pages=int(getattr(cfg, "list_pages", 3)), notches=int(getattr(cfg, "scroll_notches", 8)), dry=dry)

    def _wa_remember(self, **info):
        base = self.wa or {"rows": [], "queue": [], "open": None, "counts": {}}
        self.wa = {**base, **info, "at": time.monotonic()}

    def _whatsapp(self, cmd: Command, heard: str = ""):
        """The overview, reading a chat, writing a reply. Returns (reply, result for the log). `heard` is what she said, so a message
        keeps its capitals and punctuation."""
        p = self.persona
        try:
            if cmd.intent == "wa_summary":
                return self._wa_overview()
            if cmd.intent == "wa_read":
                return self._wa_read(cmd.args.get("who"), cmd.args.get("mode", "read"))
            return self._wa_reply(cmd.args, heard)
        except wa_skill.WhatsAppError as exc:
            if exc.kind == "not_open" and not self._wa_opening:          # not running: open it, wait for it, and carry on
                self._wa_opening = True
                try:
                    if self._open_whatsapp():
                        return self._whatsapp(cmd, heard)
                finally:
                    self._wa_opening = False
            return self._wa_failed(exc, cmd)
        except screen.ScreenError:
            reply = p.line("wa_failed", address=False)
            self.say(reply)
            return reply, {"error": "screen", "_spoken": True}

    _wa_opening = False

    def _open_whatsapp(self) -> bool:
        """WhatsApp is not running and she asked about it: start it and wait (up to about 12 seconds) until its window is there."""
        opened, _missing, _sites = open_apps_split(["whatsapp"], self.apps, self.dry_run)
        if not opened:
            return False
        self.say(self.persona.line("wa_opening", address=False))
        if self.dry_run:
            return True
        for _ in range(12):
            time.sleep(1.0)
            try:
                self._messenger().window()
                break
            except wa_skill.WhatsAppError:
                continue
        else:
            return False
        time.sleep(2.5)                                          # (the window is up, but its chat list needs a moment to load)
        return True

    def _wa_failed(self, exc, cmd: Command, name: str | None = None):
        """A WhatsApp problem, said plainly. 'ambiguous' becomes a question: which one?"""
        p = self.persona
        if exc.kind == "ambiguous" and exc.options:
            options = (", ".join(exc.options[:3]) + " or " + exc.options[3]) if len(exc.options) >= 4 else \
                (", ".join(exc.options[:-1]) + " or " + exc.options[-1])
            self.say(p.line("wa_pick", options=options, address=False))
            self.pending = {"kind": "wa_pick", "options": list(exc.options[:4]), "tries": 0,
                            "then": lambda chosen: self._whatsapp(Command(cmd.intent, {**cmd.args, "who": chosen, "rest": None}))}
            return "(asked which chat)", {"error": "ambiguous", "_spoken": True}
        who = name or cmd.args.get("who") or cmd.args.get("rest") or "that chat"
        key = {"not_open": "wa_not_open", "no_list": "wa_no_list", "no_front": "wa_no_front", "not_found": "wa_not_found",
               "changed": "wa_changed", "no_composer": "wa_no_composer"}.get(exc.kind, "wa_failed")
        reply = p.line(key, name=who, address=False)
        self.say(reply)
        return reply, {"error": exc.kind, "_spoken": True}

    @staticmethod
    def _plural(n: int, word: str, many: str | None = None) -> str:
        return f"{n} {word if n == 1 else (many or word + 's')}"

    def _wa_overview(self):
        """"Analyse my WhatsApp": who has unread messages, how many, people or groups; shown on the screen, with an offer to read them."""
        p = self.persona
        self.say(p.line("wa_wait", address=False))
        info = self._messenger().overview()
        rows, unread = info["rows"], info["unread"]
        if not self.quiet:                                       # the facts behind the count (no names): what was taken for a badge
            print(f"[whatsapp] Chats icon says {info['rail']}; badges seen: {info.get('debug')}; dropped as not real: {info.get('trimmed', 0)}", flush=True)
        self._wa_remember(rows=rows, queue=[r["name"] for r in unread], open=None,
                          counts={wa_skill._norm(r["name"]): r["unread"] for r in unread})
        log = {"chats_seen": len(rows), "unread_chats": len(unread), "unread": info["total"], "people": info["people"], "groups": info["groups"]}
        card = lambda r: {"name": r["name"], "count": r["unread"], "preview": r["preview"], "group": r["group"]}
        self._show_sheet({"type": "wa_overview", "total": info["total"], "seen": len(rows), "complete": info["complete"], "exact": info["exact"],
                          "people": [card(r) for r in unread if not r["group"]], "groups": [card(r) for r in unread if r["group"]],
                          "latest": [r["name"] for r in rows[:4]]})
        if not unread:
            self.say(p.line("wa_none", address=False))
            if rows:
                self.say(p.line("wa_latest", names=join_names([r["name"] for r in rows[:3]]), address=False))
            return "(looked at WhatsApp: nothing unread)", {**log, "_spoken": True}
        kinds = " and ".join(part for part in (self._plural(info["people"], "person", "people") if info["people"] else "",
                                               self._plural(info["groups"], "group") if info["groups"] else "") if part)
        count_text = ("at least " if not info["exact"] else "") + self._plural(info["total"], "unread message")
        self.say(p.line("wa_overview", count_text=count_text, chats_text=self._plural(len(unread), "chat"), kinds_text=kinds, address=False))
        if not info["complete"]:
            self.say(p.line("wa_partial", address=False))
        names = [r["name"] for r in unread[:5]] + ([f"{len(unread) - 5} more"] if len(unread) > 5 else [])
        self.say(p.line("wa_from", names=join_names(names), address=False))
        self.say(p.line("wa_offer_read", address=False))
        self.pending = {"kind": "wa_offer", "tries": 0}
        return f"(looked at WhatsApp: {info['total']} unread)", {**log, "_spoken": True}

    def _wa_read(self, who: str | None, mode: str = "read"):
        """Open a chat and read its new messages aloud (or give the gist). who: a name, None = the chat just talked about, "next"."""
        p = self.persona
        ctx = self.wa or {"rows": [], "queue": [], "open": None, "counts": {}}
        if who == "next" and not ctx["queue"]:
            self.say(p.line("wa_no_more", address=False))
            return "(nothing left to read)", {"_spoken": True}
        if who in (None, "next"):
            who = ctx["queue"][0] if (who == "next" or not ctx["open"]) and ctx["queue"] else ctx["open"]
        if not who:
            self.say(p.line("wa_whose", address=False))
            return "(asked whose messages)", {"_spoken": True}
        self.say(p.line("wa_gist_wait" if mode == "gist" else "wa_wait", address=False))
        counted = wa_skill.match_name(who, list(ctx["counts"]))
        chat = self._messenger().read_chat(who, ctx["counts"].get(counted[0]) if counted else None)
        title, messages = chat["title"] or who, chat["messages"]
        queue = [n for n in ctx["queue"] if not wa_skill.match_name(title, [n]) and not wa_skill.match_name(who, [n])]
        self._wa_remember(open=title, queue=queue)
        log = {"messages": len(messages), "group": chat["group"]}
        if not messages:
            self.say(p.line("wa_read_none", name=title, address=False))
            return "(opened a chat, nothing readable)", {**log, "_spoken": True}
        self._show_sheet({"type": "wa_messages", "title": title, "group": chat["group"], "messages": messages})
        count_text = self._plural(len(messages), "message")
        if mode == "gist":
            transcript = f"Chat with: {title}.\nMessages:\n" + "\n".join(f"{m['side']}: {m['text']}" for m in messages)
            try:
                seen = self.brain.describe("chat", title, transcript[:1300])
            except BrainOffline:
                seen = {"summary": ""}
            if seen.get("summary"):
                self.say(seen["summary"])
                return f"(gave the gist of a chat)", {**log, "_spoken": True}
        intro = p.line("wa_read_intro_group" if chat["group"] else "wa_read_intro", name=title, count_text=count_text, address=False)
        script = [{"say": intro, "focus": None}] + [{"say": m["text"], "focus": None} for m in messages]
        upto, used = 1, 0
        for m in messages:                                       # about a hundred words, then offer the rest
            if used and used + len(m["text"].split()) > 110:
                break
            used += len(m["text"].split())
            upto += 1
        self._speak_script(script, None, upto=upto)
        if self.voice.interrupted:
            return "(read a chat, stopped)", {**log, "_spoken": True}
        if self.resume:
            self.say(p.line("screen_more", address=False))
        elif queue:
            self.say(p.line("wa_next", name=queue[0], address=False))
            self.pending = {"kind": "wa_next", "next": queue[0], "tries": 0}
        else:
            self.say(p.line("wa_reply_offer", address=False))
            self.pending = {"kind": "wa_reply_offer", "tries": 0}
        return "(read a chat)", {**log, "_spoken": True}

    def _wa_reply(self, args: dict, heard: str = ""):
        """"Tell Sam I'll do it later": open the chat, type the message (not sent), bring WhatsApp to the front and ask for her yes."""
        p = self.persona
        who, text, rest = args.get("who"), args.get("text"), args.get("rest")
        if rest and not (who and text):
            names = [r["name"] for r in (self.wa or {}).get("rows", [])] or self._messenger().chat_names()
            split = wa_skill.split_name_and_text(rest, names)
            if any(wa_skill.name_score(rest, n) >= 94 for n in names):         # "message rahul verma": all of it is a name
                who, text = rest, None
            elif split and args.get("explicit") and len(split[1].split()) < 2:
                who, text = rest, None                                         # "send a message to sam bhatt": one stray word is part of the name
            elif split:
                who, text = split
            elif args.get("explicit") and not _MESSAGE_WORDS.search(rest):
                who, text = rest, None                                         # "send a message to uncle joe": no such chat visible, still a name
            elif len(rest.split()) >= 3:
                who, text = rest.split()[0], " ".join(rest.split()[1:])
        if text and heard:                                                         # her own words, capitals and punctuation, not the cleaned sentence
            text = wa_skill.raw_message(heard, text)
        if text and not who and self._wa_fresh():                                  # "it's going good to Sam": the end names the chat
            names = [r["name"] for r in (self.wa or {}).get("rows", [])] or self._messenger().chat_names()
            text, peeled = wa_skill.peel_recipient(text, names)
            who = peeled or who
        if not who and self._wa_fresh():
            who = self.wa.get("open")
        if who and not text:                                                       # "write a message to Sam": what should it say?
            self.say(p.line("wa_what_say", address=False))
            self.pending = {"kind": "wa_compose", "name": who, "tries": 0}
            return "(asked what to say)", {"_spoken": True}
        if not who or not text:
            self.say(p.line("wa_who", address=False))
            if text:                                                               # the message is known, the chat is not: the next words name it
                self.pending = {"kind": "wa_whom", "text": text, "tries": 0}
            return "(asked who to message)", {"_spoken": True}
        text = wa_skill.tidy_message(text)
        self.say(p.line("wa_typing", address=False))
        try:
            return self._wa_draft(who, text)
        except wa_skill.WhatsAppError as exc:
            if exc.kind == "ambiguous":                          # two chats fit the name: ask which, and keep the message
                return self._wa_failed(exc, Command("wa_reply", {"who": who, "text": text}))
            raise

    def _wa_draft(self, who: str, text: str, replaced: bool = False, brief: bool = False):
        p = self.persona
        info = self._messenger().type_draft(who, text)
        name = info["title"] or who
        self._wa_remember(open=name)
        self._show_sheet({"type": "wa_draft", "to": name, "text": text, "verified": info["verified"]})
        if replaced:
            self.say(p.line("wa_replaced", address=False))
        if brief and len(text.split()) > 40:                      # a long written message: the start, the size; the rest is on the screen
            first = re.split(r"(?<=[.!?])\s+", text.strip())[0]
            first = first if len(first.split()) <= 24 else " ".join(first.split()[:22]) + "..."
            self.say(p.line("wa_confirm_long", name=name, first=first, words=len(text.split()), address=False))
        else:
            self.say(p.line("wa_confirm", name=name, text=text if text[-1:] in ".!?" else text + ".", address=False))
        if not info["verified"]:
            self.say(p.line("wa_unverified", address=False))
        self.pending = {"kind": "wa_draft", "name": name, "text": text, "tries": 0}
        return "(typed a message, waiting for yes)", {"drafted": True, "chars": len(text), "verified": info["verified"], "_spoken": True}

    def _wa_classify(self, t: str, drafting: bool):
        """What an answer means: ("yes",), ("no",), ("drop",), ("replace", text), ("add", text) or None."""
        if not t:
            return None
        if drafting:
            if _WA_DROP.fullmatch(t):
                return ("drop",)
            for pattern in _WA_REPLACE:
                if m := pattern.fullmatch(t):
                    return ("replace", m.group("text").strip())
            if m := _WA_ADD.fullmatch(t):
                return ("add", m.group("text").strip())
        if _WA_YES.fullmatch(t) and _WA_STRONG_YES.search(t):
            return ("yes",)
        if not drafting and _WA_READ_YES.fullmatch(t):            # (only for "shall I read them?"; never counts as a yes to a message)
            return ("yes",)
        if _WA_NO.fullmatch(t):
            return ("no",)
        return None

    def _answer_wa(self, text: str, follow_up: bool) -> bool:
        """An answer to one of WhatsApp's questions: send it? read them? the next one? reply? what to say? which one?"""
        pending, p = self.pending, self.persona
        t = router.clean(text, follow_up)
        kind = pending["kind"]
        if kind == "wa_draft":
            return self._answer_wa_draft(text, t, follow_up)
        if kind == "wa_compose":                                 # "What should I say?": whatever she says is the message
            if _WA_NO.fullmatch(t) or _WA_DROP.fullmatch(t) or not t:
                self.pending = None
                self.say(p.line("cancel", address=False))
                return True
            if re.fullmatch(r"(?:reply|say|message|text|write|type|send|answer|respond|tell (?:him|her|them))(?: back)?(?: please)?", t):
                pending["tries"] += 1                              # only the word "reply": that is not the message
                if pending["tries"] >= 3:
                    self.pending = None
                    self.say(p.line("cancel", address=False))
                else:
                    self.say(p.line("wa_what_say", address=False))
                return True
            if (again := router.parse_whatsapp(t)) is not None and again.intent == "wa_reply" and (again.args.get("who") or again.args.get("rest")):
                self.pending = None                              # she said the whole command again ("send a message to Sam"): not a message
                return self.handle(text, None, follow_up)
            said_text = text.strip()
            if (given := router.parse_whatsapp_context(t)) and given.intent == "wa_reply" and given.args.get("text"):
                said_text = wa_skill.raw_message(text, given.args["text"])        # "reply it's going good" -> "it's going good"
            self.pending = None
            reply, result = self._whatsapp(Command("wa_reply", {"who": pending["name"], "text": said_text}, tier=2))
            self.last = self.audit.write(heard="(a message to type)", intent="wa_reply", args={"text_chars": len(text)}, tier=2,
                                         result={k: v for k, v in result.items() if k != "_spoken"}, reply=reply, dry_run=self.dry_run)
            return True
        if kind == "wa_whom":                                    # "Which chat is it for?": the answer is a name
            if _WA_NO.fullmatch(t) or _WA_DROP.fullmatch(t) or not t:
                self.pending = None
                self.say(p.line("cancel", address=False))
                return True
            if self._route(text, follow_up) is not None:         # a whole new command is not a name
                self.pending = None
                return self.handle(text, None, follow_up)
            who = re.sub(r"\s+(?:on|in) whatsapp$", "", re.sub(r"^(?:to|for|it'?s for|it is for|send it to|tell)\s+", "", t)).strip()
            self.pending = None
            reply, result = self._whatsapp_safe(Command("wa_reply", {"who": who, "text": pending["text"]}, tier=2))
            self.last = self.audit.write(heard="(a chat name)", intent="wa_reply", args={"text_chars": len(pending["text"])}, tier=2,
                                         result={k: v for k, v in result.items() if k != "_spoken"}, reply=reply, dry_run=self.dry_run)
            return True
        if kind == "wa_pick":
            options = pending["options"]
            chosen = wa_skill.match_name(t, options)
            ordinal = {"first": 0, "one": 0, "1": 0, "second": 1, "two": 1, "2": 1, "third": 2, "three": 2, "3": 2, "last": len(options) - 1}
            word = next((w for w in t.split() if w in ordinal), None)
            if len(chosen) == 1 or word is not None:
                name = chosen[0] if len(chosen) == 1 else options[min(ordinal[word], len(options) - 1)]
                self.pending = None
                reply, result = pending["then"](name)
                self.last = self.audit.write(heard="(picked a chat)", intent="wa_pick", result={k: v for k, v in result.items() if k != "_spoken"},
                                             reply=reply, dry_run=self.dry_run)
                return True
            if _WA_NO.fullmatch(t) or _WA_DROP.fullmatch(t):
                self.pending = None
                self.say(p.line("cancel", address=False))
                return True
        else:
            meaning = self._wa_classify(t, drafting=False)
            if meaning and meaning[0] == "yes":
                self.pending = None
                if kind == "wa_reply_offer":
                    self.say(p.line("wa_what_say", address=False))
                    self.pending = {"kind": "wa_compose", "name": (self.wa or {}).get("open"), "tries": 0}
                    return True
                who = pending.get("next") or ((self.wa or {}).get("queue") or [None])[0]
                reply, result = self._whatsapp_safe(Command("wa_read", {"who": who, "mode": "read"}))
                self.last = self.audit.write(heard=text, intent="wa_read", args={"named": True}, result={k: v for k, v in result.items() if k != "_spoken"},
                                             reply=reply, dry_run=self.dry_run)
                return True
            if meaning and meaning[0] == "no":
                self.pending = None
                self.say(p.line("cancel", address=False))
                return True
            queue = (self.wa or {}).get("queue") or []
            bare = re.sub(r"\s+(?:messages?|chat|please)$", "", re.sub(r"^(?:(?:yes|ok|okay|please)[\s,]+)?(?:read|open|show|play|check|go to|pull up)"
                                                                         r"(?: me)?(?: the)?\s+", "", t))
            named = wa_skill.match_name(bare, queue) if bare and kind in ("wa_offer", "wa_next") else []
            if len(named) == 1:                                  # just a name: "Sam"
                self.pending = None
                reply, result = self._whatsapp_safe(Command("wa_read", {"who": named[0], "mode": "read"}))
                self.last = self.audit.write(heard=text, intent="wa_read", args={"named": True}, result={k: v for k, v in result.items() if k != "_spoken"},
                                             reply=reply, dry_run=self.dry_run)
                return True
        if self._route(text, follow_up) is not None:             # a whole new command is not an answer
            self.pending = None
            return self.handle(text, None, follow_up)
        pending["tries"] += 1
        if pending["tries"] >= 2:
            self.pending = None
            self.say(p.line("cancel", address=False))
            return True
        self.say(p.line("confirm_unclear", address=False))
        return True

    def _whatsapp_safe(self, cmd: Command):
        try:
            return self._whatsapp(cmd)
        except Exception as exc:                                 # (a crash inside an answer must not leave her hanging)
            reply = self.persona.line("error")
            self.say(reply)
            return reply, {"error": repr(exc)}

    def _answer_wa_draft(self, text: str, t: str, follow_up: bool) -> bool:
        """The message is typed and waiting. Yes sends it; no leaves it unsent; drop it erases it; replace it with... or add ... changes it.
        Nothing is sent without a clear yes."""
        pending, p = self.pending, self.persona
        if self.draft is not None and self.draft.channel == "whatsapp" and self.draft.fresh() and (change := parse_edit(t, True)) \
                and change[0] in ("shorter", "longer", "formal", "casual", "remove") and change[1] not in ("it", "that", "this", "everything", "all"):
            return self._wa_revise(change[0], change[1], text, pending)      # "make it shorter": the written message is changed by the model
        meaning = self._wa_classify(t, drafting=True)
        name, current = pending["name"], pending["text"]
        audit = lambda intent, result, reply: setattr(self, "last", self.audit.write(
            heard=text, intent=intent, args={"confirmed": intent == "wa_send"}, tier=2, result=result, reply=reply, dry_run=self.dry_run))
        if meaning and meaning[0] == "yes":
            self.pending = None
            self._show_sheet({"type": "dismiss"})
            try:
                out = self._messenger().send(name)
            except wa_skill.WhatsAppError as exc:
                reply, result = self._wa_failed(exc, Command("wa_reply", {}), name)
                audit("wa_send", {"sent": False, "error": exc.kind}, reply)
                return True
            reply = p.line("wa_sent" if out["cleared"] else "wa_sent_unsure", name=name, address=False)
            self.say(reply)
            if self.draft is not None and self.draft.channel == "whatsapp":
                self.draft = None
            self._wa_remember()
            audit("wa_send", {"sent": True, "chars": len(current), "seen_gone": bool(out["cleared"])}, "(sent)")
            return True
        if meaning and meaning[0] == "no":
            self.pending = {**pending, "quiet": True, "tries": 0}     # (still open for "replace it with ..." / "drop it"; anything else ends it quietly)
            self._show_sheet({"type": "dismiss"})
            self.say(p.line("wa_not_sent", address=False))
            audit("wa_no_send", {"sent": False}, "(not sent)")
            return True
        if meaning and meaning[0] == "drop":
            self.pending = None
            self._show_sheet({"type": "dismiss"})
            try:
                self._messenger().clear_draft(name)
            except (wa_skill.WhatsAppError, screen.ScreenError) as exc:
                reply, _ = self._wa_failed(exc, Command("wa_reply", {}), name) if isinstance(exc, wa_skill.WhatsAppError) else (self.persona.line("wa_failed"), None)
                audit("wa_drop", {"dropped": False}, reply)
                return True
            self.say(p.line("wa_dropped", address=False))
            audit("wa_drop", {"dropped": True}, "(dropped)")
            return True
        if meaning and meaning[0] in ("replace", "add"):
            said_new = wa_skill.raw_message(text, meaning[1])
            new = said_new if meaning[0] == "replace" else f"{current} {said_new}"
            if self.draft is not None and self.draft.channel == "whatsapp":      # her own words went in: keep the draft in step, local only
                self.draft.set_body(new)
                if privacy_check(said_new):
                    self.draft.cloud_safe = False
            self.pending = None
            reply, result = self._whatsapp_safe_draft(name, wa_skill.tidy_message(new))
            audit("wa_replace", {k: v for k, v in result.items() if k != "_spoken"}, reply)
            return True
        if pending.get("quiet"):                                 # she said no and moved on: the draft stays, nothing more is asked
            self.pending = None
            return self.handle(text, None, follow_up)
        if self._route(text, follow_up) is not None:             # a whole new command: the draft stays in the box, unsent
            self.pending = None
            self._show_sheet({"type": "dismiss"})
            self.say(p.line("wa_unsent", address=False))
            return self.handle(text, None, follow_up)
        pending["tries"] += 1
        if pending["tries"] >= 3:
            self.pending = None
            self._show_sheet({"type": "dismiss"})
            self.say(p.line("wa_unsent", address=False))
            return True
        self.say(p.line("wa_unclear", address=False))
        return True

    def _whatsapp_safe_draft(self, name: str, text: str, brief: bool = False):
        try:
            return self._wa_draft(name, text, replaced=True, brief=brief)
        except wa_skill.WhatsAppError as exc:
            return self._wa_failed(exc, Command("wa_reply", {}), name)
        except screen.ScreenError:
            reply = self.persona.line("wa_failed", address=False)
            self.say(reply)
            return reply, {"error": "screen"}

    def _speak_script(self, script: list[dict], data: dict | None = None, upto: int | None = None) -> str:
        """Read a briefing aloud one passage at a time. Each passage names the story it is about, so the
        screen can light that story up while it is being read. A spoken "stop" ends it at once, and "continue"
        picks it up again from the passage that was cut off."""
        spoken = []

        def begins(passage):                                 # called as each passage starts to be HEARD
            spoken.append(passage["say"])
            self.recent_said.append(passage["say"])
            if passage.get("focus"):
                self._to_hud("focus", {"id": passage["focus"]})
                if self.context:
                    self.context["focus"] = passage["focus"]
            elif "focus" in passage:                         # an introduction or closing line: nothing lit up
                self._to_hud("focus", {"id": None})
            self.emit("jarvis", passage["say"])

        part = script if upto is None else script[:upto]     # (upto: read only the first passages now, offer the rest)
        with self._barge_in():                               # one listener for the whole briefing
            started = self.voice.say_script([(p["say"], p) for p in part], begins)
        self._to_hud("focus", {"id": None})
        self._to_hud("state", {"orb": "ready"})
        if self.voice.interrupted and started < len(part):
            # cut off: remember where, so "continue" can carry on (from the start of the passage that was interrupted)
            self.resume = {"script": script, "from": max(started - 1, 0), "data": data, "at": time.monotonic()}
        elif len(part) < len(script):
            self.resume = {"script": script, "from": len(part), "data": data, "at": time.monotonic()}   # the rest, for "continue"
        else:
            self.resume = None
        return " ".join(spoken)

    def _resume(self):
        """"Continue with the news": read the rest of what was cut off. Returns (reply, result)."""
        p, r = self.persona, self.resume
        if not r or time.monotonic() - r["at"] > 900:
            self.resume = None
            return p.line("resume_nothing", address=False), {"error": "nothing_to_resume"}
        rest = r["script"][r["from"]:]
        self.resume = None
        if r.get("data"):                                    # bring the screen back if it was closed meanwhile
            self._show_hud_for_briefing()
            self._to_hud("briefing", r["data"])
        self.say(p.line("resume_go", address=False))
        spoken = self._speak_script(rest, r.get("data"))
        return spoken, {"resumed": True, "passages": len(rest), "_spoken": True}

    # ------------------------------------------------------------------ system control (Phase 4)
    def _app_rows(self, apps: list[dict], closing=()) -> list[dict]:
        return [{"name": a["name"], "title": a["titles"][0] if a["titles"] else "", "windows": len(a["hwnds"]),
                 "front": a["front"], "protected": a["protected"], "closing": a["name"] in closing} for a in apps]

    def _show_sheet(self, data: dict):
        """Put a system-control sheet on the JARVIS screen IF it is already open. It is never opened or brought in front
        for these (C's rule: asking "what's on my screen" or opening a folder must not make the JARVIS screen jump up);
        the spoken answer is complete without it."""
        self._to_hud("briefing", data)

    def _system(self, cmd: Command):
        """What is open, closing apps, laptop status, Bluetooth, locking, volume. Returns (reply, result for the log)."""
        p, a, ctl = self.persona, cmd.args, self.system
        if cmd.intent == "windows":
            mode = a.get("mode", "list")
            apps = ctl.apps()                              # read first: showing the screen would put it in front
            visible = [x for x in apps if x["name"] != _MY_SCREEN]
            playing = ctl.now_playing() if mode == "playing" else None
            self._show_sheet({"type": "windows", "mode": mode, "apps": self._app_rows(apps), "playing": playing})
            if mode == "playing":
                return (p.line("now_playing", address=False, **playing) if playing else p.line("now_playing_none", address=False),
                        {"playing": playing})
            if mode == "chrome":                        # "how many Chrome profiles are open": a Chrome window's title ends with its profile
                titles = [t for x in visible if x["exe"] == "chrome" for t in x["titles"]]
                if not titles:
                    return p.line("chrome_none", address=False), {"chrome_windows": 0}
                profiles: list[str] = []
                for t in titles:
                    found = re.search(r"\s[-–—]\sGoogle Chrome(?:\s[-–—]\s(?P<who>.+))?$", t)
                    who = (found.group("who") if found else None) or "the main profile"
                    if who not in profiles:
                        profiles.append(who)
                windows = self._plural(len(titles), "window")
                if len(profiles) == 1:
                    return p.line("chrome_profiles_one", windows=windows, address=False), {"chrome_windows": len(titles), "profiles": 1}
                return (p.line("chrome_profiles", windows=windows, count=f"{len(profiles)} profiles", names=join_names(profiles), address=False),
                        {"chrome_windows": len(titles), "profiles": len(profiles)})
            if mode == "front":
                front = next((x for x in visible if x["front"]), visible[0] if visible else None)
                if front is None:
                    return p.line("windows_none", address=False), {"apps": []}
                title = re.sub(r"\s*[-–—]\s*(?:Google Chrome|Microsoft.? Edge|Mozilla Firefox)$", "",
                               front["titles"][0]).strip()
                if title and title.lower() != front["name"].lower():
                    return p.line("front_window_title", app=front["name"], title=title[:80], address=False), {"front": front["name"]}
                return p.line("front_window", app=front["name"], address=False), {"front": front["name"]}
            if not visible:
                return p.line("windows_none", address=False), {"apps": []}
            names = [x["name"] for x in visible]
            if len(names) <= 6:
                return p.line("windows_list", count=len(names), apps=join_names(names), address=False), {"apps": names}
            return p.line("windows_more", count=len(names), apps=join_names(names[:5]), more=len(names) - 5, address=False), {"apps": names}

        if cmd.intent == "close_apps":
            return self._close_request(a)

        if cmd.intent == "status":
            data = ctl.status()
            self._show_sheet({"type": "status", **data})
            focus, battery = a.get("focus", "all"), data["battery"]
            if focus == "storage":
                d = data["disk"]
                return p.line("status_storage", percent=d["percent"], free=d["free"], total=d["total"], address=False), data
            if focus == "memory":
                r = data["ram"]
                return p.line("status_memory", percent=r["percent"], free=r["free"], total=r["total"], address=False), data
            if focus == "cpu":
                return p.line("status_cpu", cpu=data["cpu"], address=False), data
            power = (f"The battery is at {battery['percent']} percent, {'charging' if battery['plugged'] else 'unplugged'}."
                     if battery else "")
            return p.line("status_all", cpu=data["cpu"], ram=data["ram"]["percent"], free=data["disk"]["free"],
                          power=power, address=False).strip(), data

        if cmd.intent == "bluetooth":
            want = a.get("state")
            try:
                res = ctl.bluetooth(want)
            except (OSError, subprocess.SubprocessError) as exc:
                return p.line("bluetooth_error", address=False), {"error": repr(exc)[:120]}
            state = res["state"]
            if state == "none":
                return p.line("bluetooth_none", address=False), res
            self._show_sheet({"type": "action", "title": "Bluetooth", "value": state.upper(), "icon": "ᛒ",
                              "tone": "" if state == "on" else "off",
                              "detail": "read back from Windows" if want else "current state"})
            if want is None:
                return p.line(f"bluetooth_state_{state}", address=False), res
            if res.get("failed"):
                return p.line("bluetooth_failed", state=state, address=False), res
            return p.line(f"bluetooth_already_{state}" if res.get("already") else f"bluetooth_switched_{state}", address=False), res

        if cmd.intent == "wifi":
            want = a.get("state")
            try:
                res = ctl.wifi_power(want)
            except (OSError, subprocess.SubprocessError) as exc:
                return p.line("wifi_error", address=False), {"error": repr(exc)[:120]}
            state = res["state"]
            if state == "none":
                return p.line("wifi_radio_none", address=False), res
            self._show_sheet({"type": "action", "title": "Wi-Fi", "value": state.upper(), "icon": "\u25ce",
                              "tone": "" if state == "on" else "off", "detail": "read back from Windows"})
            if want is None:
                return p.line(f"wifi_state_{state}", address=False), res
            if res.get("failed"):
                return p.line("wifi_failed", state=state, address=False), res
            return p.line(f"wifi_already_{state}" if res.get("already") else f"wifi_switched_{state}", address=False), res

        if cmd.intent == "wifi_connect":
            res = ctl.connect_wifi(a["name"])
            if not res.get("found"):
                return p.line("wifi_profile_unknown", name=a["name"], address=False), res
            if not res.get("connected"):
                return p.line("wifi_join_failed", name=res["name"], address=False), res
            self._show_sheet({"type": "action", "title": "Wi-Fi", "value": res["name"].upper()[:24], "icon": "\u25ce",
                              "detail": "connected"})
            return p.line("wifi_joined", name=res["name"], address=False), res

        if cmd.intent == "brightness":
            res = ctl.brightness(a["action"], int(a.get("steps", 3)), a.get("level"))
            if res.get("error") == "none":
                return p.line("brightness_none", address=False), res
            if res.get("error"):
                return p.line("brightness_error", address=False), res
            self._show_sheet({"type": "action", "title": "Brightness", "value": f"{res['level']}%", "icon": "\u2600",
                              "detail": "screen brightness", "level": res["level"]})
            if res.get("failed"):
                return p.line("brightness_error", address=False), res
            return p.line("brightness_level", level=res["level"], address=False), res

        if cmd.intent == "volume":
            if a.get("action") == "set" and int(a.get("level") or 0) > 100:       # "volume 240" (misheard 40?): never a blast
                return p.line("volume_range", address=False), {"declined": "volume_range"}
            res = ctl.volume(a["action"], int(a.get("steps", 5)), a.get("level"))
            if res.get("unreadable"):                                              # "what's my volume", but Windows won't say
                self.emit("note", f"volume: could not read the level ({ctl.last_error or 'no reason given'})")
                return p.line("volume_unknown", address=False), res
            if res.get("keys"):                                                    # Windows' audio was unreachable: say why in the log
                self.emit("note", f"volume: Windows' audio could not be used ({ctl.last_error or 'no reason given'}); used the volume keys")
            if res.get("level") is not None:                   # Windows told us the real level
                muted = bool(res.get("muted"))
                self._show_sheet({"type": "action", "title": "Volume", "value": "MUTED" if muted else f"{res['level']}%",
                                  "icon": "♫", "tone": "off" if muted else "", "detail": "read from Windows",
                                  "level": 0 if muted else res["level"]})
                if res["action"] in ("mute", "unmute"):
                    return p.line("volume_muted" if muted else "volume_unmuted", address=False), res
                return p.line("volume_level", level=res["level"], address=False), res
            self._show_sheet({"type": "action", "title": "Volume", "value": res["action"].upper(), "icon": "♫",
                              "detail": "the volume keys (Windows would not report the level)"})
            return p.line("volume_mute" if res["action"] in ("mute", "unmute") else
                          f"volume_{res['action']}", level=res.get("level"), address=False), res

        if cmd.intent == "screen":                          # say it first, then lock (the only thing done to the display)
            reply = p.line("screen_lock", address=False)
            self.say(reply)
            return reply, {**ctl.screen("lock"), "_spoken": True}

        if cmd.intent == "not_allowed":
            what = a.get("what")
            if what == "screen":
                return p.line("not_allowed_screen", address=False), {"declined": "screen"}
            return p.line("not_allowed_setting", label=_SETTING_LABELS.get(what, "that"), address=False), {"declined": what}

        if cmd.intent == "setting":
            name = a["name"]
            info = ctl.setting(name)
            label = _SETTING_LABELS.get(name, name)
            if name == "internet":
                reply = (p.line("internet_up", detail=info["detail"], address=False) if info["on"] and info.get("detail")
                         else p.line("internet_up_plain", address=False) if info["on"] else p.line("internet_down", address=False))
                value, detail = ("ONLINE" if info["on"] else "OFFLINE"), info.get("detail") or ""
            elif name == "wifi":
                if info.get("absent"):
                    reply, value, detail = p.line("wifi_absent", address=False), "NONE", "no Wi-Fi adapter"
                elif info["on"]:
                    reply = p.line("wifi_connected", ssid=info["detail"], signal=info.get("signal") or "?", address=False)
                    value, detail = info["detail"], f"signal {info.get('signal')}%"
                else:
                    reply, value, detail = p.line("wifi_none", address=False), "NOT CONNECTED", ""
            elif not info["known"]:
                reply, value, detail = p.line("setting_unknown", label=label.lower(), address=False), "?", "cannot read it here"
            else:
                reply = p.line("setting_on" if info["on"] else "setting_off", label=label, address=False)
                value, detail = ("ON" if info["on"] else "OFF"), "read from Windows"
            self._show_sheet({"type": "action", "title": label, "value": value, "icon": _SETTING_ICONS.get(name, "◆"),
                              "tone": "off" if value in ("OFF", "OFFLINE", "NOT CONNECTED", "?") else "", "detail": detail})
            return reply, info

        if cmd.intent == "open_folder":
            found = folders.find(a["name"], (self.system.cfg.get("folders") or {}))
            if found is None:
                return p.line("folder_missing", name=a["name"], address=False), {"error": "no_folder"}
            target, shown = found
            ok = folders.open_folder(target, self.dry_run)
            if not ok:
                return p.line("folder_missing", name=a["name"], address=False), {"error": "open_failed"}
            self._show_sheet({"type": "action", "title": "File Explorer", "value": shown.upper()[:28], "icon": "▤",
                              "detail": "opened"})
            return p.line("folder_opened", folder=shown, address=False), {"folder": shown}
        return p.line("didnt_catch"), {}

    def _close_request(self, a: dict):
        """Close one app, several, the one in front, or everything: politely, and with a spoken yes where it matters."""
        p, ctl = self.persona, self.system
        apps = ctl.apps()
        mine = [x for x in apps if x["name"] != _MY_SCREEN]
        targets, missing = [], []
        if a.get("all"):
            targets = apps
        elif a.get("front"):
            front = next((x for x in mine if x["front"]), mine[0] if mine else None)
            targets = [front] if front else []
        else:
            for name in a.get("names", []):
                hits = ctl.match(name)
                if not hits:
                    missing.append(name)
                for hit in hits:
                    if hit not in targets:
                        targets.append(hit)
        closable, kept = ctl.closable(targets)
        if not targets:
            if a.get("all"):
                return p.line("close_all_none", address=False), {"closed": []}
            self.emit("note", f"close: nothing matched {missing}; the apps I can see are {[x['name'] for x in apps]} "
                              "(a window that Windows has hidden or parked is not counted)")
            return p.line("close_none", name=(missing or ["that"])[0], address=False), {"error": "not_open", "missing": missing}
        if not closable:
            return (p.line("close_protected", apps=join_names([x["name"] for x in kept]), address=False),
                    {"error": "protected", "kept": [x["name"] for x in kept]})
        names = [x["name"] for x in closable]
        if ctl.needs_confirmation(closable, bool(a.get("all"))):
            listing = join_names(names) if len(names) <= 5 else f"{len(names)} apps: {join_names(names[:4])} and others"
            reply = p.line("close_confirm", apps=listing, address=False)
            left_alone = [x["name"] for x in kept if x["name"] != _MY_SCREEN]
            if left_alone:
                reply += " " + p.line("close_confirm_kept", kept=join_names(left_alone), address=False)
            self._show_sheet({"type": "confirm", "title": "Close these apps?", "items": names,
                              "kept": [x["name"] for x in kept]})
            self.pending = {"kind": "confirm", "tries": 0, "run": lambda: self._close_checked(closable)}
            return reply, {"asked": "confirm", "apps": names}
        return self._close_checked(closable)

    def _close_checked(self, apps: list[dict]):
        """Close what is calm now; for anything that looks busy (using the processor, running a command, not
        responding) say what it seems to be doing and ask again, as C asked. Yes closes it, no leaves it running."""
        p = self.persona
        busy = self.system.busy(apps)
        calm = [x for x in apps if x["name"] not in busy]
        hot = [x for x in apps if x["name"] in busy]
        if not hot:
            return self._close_now(apps)
        said, result = "", {"closed": [], "left": []}
        if calm:
            said, result = self._close_now(calm)
            said += " "
        names = [x["name"] for x in hot]
        if len(hot) == 1:
            ask = p.line("busy_confirm", app=names[0], why=busy[names[0]], address=False)
        else:
            ask = p.line("busy_confirm_many", apps=join_names(names), address=False)
        self._show_sheet({"type": "confirm", "title": "Still running. Close anyway?", "items": names, "kept": [],
                          "note": "; ".join(f"{n} {busy[n]}" for n in names)})
        self.pending = {"kind": "confirm", "tries": 0, "no_key": "busy_no", "run": lambda: self._close_now(hot)}
        return said + ask, {**result, "asked": "busy", "busy": busy}

    def _close_now(self, apps: list[dict]):
        p = self.persona
        res = self.system.close(apps)
        closed, left = res["closed"], res["left"]
        self._show_sheet({"type": "windows", "mode": "list", "apps": self._app_rows(self.system.apps(), closing=left),
                          "note": (f"Closed {join_names(closed)}" if closed else "") + (f". Still open: {join_names(left)}" if left else "")})
        listing = join_names(closed) if len(closed) <= 4 else f"{len(closed)} apps"
        if closed and left:
            reply = p.line("close_stuck", done=listing, left=join_names(left), address=False)
        elif left:
            reply = p.line("close_stuck_all", left=join_names(left), address=False)
        else:
            reply = p.line("close_done", apps=listing, address=False)
        return reply, {"closed": closed, "left": left}

    def _answer_confirm(self, text: str, follow_up: bool) -> bool:
        """A yes or a no to "close these apps?". A whole new command drops the question instead of being swallowed."""
        pending, p = self.pending, self.persona
        t = router.clean(text, follow_up)
        yes = re.fullmatch(r"(?:(?:yes|yeah|yep|yup|sure|ok|okay|alright|please|absolutely|definitely|affirmative)[\s,]*)+"
                           r"(?:do it|go ahead|go on|close (?:them|it|everything)|confirm|proceed)?|"
                           r"do it|go ahead|go on|confirm(?:ed)?|proceed|close (?:them|it|everything)|that'?s right", t)
        no = re.fullmatch(r"(?:no|nope|nah|don'?t|do not|cancel|stop|never ?mind|leave it|not now|wait|negative)\b.*", t)
        if yes:
            self.pending = None
            reply, result = pending["run"]()
            self.say(reply)
            self.last = self.audit.write(heard=text, intent="close_apps", args={"confirmed": True}, tier=2, result=result,
                                         reply=reply, dry_run=self.dry_run)
            return True
        if no:
            self.pending = None
            self._to_hud("briefing", {"type": "dismiss"})
            reply = p.line(pending.get("no_key", "confirm_no"), address=False)
            self.say(reply)
            self.last = self.audit.write(heard=text, intent="close_apps", args={"confirmed": False}, tier=2,
                                         result={"cancelled": True}, reply=reply, dry_run=self.dry_run)
            return True
        if router.route_rules(text, follow_up) is not None:
            self.pending = None
            self._to_hud("briefing", {"type": "dismiss"})
            return self.handle(text, None, follow_up)         # a whole new command, not an answer
        pending["tries"] += 1
        if pending["tries"] >= 2:
            self.pending = None
            self._to_hud("briefing", {"type": "dismiss"})
            self.say(p.line("confirm_no", address=False))
            return False
        self.say(p.line("confirm_unclear", address=False))
        return True

    # ------------------------------------------------------------------ Chrome profiles
    def _show_profiles(self):
        """Print the numbered list of Chrome profiles (and show it on the screen). Only the
        short question is spoken, so you can answer "first", "second one", "number 5"..."""
        rows = [f"  {i}. {p.name}" for i, p in enumerate(self.profile_order, start=1)]
        self.emit("profiles", "\n" + "\n".join(rows))
        self._to_hud("choices", {"title": "Which Chrome profile?", "items": [p.name for p in self.profile_order]})

    def _ask_profile_line(self, retry: bool = False) -> str:
        self._show_profiles()
        return self.persona.line("profile_unknown" if retry else "ask_profile", address=False)

    def _with_profile(self, spoken: str | None, finish):
        """Run finish(profile) once the Chrome profile is known. If it isn't, ask which one.

        Returns (what to say, extra info for the log).
        """
        profiles = self.profiles
        if len(profiles) <= 1:
            return finish(profiles[0] if profiles else None)
        if spoken:
            found = chrome.match(spoken, profiles, self.chrome_aliases, self.profile_order)
            if len(found) == 1:
                return finish(found[0])
        else:
            default = str(self.chrome_cfg.get("default_profile", "ask")).strip().lower()
            if default == "last":
                return finish(None)                      # whichever profile Chrome used last
            if default not in ("ask", ""):
                found = chrome.match(default, profiles, self.chrome_aliases, self.profile_order)
                if len(found) == 1:
                    return finish(found[0])
        self.pending = {"kind": "profile", "finish": finish, "tries": 0}
        return self._ask_profile_line(retry=bool(spoken)), {"asked": "profile"}

    # ------------------------------------------------------------------ journeys
    def _show_trip(self, trip: dict):
        rows = [f"  {trip['origin']} -> {trip['destination']}   about {trip['km']} km in a straight line",
                f"    Car      {travel.hours_phrase(trip['car'])}"]
        if trip.get("flight"):
            rows.append(f"    Plane    {travel.hours_phrase(trip['flight'])}  (in the air)")
        rows += [f"    Bike     {travel.hours_phrase(trip['bike'])}", f"    On foot  {travel.hours_phrase(trip['walk'])}"]
        self.emit("travel", "\n" + "\n".join(rows) + "\n  (rough estimates; the map shows real routes)")
        self._to_hud("travel", {k: trip.get(k) for k in ("origin", "destination", "km", "car", "flight", "bike", "walk")})

    def _save_home(self, city: str):
        """Remember your home city (private file, never committed) as the start of "from here" trips."""
        self.home_city = self.briefings.home_city = city
        try:
            (CONFIG / "local_home.yaml").write_text(f'# PRIVATE: your home city. Never committed to git.\ncity: "{city}"\n',
                                                    encoding="utf-8")
        except OSError:
            pass

    def _site_profile_hint(self, sites) -> str | None:
        """A website that always opens in one profile (site_profiles in local_chrome.yaml): its name."""
        mapping = {web.norm(k): str(v) for k, v in (self.chrome_cfg.get("site_profiles") or {}).items()}
        wanted = set()
        for site in sites:
            hit = [v for k, v in mapping.items() if k and k in web.norm(site.name)]
            if not hit:
                return None                              # some site has no fixed profile: ask as usual
            wanted.add(hit[0])
        return wanted.pop() if len(wanted) == 1 else None

    def _travel(self, cmd: Command):
        """Say rough travel times aloud, and open directions in Google Maps (in the profile you choose)."""
        args, p = cmd.args, self.persona
        dest = args["destination"]
        origin = args.get("origin") or self.home_city or None
        mode = args.get("mode")
        wants_times = args.get("times", True)
        if not origin and wants_times:
            # "How long to Mumbai?" needs a starting point. Ask once; the answer completes the trip.
            self.pending = {"kind": "origin", "cmd": cmd, "tries": 0}
            return p.line("ask_origin", address=False), {"destination": dest, "asked": "origin"}
        trip = travel.trip(origin, dest, lookup=self.geocode) if origin else None
        url = travel.flights_url(origin, dest) if mode == "flight" else travel.maps_url(origin, dest, mode)
        if trip:
            # The times are SAID right away, before any profile question, and shown on screen.
            self._show_trip(trip)
            self.say(p.line("travel_distance", dest=trip["destination"], origin=trip["origin"],
                            km=trip["km"], modes=travel.describe(trip)))
        elif origin and wants_times:
            self.say(p.line("travel_no_estimate", dest=dest.title(), address=False))

        def finish(profile):
            chrome.open_url(url, profile.dir if profile else None, self.dry_run)
            reply = p.line("travel_open", dest=trip["destination"] if trip else dest.title())
            return reply, {"url": url, "profile": profile.name if profile else None, "trip": trip}

        reply, extra = self._with_profile(args.get("profile"), finish)
        return reply, {"destination": dest, **(extra or {})}

    def _answer_origin(self, text: str, follow_up: bool, audio=None) -> bool:
        """You were asked where a trip starts."""
        pending, p = self.pending, self.persona
        cmd = router.route_rules(text, follow_up)
        if cmd is not None and cmd.intent in ("cancel", "sleep", "quit", "farewell"):
            self.pending = None
            if cmd.intent == "sleep":
                self._enter_standby()
            self.say(p.line("cancel", address=False))
            return cmd.intent == "cancel"
        if cmd is not None:                              # a whole new command: drop the question
            self.pending = None
            return self.handle(text, audio, follow_up)
        place = re.sub(r"^(?:from|in|at|i(?:'m| am) (?:in|at|from)|starting (?:from|in)|it'?s|my home is|home is)\s+",
                       "", router.clean(text, follow_up)).strip()
        if not place or router.is_noise(text):
            pending["tries"] += 1
            if pending["tries"] >= 2:
                self.pending = None
                self.say(p.line("cancel", address=False))
                return False
            self.say(p.line("ask_origin", address=False))
            return True
        self.pending = None
        command = Command("travel", {**pending["cmd"].args, "origin": place}, tier=1)
        reply, keep, result, _ = self._execute(command, text)
        self.last = self.audit.write(heard=text, intent="travel", args=command.args, result=result, reply=reply,
                                     dry_run=self.dry_run)
        if not self.home_city and not self.pending:
            self.say(p.line("home_hint", city=place.title(), address=False))
        return keep

    def _profile_choice(self, cleaned: str) -> list:
        """What the words mean as a profile choice: [profile], [None] for "any", or [] / several."""
        if re.fullmatch(r"(?:just )?(?:(?:take|pick|choose|use|open|go)(?: with)?(?: in)? )?(?:the )?"
                        r"(?:default|last(?: used| one)?|whichever|any(?: ?one)?|either|doesn'?t matter|"
                        r"i don'?t care|the same|same one|one)(?: of them| one| profile)?", cleaned):
            return [None]                                # "any": whichever profile Chrome used last
        return chrome.match(cleaned, self.profiles, self.chrome_aliases, self.profile_order)

    def _answer_pending(self, text: str, follow_up: bool, audio=None) -> bool:
        """JARVIS asked something and is waiting. Two kinds of question: which Chrome profile,
        and what to search for. A complete new command is never swallowed as an answer."""
        pending = self.pending
        if pending.get("kind") == "confirm":
            return self._answer_confirm(text, follow_up)
        if pending.get("kind") == "explain":
            return self._answer_explain(text, follow_up)
        if str(pending.get("kind", "")).startswith("wa_"):
            return self._answer_wa(text, follow_up)
        if str(pending.get("kind", "")).startswith("mail_"):
            return self._answer_mail(text, follow_up)
        if _MEANS_STOP.search(text) and is_stop(text):    # "stop", "that's enough", "never mind" while he waits for a profile or a place
            self.pending = None
            self.say(self.persona.line("cancel", address=False))
            return True
        if pending.get("kind") == "origin":
            return self._answer_origin(text, follow_up, audio)
        if pending.get("kind") != "query":
            return self._answer_profile_pending(text, follow_up, audio)
        p = self.persona
        cmd = router.route_rules(text, follow_up)
        if cmd is not None and cmd.intent in ("cancel", "sleep", "quit", "farewell"):
            self.pending = None
            if cmd.intent == "sleep":
                self._enter_standby()
            self.say(p.line("cancel", address=False))
            return cmd.intent == "cancel"
        if cmd is not None:                              # a whole new command: drop the question
            self.pending = None
            return self.handle(text, audio, follow_up)
        query = re.sub(r"^(?:search |look up |find |for |about )+", "", router.clean(text, follow_up)).strip()
        if not query or router.is_noise(text):
            pending["tries"] += 1
            if pending["tries"] >= 2:
                self.pending = None
                self.say(p.line("cancel", address=False))
                return False
            self.say(p.line("search_what_site", site=web.site_name(pending["site"]), address=False))
            return True
        self.pending = None
        args = {"site": pending["site"], "query": query}
        if pending.get("profile"):
            args["profile"] = pending["profile"]
        command = Command("web_search", args, tier=1)
        reply, keep, result, _ = self._execute(command, text)
        self.last = self.audit.write(heard=text, intent="web_search", args=args, result=result, reply=reply,
                                     dry_run=self.dry_run)
        return keep

    def _answer_profile_pending(self, text: str, follow_up: bool, audio=None) -> bool:
        """You were asked which profile to use: understand the answer."""
        pending = self.pending
        p = self.persona
        cleaned = router.clean(text, follow_up)
        cmd = router.route_rules(text, follow_up)
        if cmd is not None and cmd.intent in ("cancel", "sleep", "quit", "farewell"):
            self.pending = None
            if cmd.intent == "sleep":
                self._enter_standby()
            self.say(p.line("cancel", address=False))
            return cmd.intent not in ("quit", "farewell", "sleep")
        found = self._profile_choice(cleaned)
        if len(found) != 1 and audio is not None:        # not understood: ask the careful speech model
            self.voice.chime("thinking")
            careful = self.stt.careful(audio)
            if careful and careful != text:
                self.emit("heard", f"{careful}   (second opinion)")
                found = self._profile_choice(router.clean(careful, follow_up))
        if len(found) == 1:
            self.pending = None
            profile = found[0]
            reply, extra = pending["finish"](profile)
            self.say(reply)
            self.last = self.audit.write(heard=text, intent="profile_choice", result=extra or {}, reply=reply,
                                         dry_run=self.dry_run)
            return True
        if len(found) != 1 and cmd is not None:          # a whole new command, not an answer: drop the question
            self.pending = None
            return self.handle(text, audio, follow_up)
        pending["tries"] += 1
        if pending["tries"] >= 2:                        # twice unclear: give up politely
            self.pending = None
            self.say(p.line("cancel", address=False))
            return False
        if found:                                        # more than one matched: ask for the number
            self._show_profiles()
            self.say(p.line("profile_several", address=False))
        else:
            self.say(self._ask_profile_line(retry=True))
        return True

    def _show_brain(self, why: str = ""):
        """One clear terminal line saying which brain is working: ONLINE (DeepSeek, the question left this laptop) or LOCAL."""
        if self.quiet:
            return
        if why or self.brain.last_source != "online":
            reason = why or self.brain.cloud.last_reason
            print(f"[brain] LOCAL  (qwen, on this laptop){' - ' + reason if reason else ''}", flush=True)
        else:
            print("[brain] ONLINE (DeepSeek) - only this plain question was sent, nothing personal", flush=True)

    def _chat(self, text: str) -> tuple[str, str | None]:
        """Conversation: the language model writes, the voice speaks sentence by sentence.

        Returns (what was said, skill). 'skill' is set instead when the model recognised
        that you were really asking for a skill, e.g. "time"; nothing has been said yet then.
        """
        name = self.persona.maybe_name()                 # usually None: most replies carry no name
        chat_started = time.perf_counter()
        self._chat_first = None                          # seconds until the first sentence was written (for [timing])
        if not self.brain.is_loaded():
            self.say(self.persona.line("thinking", address=False))   # covers the seconds the model needs to load
        spoken: list[str] = []
        offline, skill = [], []

        def sentences():
            # This runs in the voice's background thread, so problems are noted here
            # and dealt with below rather than raised.
            try:
                for sentence in self.brain.chat(text, name, now=self._now_note() if _TIME_TALK.search(text) else ""):
                    if self._chat_first is None:
                        self._chat_first = time.perf_counter() - chat_started
                        if not self.quiet:                       # which brain is answering (terminal only)
                            self._show_brain()
                    self.emit("jarvis", sentence)
                    spoken.append(sentence)
                    yield sentence
            except SkillRequested as request:
                skill.append(request.intent)
            except BrainOffline as exc:
                offline.append(str(exc))

        with self._barge_in():
            self.voice.say_stream(sentences(), use_cache=False)
        self.recent_said.extend(spoken)
        if skill and not spoken:
            return "", skill[0]
        if offline and not spoken:
            line = self.persona.line("llm_offline")
            self.say(line)
            return line, None
        return " ".join(spoken), None

    # ------------------------------------------------------------------ the voice loop
    def run(self):
        """Listen for the wake word forever (or until the test audio runs out)."""
        if self.wake is None:
            self.start_audio()
        listen = self.cfg.listen
        watcher = None
        if bool(getattr(listen, "space_to_sleep", True)) and getattr(self.source, "live", False):
            from .standby import SpaceWatcher

            watcher = SpaceWatcher(self._space_pressed, lambda: self._awake and not self.standby)
            watcher.start()
        cancel = self._sleep_now.is_set
        with self.source:
            self.emit("sleeping", 'say "Hey Jarvis"')
            while self.running:
                frame = self.source.read()
                if frame is None:
                    if self.source.finished:
                        break
                    continue
                hit = self.wake.process(frame)
                if not hit:
                    continue
                if self.standby:
                    self.emit("wake", "out of standby")
                self._leave_standby()
                text = ""
                by_name = hit == "spoken"            # woken by plain "Jarvis" / "J" / "Hey J"
                if by_name:
                    # The whole sentence is already recorded (that is how the name was spotted).
                    self.emit("wake", f"heard your {'short name' if self.wake.spoken_kind == 'weak' else 'name'}")
                    audio = self.wake.spoken_audio
                    self.vad_gain = gain_for(audio)
                    rec = Recording(audio, len(audio) / 16000)
                    if not self._her_voice(rec):                    # someone else said "Jarvis": not for me
                        self._after_speaking()
                        continue
                    if self.wake.spoken_rest:                       # "Jarvis, open Spotify": a command came with it
                        better = router.spoken_wake(self._transcribe(audio), self.wake.short_names)
                        text = better[1] if better and better[1] else self.wake.spoken_rest
                else:
                    self.emit("wake", f"{hit}, score {self.wake.last_score:.2f}")
                    # Keep recording from the wake word onward: "Hey Jarvis, open Spotify" in one go.
                    wake_audio = self.wake.recent(1.5)
                    self.vad_gain = gain_for(wake_audio)
                    rec = record_command(self.source, self.vad, listen, start_timeout_s=0,
                                         pre_audio=wake_audio, gain=self.vad_gain, cancel=cancel)
                    if rec is not None and rec.speech_s >= 0.32 and not self._her_voice(rec):
                        self._after_speaking()
                        self.emit("sleeping", "not your voice")
                        continue
                    if rec is not None and rec.speech_s >= 0.32:    # you kept talking after the wake word
                        text = router.strip_heard_wake(self._transcribe(rec.audio))
                        words = router.clean(text).split()
                        if len(words) <= 3 and router.route_rules(text) is None:
                            text = ""                               # that was only the wake word, misheard
                self.wake.gain = max(self.vad_gain, 1.0)            # the name check now knows how loud you are
                if not text:
                    # Only the wake word so far: answer, then listen for the command.
                    self.say(self.persona.line("wake_ack"))
                    self._after_speaking()
                    self.emit("listening")
                    rec = record_command(self.source, self.vad, listen, gain=self.vad_gain,
                                         start_timeout_s=listen.start_timeout_s, cancel=cancel)
                    text = self._transcribe(rec.audio) if rec else ""
                    rec, text = self._extend_if_unfinished(rec, text)
                    if rec is not None and not self._her_voice(rec):
                        self._after_speaking()
                        self.emit("sleeping", "not your voice")
                        continue
                    if rec is None or router.is_noise(text) or cancel():
                        self._after_speaking()
                        self.emit("standby" if self.standby else "sleeping", "not listening" if self.standby else "heard nothing")
                        continue
                    self.vad_gain = gain_for(rec.audio)

                self.emit("heard", f"{text}   (understood in {self.stt_seconds:.1f}s)")
                keep = self.handle(text, rec.audio, follow_up=by_name and bool(self.wake.spoken_rest))

                # Follow-up window: keep talking without the wake word.
                while keep and self.running and listen.follow_up_s > 0 and not cancel():
                    self._after_speaking()
                    self.emit("listening", f"follow-up window ({listen.follow_up_s}s)")
                    rec = record_command(self.source, self.vad, listen, gain=self.vad_gain,
                                         start_timeout_s=listen.follow_up_s, cancel=cancel)
                    if rec is None or cancel():
                        break
                    if not self._her_voice(rec):                    # background talk in the follow-up window: ignore it
                        ignored = getattr(self, "_ignored_in_row", 0) + 1
                        self._ignored_in_row = ignored
                        if ignored >= 3:                            # (a room full of other voices: stop the window)
                            self._ignored_in_row = 0
                            break
                        continue
                    self._ignored_in_row = 0
                    text = self._transcribe(rec.audio)
                    rec, text = self._extend_if_unfinished(rec, text)
                    if router.is_noise(text):
                        break
                    self.vad_gain = gain_for(rec.audio)
                    self.emit("heard", f"{text}   (understood in {self.stt_seconds:.1f}s)")
                    if self.pending is None and router.is_wake_like(text):
                        # You said "Hey Jarvis" again (heard as, say, "Hey, Joe is"): just answer.
                        self.say(self.persona.line("wake_ack"))
                        continue
                    keep = self.handle(text, rec.audio, follow_up=True)

                self._after_speaking()
                if self.running:
                    if self.standby:
                        self.emit("standby", 'not listening. Say "Hey Jarvis" to wake me')
                    else:
                        self.emit("sleeping", 'say "Hey Jarvis"')
        if watcher is not None:
            watcher.stop()
        self.emit("stopped")
