"""The language model (runs locally through Ollama). Used for three things:

  1. route(): working out an oddly-worded command the rules didn't recognise
  2. chat():  conversation, in JARVIS's personality
  3. meaning: while chatting, the model can answer with a TAG instead of words when it
     realises you are really asking for a skill, however you phrased it:
         "what's the clock showing?"  -> [TIME]      "how much juice is left?" -> [BATTERY]
         "I'm heading to bed"         -> [BYE]       "what's today?"           -> [DATE]
     The engine then runs the real skill, so the answer is still computed by code.

It is slow on this laptop (about 12 words a second), so everything that can be done
by rules is done by rules. It never supplies facts or numbers for skills.
"""
import json
import os
import re
import shutil
import subprocess
import time
import urllib.request

from .cloud import CloudBrain, privacy_check
from collections import deque
from pathlib import Path

from .persona import clean_for_speech

_ROUTE_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string",
                   "enum": ["open_apps", "time", "date", "battery", "farewell", "other_action", "chat"]},
        "apps": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["intent", "apps"],
}
_ROUTE_PROMPT = (
    "Classify a spoken command and answer with JSON only. intent: "
    "open_apps (apps = names of the apps or websites to open); "
    "time (the current time, what the clock says or shows); "
    "date (today's date, day, month or year); "
    "battery (charge or power left, charging or not); "
    "farewell (goodbye, goodnight, leaving, done for the day); "
    "other_action (any other request to DO something: search, news, weather, settings, closing apps, messages); "
    "chat (conversation or a general question). "
    "apps is an empty list unless intent is open_apps."
)

# The "say it another way" net. When no rule understands a sentence, the model rewrites it as ONE of the exact commands the
# rules know (or "none"). The rules then run it, so the model never decides facts or actions on its own.
_REWRITE_SCHEMA = {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}
_REWRITE_PROMPT = (
    "You turn a spoken sentence into one exact command for a laptop assistant, or the word none. Answer with JSON only: "
    '{"command": "..."}. The commands (replace <app> with the app name, <folder> with the folder name, <number> with a number):\n'
    "show your screen | what's open | which window is in front | which video is playing | close <app> | close <app> and <app> | "
    "close everything | close this window | open the <folder> folder | check my storage | check my memory | check my cpu | "
    "how is my laptop doing | is my internet on | which wifi am i connected to | is my energy saver on | is my hotspot on | "
    "is night light on | is airplane mode on | is bluetooth on | turn bluetooth on | turn bluetooth off | volume up | volume down | "
    "mute | unmute | what's my volume | set the volume to <number> | lock my laptop | continue | what time is it | what's the weather | "
    "what's the news | how is the stock market doing | what's the date | what's my battery | goodbye\n"
    'Examples: "now close claude" -> close claude. "get rid of the calculator" -> close calculator. "i cannot hear you" -> volume up. '
    '"where are you" -> show your screen. "shut the bluetooth off" -> turn bluetooth off. "show me what i have running" -> what is open. '
    '"secure my machine" -> lock my laptop. "is my wifi connected" -> which wifi am i connected to. "tell me a joke" -> none. '
    '"what is the capital of france" -> none. "open spotify" -> none. Use none for conversation, questions about the world, '
    "opening apps or websites, searches, and anything not in the list."
)

_DESCRIBE_SCHEMA = {"type": "object", "properties": {"summary": {"type": "string"}, "topic": {"type": "string"}},
                    "required": ["summary", "topic"]}
_DESCRIBE_BASE = (
    "You tell a person what they are looking at on their screen, from text read off it by a text reader (it can contain small "
    "mistakes, menu words and timestamps: ignore those). Answer with JSON only: {\"summary\": ..., \"topic\": ...}. summary: speak "
    "to the person (\"You are...\", \"It says...\"), say WHAT it is and what it is ABOUT, in at most two short sentences, under 30 "
    "words, for reading aloud. Interpret, do not read it out: never recite menu items, buttons, timestamps or long quotes. "
    "topic: if the screen is about a concept, subject or article the person might want explained, name it in at most six words; "
    "otherwise an empty string. "
)
_DESCRIBE_KINDS = {
    "chat": "This is a chat window. Lines are labelled 'them:' (received) or 'you:' (sent by the person). Say who the chat is with "
            "(or the group's name), what they are talking about, and whether anything seems to be waiting for the person's reply. "
            "Mention photos, files or stickers if the text mentions them. topic must be an empty string.",
    "search": "This is a Google search for: {title}. Say what was searched for and what the top answer says. topic: the thing searched "
              "for, if it is a concept or a question; otherwise empty.",
    "video": "This is a YouTube page for a video titled: {title}. Say what it is about. topic: the video's subject if it is a concept; "
             "otherwise empty.",
    "web": "This is a web page titled: {title}. Say what the page is about. topic: its main subject if that is a concept or the subject "
           "of an article; otherwise empty.",
    "other": "This is a window titled: {title}. Say what it appears to be and what it is about.",
}
_EXPLAIN_SCHEMA = {"type": "object", "properties": {
    "definition": {"type": "string"}, "steps": {"type": "array", "items": {"type": "string"}},
    "example": {"type": "string"}, "takeaway": {"type": "string"}}, "required": ["definition", "steps", "example", "takeaway"]}
_EXPLAIN_PROMPT = (
    "Explain the topic the way a good tutor would to a curious student. Answer with JSON only. definition: one or two plain sentences. "
    "steps: three or four short steps or key ideas, each under 18 words. example: one tiny worked example in plain text, at most five "
    "short lines (a small grid of numbers is fine); an empty string if none helps. takeaway: one sentence on why it matters. "
    "No markdown, no LaTeX: write formulas in words or simple symbols. Only say what you are sure of."
)

_SUMMARY_PROMPT = (
    "The user's message is text read off their screen by a text reader. It may contain stray menu words and small "
    "mistakes; ignore those. Say what it is about in at most two short sentences, under 40 words in total, plainly, "
    "for reading aloud. No lists, no markdown, no quotation of long passages. Say only what the text says."
)

# Tags the model may answer with during chat, and the skill each one stands for.
TAGS = {"TIME": "time", "DATE": "date", "BATTERY": "battery", "BYE": "farewell"}
_TAG = re.compile(r"^\W*\[?\s*(TIME|DATE|BATTERY|BYE)\s*\]", re.IGNORECASE)
_TAG_RULES = (
    "Special rule. If the user is really asking for one of these, however it is worded, "
    "answer with ONLY the tag and nothing else:\n"
    "[TIME] the current time, or what the clock says\n"
    "[DATE] today's date, day, month or year\n"
    "[BATTERY] how much battery or charge is left, or whether it is charging\n"
    "[BYE] saying goodbye or goodnight, or that they are leaving or going to sleep\n"
    "Use a tag only when the user wants that information or is leaving right now. "
    "A sentence that merely mentions time, dates or batteries gets a normal reply."
)
_NOW_RULE = (
    "Each user message may begin with a note like [Now: Friday 13 November 2026, 9:05 PM. "
    "]. It is the real, current date and time. "
    "Rely on it for the date, day or time and never guess them, but never bring them up unless asked. "
    "Never mention the note itself. "
    "For facts about the world that you are not certain of, say you would need to look "
    "it up rather than guessing."
)
_TAG_EXAMPLES = [
    ("What does the clock say?", "[TIME]"),
    ("How much juice have I got left?", "[BATTERY]"),
    ("Right, I'm heading to bed.", "[BYE]"),
    ("Time flies, doesn't it?", "It does. Usually faster when one is enjoying oneself."),
]

# A sentence counts as finished only once something follows it, so "J." in the middle
# of "J.A.R.V.I.S." or "3." in "3.14" is not mistaken for an ending while text streams in.
_SENTENCE = re.compile(r"(.+?[.!?][\"')\]]?)\s+", re.DOTALL)
_ENDS_CLEANLY = re.compile(r"[.!?][\"')\]]?$")

_NO_NAME = "Do not address the user by any name or nickname in this reply."
_WITH_NAME = 'In this reply you may address the user once as "{name}", where it sounds natural.'


class BrainOffline(Exception):
    """Ollama isn't running or the model is missing."""


def ollama_running(timeout: float = 1.5) -> bool:
    """Is the Ollama server answering? (It is the program that runs the language model.)"""
    try:
        urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=timeout).read()
        return True
    except OSError:
        return False


def _start_ollama() -> bool:
    """Start the Ollama server in the background, with no window."""
    exe = shutil.which("ollama") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe")
    if not Path(exe).exists() and not shutil.which("ollama"):
        return False
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    try:
        subprocess.Popen([exe, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=flags)
        return True
    except OSError:
        return False


def ensure_ollama(wait_s: float = 15.0, running=ollama_running, start=_start_ollama, sleep=time.sleep) -> bool:
    """Make sure the language model's server is up, starting it if needed (found offline in
    C's third live test: it was set to start with Windows but was not running).
    Returns True once it answers, False if it could not be started in time."""
    if running():
        return True
    if not start():
        return False
    waited = 0.0
    while waited < wait_s:
        sleep(0.5)
        waited += 0.5
        if running():
            return True
    return False


class SkillRequested(Exception):
    """The model answered with a tag: the engine should run that skill instead of chatting."""

    def __init__(self, intent: str):
        super().__init__(intent)
        self.intent = intent


def sentences_from(chunks, limit: int = 2):
    """Turn the model's stream of text pieces into whole sentences, at most `limit`.

    Raises SkillRequested if the reply starts with a tag such as [TIME].
    Returns (via StopIteration, i.e. the generator's return value) nothing; callers
    just iterate.
    """
    spoken = 0
    buffer = ""
    checked_for_tag = False
    for piece in chunks:
        buffer += piece
        if not checked_for_tag:
            head = buffer.lstrip()
            if head.startswith("[") and "]" not in head and len(head) < 14:
                continue                              # "[TI" so far: wait for the rest of the tag
            m = _TAG.match(head)
            if m:
                raise SkillRequested(TAGS[m.group(1).upper()])
            if len(head) >= 3:
                checked_for_tag = True
        while spoken < limit and (m := _SENTENCE.match(buffer)):
            sentence = clean_for_speech(m.group(1))
            buffer = buffer[m.end():]
            if re.search(r"[A-Za-z0-9]", sentence):
                spoken += 1
                yield sentence
        if spoken >= limit:                           # enough said: stop the model early
            return
    m = _TAG.match(buffer.lstrip())
    if m and not spoken:
        raise SkillRequested(TAGS[m.group(1).upper()])
    # What is left when the model stops: a finished last sentence is spoken; a sentence
    # cut off by the length limit is spoken only if it is all we have.
    leftover = clean_for_speech(buffer)
    if leftover and spoken < limit and (_ENDS_CLEANLY.search(leftover) or not spoken):
        yield leftover


_CLOUD_RULE = ("The request comes from speech recognition, so a word may be capitalised oddly or slightly misheard. NEVER ask a "
               "clarifying question and never ask for context: pick the most common meaning and answer it directly, in the same "
               "one or two short spoken sentences. You cannot DO anything from this conversation (open apps, send messages, change "
               "settings): never say you are opening, sending or doing something. If asked to, say in a few words to ask JARVIS "
               "directly, for example 'say: open Visual Studio Code'.")


_FACTS_RULE = (
    "Today's date is {today}. Your own knowledge may be out of date. For anything recent, dated or specific (events, numbers, prices, "
    "product names, upcoming dates) use ONLY the facts supplied under 'Facts' in the request; if there are none, stay general and "
    "NEVER state a specific recent date or event. Never present a date before today as upcoming. Do not invent anything. This is "
    "sent in the sender's own name: share the information itself, and NEVER invent personal anecdotes, conversations, articles "
    "'a friend sent', meetings, feelings or experiences of the sender.")


def _topic_system(chat: bool, depth: str, today: str) -> str:
    """The instructions for writing a message from a general subject. depth 'long' = she asked for plenty of information."""
    if chat:
        size = "five to eight sentences (150 to 220 words)" if depth == "long" else "four to five sentences (70 to 110 words)"
        what = ("You write a WhatsApp message for the user to send to a friend or colleague. " + size + ", friendly, clear and natural, "
                "informative and specific: real substance, a concrete example, one thought-provoking point at the end. Plain text only: "
                "no greeting line, no sign-off, no subject, no markdown, no bullet points, no emojis. Reply with the message only. ")
    else:
        size = ("Be thorough and comprehensive: cover the subject in depth, as many paragraphs as it needs"
                if depth == "long" else "Cover the subject properly and completely, as many paragraphs as it needs")
        what = ("You write the body of a formal email for a busy professional. " + size + " (there is no word limit, but never pad "
                "or repeat yourself). Plain, formal sentences, informative and specific, with concrete points and examples. No markdown, "
                "no bullet points, no greeting and no sign-off (those are added later). Begin with one line 'Subject: ' and a subject "
                "of at most ten words, then a blank line, then the body. ")
    return what + _FACTS_RULE.format(today=today)


_MAIL_TEXT_SYSTEM = (
    "You write a complete, properly formal email from the sender's own notes (they are dictated, so they may be informal or out of "
    "order). Include EVERY point, reason, date, duration, number and request they gave, accurately, and nothing they did not give: "
    "never invent dates, names, reasons, promises or details. Structure it the way a professional would: the purpose first, then the "
    "details and reasons, then any practical arrangements the notes mention, then a courteous closing line (for example thanking the "
    "reader for their consideration). Formal, polite, clear language. Length follows the content: as long as needed to cover every "
    "point well, with no word limit and no padding. Words in square brackets such as [PERSON_1] or [EMAIL_1] stand for real names and "
    "addresses: keep them exactly as written. No markdown, no greeting and no sign-off (those are added later). Today's date is "
    "{today}. Begin with one line 'Subject: ' and a clear subject of at most ten words, then a blank line, then the body.")
_MAIL_REVISE_SYSTEM = (
    "You are editing a formal email you drafted for the sender. You are given their original request, every change they already "
    "asked for (in order), and the current email. Apply the NEW change exactly. Keep every earlier point and every earlier change "
    "unless the new change says otherwise; do not drop facts, do not invent facts, dates or details. Words in square brackets such "
    "as [PERSON_1] stand for real names: keep them exactly. Keep the formal tone. Length: when the change asks for a shorter or longer email, you MUST meet the word target it gives "
    "(count the words); otherwise keep about the same length. If the change affects the "
    "subject, write a better subject. Reply with one line 'Subject: ...', a blank line, then the full new body: plain paragraphs, "
    "no markdown, no greeting, no sign-off.")


_CHAT_REVISE_SYSTEM = (
    "You edit a WhatsApp message. Apply exactly the change asked, keep the rest, keep it friendly and short. Invent no facts. "
    "Reply with the full new message only: plain text on one paragraph, no quotes, no greeting line, no sign-off.")
_BREVITY = re.compile(r"Everything you say is read aloud.*?no URLs\.", re.S)
_CLOUD_LENGTH = ("Everything you say is read aloud, so write plain spoken sentences: no lists, no markdown, no emojis, no URLs. "
                 "For a simple factual question answer in one or two sentences. When asked to explain, elaborate, or why/how something "
                 "works, give a real explanation of four to six sentences (80 to 110 words): the core idea first, then how or why it "
                 "works, then one concrete example or analogy. Stay accurate; plain words, not jargon.")


def _cloud_system(persona_prompt: str) -> str:
    """The persona (calm, British wit) for the online brain, but with room to explain properly instead of one short sentence."""
    base = _BREVITY.sub(lambda m: _CLOUD_LENGTH, persona_prompt.replace("{address_rule}", _NO_NAME))
    return base + "\n" + _NOW_RULE + "\n" + _CLOUD_RULE


class Brain:
    def __init__(self, cfg, persona):
        """cfg = the 'llm' section of settings.yaml."""
        self.cfg = cfg
        self.persona = persona
        self.history: deque = deque(maxlen=6)    # the last 3 exchanges, for context
        self._server_ok = False
        self.warm = False                         # True once warm_up() has loaded the model and read its prompts
        self.cloud = CloudBrain(getattr(cfg, "cloud", None))   # the online brain for plain chat (see cloud.py); off without a key
        self.cloud_history: deque = deque(maxlen=6)           # earlier chat turns that passed the privacy check
        self.last_source = "local"                            # which brain wrote the last chat reply: local or online
        self.last_stats: dict = {}                # how the last chat reply went: first_token (s), tokens, gen_s (for the [timing] line)

    def ensure_server(self) -> bool:
        """Start Ollama if it isn't running (waits a few seconds the first time it has to)."""
        if not self._server_ok:
            self._server_ok = ensure_ollama()
        return self._server_ok

    def is_loaded(self) -> bool:
        """Is the model already in memory? (If not, the first answer takes a few extra seconds.)"""
        try:
            import ollama

            return any(m.model == self.cfg.model for m in ollama.ps().models)
        except Exception:
            return False

    def route(self, text: str) -> dict:
        """Ask the model which action a sentence means. Returns {'intent': ..., 'apps': [...]}."""
        try:
            import ollama

            self.ensure_server()
            reply = ollama.chat(
                model=self.cfg.model,
                messages=[{"role": "system", "content": _ROUTE_PROMPT}, {"role": "user", "content": text}],
                format=_ROUTE_SCHEMA,
                options={"temperature": 0, "num_ctx": 2048, "num_predict": 60},
                keep_alive=self.cfg.keep_alive,
            )
            return json.loads(reply["message"]["content"])
        except (ValueError, KeyError):
            return {"intent": "chat", "apps": []}
        except Exception as exc:
            self._server_ok = False                  # check again (and restart) next time
            raise BrainOffline(str(exc)) from exc

    def warm_up(self):
        """Load the model and read each of its fixed prompts once, in the background at start-up, so the first real reply
        does not pay the 15 to 20 seconds that a cold start costs (loading the model, then reading the prompt)."""
        try:
            import ollama

            self.ensure_server()
            system = self.persona.system_prompt.replace("{address_rule}", _NO_NAME) + "\n" + _NOW_RULE
            messages = [{"role": "system", "content": system}]
            for example in self.persona.examples:
                messages.append({"role": "user", "content": example["user"]})
                messages.append({"role": "assistant", "content": example["jarvis"]})
            messages.append({"role": "user", "content": "Hello."})
            ollama.chat(model=self.cfg.model, messages=messages, options={"temperature": 0, "num_ctx": 2048, "num_predict": 1},
                        keep_alive=self.cfg.keep_alive)
            self.rewrite("warm up")
            self.warm = True
        except Exception:
            self.warm = False

    def summarise(self, text: str) -> str:
        """Two short sentences on what a piece of screen text is about, for reading aloud. "" if the model has nothing."""
        try:
            import ollama

            self.ensure_server()
            reply = ollama.chat(
                model=self.cfg.model,
                messages=[{"role": "system", "content": _SUMMARY_PROMPT}, {"role": "user", "content": text[:1200]}],
                options={"temperature": 0.2, "num_ctx": 2048, "num_predict": 60},
                keep_alive=self.cfg.keep_alive,
            )
            said = clean_for_speech(str(reply["message"]["content"]).strip())
            sentences = [s for s in re.split(r"(?<=[.!?])\s+", said) if s.strip()]
            whole = [s for s in sentences if s.rstrip().endswith((".", "!", "?"))]      # (a cut-off last sentence is dropped)
            return " ".join((whole or sentences)[:2])
        except (ValueError, KeyError, AttributeError):
            return ""
        except Exception as exc:
            self._server_ok = False
            raise BrainOffline(str(exc)) from exc

    def describe(self, kind: str, title: str, text: str) -> dict:
        """What the screen is about, as {'summary': two short sentences, 'topic': something to offer to explain or ''}.
        The text came off the person's screen, so this only ever runs on the local model."""
        try:
            import ollama

            self.ensure_server()
            system = _DESCRIBE_BASE + _DESCRIBE_KINDS.get(kind, _DESCRIBE_KINDS["other"]).replace("{title}", title or "unknown")
            reply = ollama.chat(
                model=self.cfg.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": text[:900]}],
                format=_DESCRIBE_SCHEMA,
                options={"temperature": 0.2, "num_ctx": 2048, "num_predict": 80},
                keep_alive=self.cfg.keep_alive,
            )
            data = json.loads(reply["message"]["content"])
        except (ValueError, KeyError, AttributeError):
            return {"summary": "", "topic": ""}
        except Exception as exc:
            self._server_ok = False
            raise BrainOffline(str(exc)) from exc
        said = clean_for_speech(str(data.get("summary", "")).strip())
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", said) if s.strip()]
        whole = [s for s in sentences if s.rstrip().endswith((".", "!", "?"))]            # (a cut-off last sentence is dropped)
        topic = re.sub(r"\s+", " ", str(data.get("topic", "")).strip(" .\"'"))
        return {"summary": " ".join((whole or sentences)[:2]), "topic": topic if 0 < len(topic.split()) <= 8 else ""}

    def explain(self, topic: str) -> dict:
        """A tutor-style explanation of a topic: {'definition', 'steps': [...], 'example', 'takeaway'}, or {} if there is none."""
        try:
            import ollama

            self.ensure_server()
            reply = ollama.chat(
                model=self.cfg.model,
                messages=[{"role": "system", "content": _EXPLAIN_PROMPT}, {"role": "user", "content": f"Topic: {topic}"}],
                format=_EXPLAIN_SCHEMA,
                options={"temperature": 0.3, "num_ctx": 2048, "num_predict": 320},
                keep_alive=self.cfg.keep_alive,
            )
            data = json.loads(reply["message"]["content"])
        except (ValueError, KeyError, AttributeError):
            return {}
        except Exception as exc:
            self._server_ok = False
            raise BrainOffline(str(exc)) from exc
        steps = [clean_for_speech(str(s)).strip() for s in (data.get("steps") or []) if str(s).strip()][:5]
        out = {"definition": clean_for_speech(str(data.get("definition", ""))).strip(), "steps": steps,
               "example": str(data.get("example", "")).strip()[:400], "takeaway": clean_for_speech(str(data.get("takeaway", ""))).strip()}
        return out if out["definition"] else {}

    # ---- writing a message (email now; other channels later). The online brain may write only from a bare general topic.
    def _generate(self, system: str, user: str, online: bool, local_tokens: int, online_tokens: int = 420) -> tuple[str, str]:
        """(text, 'online' | 'local'). online=True means the privacy check has already passed for exactly this text."""
        if online and not self.cloud.usable():
            try:
                text = self.cloud.complete([{"role": "system", "content": system}, {"role": "user", "content": user}],
                                           online_tokens, timeout=25)
                if text.strip():
                    return text, "online"
            except Exception as exc:
                self.cloud.failed_at = time.monotonic() or 1e-9
                self.cloud.last_reason = f"online brain failed ({type(exc).__name__}); used the local one"
        try:
            import ollama

            self.ensure_server()
            reply = ollama.chat(model=self.cfg.model, messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                                options={"temperature": 0.5, "num_ctx": 2048, "num_predict": local_tokens}, keep_alive=self.cfg.keep_alive)
            return str(reply["message"]["content"]).strip(), "local"
        except Exception as exc:
            self._server_ok = False
            raise BrainOffline(str(exc)) from exc

    def write_message(self, kind: str, instruction: str, channel: str = "email", depth: str = "normal", names=()) -> dict:
        """{'subject', 'body', 'source', 'cloud_safe'}. kind 'topic': written from a general subject, by the online brain when the
        subject passes the privacy check (only the bare subject is sent: never a name, address or her own words). kind 'text': her own
        words made formal, always on this laptop."""
        from datetime import datetime

        from .compose import clean_body
        from .skills import research

        chat = channel != "email"                          # a chat message (WhatsApp...): friendly, no subject, no greeting
        long = depth == "long"
        if kind == "topic" and not chat and privacy_check(instruction) and self.email_online():
            kind = "text"                                  # "about my leave from 2 to 4 December": her own notes, not a general subject
        if kind == "topic":
            online = not privacy_check(instruction)
            system = _topic_system(chat, depth, datetime.now().strftime("%A %d %B %Y"))
            user = f"Subject to write about: {instruction}"
            if online:                                     # only a bare, general subject: look up background facts and headlines
                try:
                    facts = research.gather(instruction)
                except Exception:
                    facts = ""
                user += f"\n\nFacts (use only these for anything recent or specific):\n{facts}" if facts else \
                    "\n\nFacts: none available, so stay general and do not state any recent dates or events."
        else:
            # Her own words for an EMAIL (a leave request, a reason, an update) go to the online brain when she has allowed it
            # (llm.cloud.email_text), with every name, email address and phone number replaced by a placeholder first.
            online = not chat and self.email_online()
            system = _MAIL_TEXT_SYSTEM.replace("{today}", datetime.now().strftime("%A %d %B %Y"))
            user = f"The sender's notes: {instruction}"
        from .compose import redact, restore

        mapping: dict = {}
        if online and kind == "text":
            user, mapping = redact(user, names)
        local_tokens = ((190 if long else 130) if chat else (480 if long else 360)) if kind == "topic" else 360
        text, source = self._generate(system, user, online, local_tokens=local_tokens,
                                      online_tokens=(420 if long else 260) if chat else 2000)
        text = restore(text, mapping)
        subject, body = clean_body(text)
        if not body:
            body = text.strip()
        if chat:
            return {"subject": "", "body": " ".join(body.split()), "source": source, "cloud_safe": kind == "topic" and online}
        if not subject:
            subject = self.subject_for(body, instruction)
        return {"subject": subject, "body": body, "source": source, "cloud_safe": kind == "topic" and online}

    def subject_for(self, body: str, fallback: str = "") -> str:
        """A short subject line (the local model; the plain topic if it has nothing)."""
        try:
            text, _ = self._generate("Write a short email subject line (at most 8 words, no quotes, no full stop) for this email. Reply "
                                     "with the subject only.", body[:600], online=False, local_tokens=20)
            subject = re.sub(r"^\W*subject\W*[:\-]?\s*", "", text.splitlines()[0] if text.splitlines() else "", flags=re.I).strip(" \"'.")
        except BrainOffline:
            subject = ""
        if not subject or len(subject.split()) > 12:
            words = (fallback or body).split()[:8]
            subject = " ".join(words).strip(" .,").capitalize()
        return subject

    def rewrite_subject(self, subject: str, body: str, how: str = "", names=()) -> str:
        """A new subject line that fits the email ("make it shorter and to the point"): never her words pasted in as the subject."""
        from .compose import redact, restore

        online = self.email_online()
        user = f"Current subject: {subject}\n\nEmail body:\n{body}\n\nWhat the sender wants for the subject: {how or 'a better, clearer one'}"
        mapping: dict = {}
        if online:
            user, mapping = redact(user, names)
        text, _source = self._generate(
            "Write ONE email subject line for this email, following what the sender wants. Specific to what the email is about, at most "
            "ten words (shorter if they asked), no quotes, no 'Subject:', no full stop. Reply with the subject line only.",
            user, online, local_tokens=24, online_tokens=40)
        line = restore((text.strip().splitlines() or [""])[0], mapping)
        return re.sub(r"^\W*subject\W*[:\-]?\s*", "", line, flags=re.I).strip(" \"'.*")[:120]

    def email_online(self) -> bool:
        """Has she allowed her own email content to be written by the online brain (with names and addresses hidden)?"""
        return bool(getattr(self.cloud.cfg, "email_text", True)) if self.cloud.cfg is not None else False

    def revise_message(self, body: str, instruction: str, cloud_safe: bool, channel: str = "email", context: dict | None = None,
                       names=()) -> dict:
        """Change a remembered draft as asked, with the whole history of the draft (her original request, every earlier change, the
        current text), so nothing she already said is lost. WhatsApp: online only while the draft is cloud-safe and the change passes
        the privacy check. Email: online when she has allowed it, with names and addresses replaced by placeholders first."""
        from .compose import clean_body, redact, restore

        chat = channel != "email"
        context = context or {}
        if chat:
            online = bool(cloud_safe) and not privacy_check(instruction)
            user = f"Message:\n{body}\n\nChange to make: {instruction}"
        else:
            online = self.email_online() or (bool(cloud_safe) and not privacy_check(instruction))
            earlier = "\n".join(f"{i}. {c}" for i, c in enumerate(context.get("changes") or [], 1)) or "none"
            user = (f"Original request: {context.get('request') or '(not recorded)'}\n\nChanges already made, in order:\n{earlier}\n\n"
                    f"Current email:\nSubject: {context.get('subject', '')}\n\n{body}\n\nNEW change to make now: {instruction}")
        mapping: dict = {}
        if online and not chat:
            user, mapping = redact(user, names)
        text, source = self._generate(_CHAT_REVISE_SYSTEM if chat else _MAIL_REVISE_SYSTEM, user, online,
                                      local_tokens=110 if chat else 420, online_tokens=200 if chat else 2000)
        text = restore(text, mapping)
        subject, new = clean_body(text)
        if chat:
            new = " ".join(new.split())
        return {"body": new or body, "subject": subject, "source": source, "changed": bool(new) and new != body}

    def rewrite(self, text: str) -> str:
        """Say a sentence the rules did not understand as one of the commands they do know. "" if it is not one."""
        try:
            import ollama

            self.ensure_server()
            reply = ollama.chat(
                model=self.cfg.model,
                messages=[{"role": "system", "content": _REWRITE_PROMPT}, {"role": "user", "content": text}],
                format=_REWRITE_SCHEMA,
                options={"temperature": 0, "num_ctx": 2048, "num_predict": 40},
                keep_alive=self.cfg.keep_alive,
            )
            command = str(json.loads(reply["message"]["content"]).get("command", "")).strip().lower()
        except (ValueError, KeyError, AttributeError):
            return ""
        except Exception as exc:
            self._server_ok = False
            raise BrainOffline(str(exc)) from exc
        return "" if command in ("none", "") or "<" in command else command

    def chat(self, text: str, name: str | None = None, now: str = ""):
        """Yield JARVIS's reply one finished sentence at a time, as the model writes it.

        name=None (most replies) tells the model not to use your name at all.
        now  a note with the real date, time and battery level. It goes in front of your
             message so that anything the model says about them is true, not guessed.
             (Found in testing: without it, the model announced the wrong day of the week.)
        Raises SkillRequested when the model recognises a skill request (see the top of this file).
        """
        # (The tag rules are no longer sent: a 4B model used them unreliably. Odd phrasings
        # are now classified by route() instead. The tag code stays, harmlessly, for later.)
        # The system prompt is IDENTICAL every time, so the model's evaluation of it is kept between replies (reading it afresh
        # costs about 10 seconds on this laptop). The rare "you may use her name" goes in front of the user's message instead.
        system = self.persona.system_prompt.replace("{address_rule}", _NO_NAME) + "\n" + _NOW_RULE
        messages = [{"role": "system", "content": system}]
        for example in self.persona.examples:
            messages.append({"role": "user", "content": example["user"]})
            messages.append({"role": "assistant", "content": example["jarvis"]})
        messages.extend(self.history)
        # The note is added to this message only (not remembered in the history), and it
        # comes last so the unchanging start of the prompt stays cached and fast.
        notes = (f"[{_WITH_NAME.format(name=name)}]\n" if name else "") + (f"[Now: {now}]\n" if now else "")
        messages.append({"role": "user", "content": notes + text})

        limit = int(getattr(self.cfg, "max_reply_sentences", 2))
        spoken: list[str] = []
        self.last_stats = {}
        self.last_source = "local"

        # The gate: may this one question go to the online brain? (Only here, only plain chat; see jarvis/cloud.py.)
        private = privacy_check(text) or ("needs her local time" if now else "")
        if self.cloud.allowed(text, needs_now=bool(now)):
            try:
                cloud_messages = [{"role": "system", "content": _cloud_system(self.persona.system_prompt)}]
                cloud_messages.extend(self.cloud_history)
                cloud_messages.append({"role": "user", "content": (f"[Now: {now}]\n" if now else "") + text})
                began = time.perf_counter()

                def cloud_pieces():
                    for count, piece in enumerate(self.cloud.stream(cloud_messages, int(getattr(self.cloud.cfg, "max_tokens", 260))), 1):
                        moment = time.perf_counter() - began
                        self.last_source = "online"              # (set at the first word, so the terminal can say it before the reply)
                        self.last_stats.setdefault("first_token", moment)
                        self.last_stats["tokens"], self.last_stats["gen_s"] = count, moment
                        yield piece

                for sentence in sentences_from(cloud_pieces(), int(getattr(self.cloud.cfg, "max_reply_sentences", 6))):
                    spoken.append(sentence)
                    yield sentence
                self.last_source = "online"
            except SkillRequested:
                raise
            except Exception as exc:
                if spoken:
                    self.last_source = "online"           # (it broke mid-reply: keep what was already said)
                else:
                    self.cloud.failed_at = time.monotonic() or 1e-9
                    self.cloud.last_reason = f"online brain failed ({type(exc).__name__}); used the local one"
                    self.last_stats = {}
                    self.last_source = "local"
        if self.last_source == "online" or spoken:
            self._remember(text, spoken, private)
            return

        try:
            import ollama

            self.ensure_server()
            stream = ollama.chat(
                model=self.cfg.model, messages=messages, stream=True,
                options={"temperature": 0.75, "num_ctx": 2048, "num_predict": int(self.cfg.max_reply_tokens)},
                keep_alive=self.cfg.keep_alive,
            )
            began = time.perf_counter()

            def pieces():
                for count, chunk in enumerate(stream, 1):          # (each piece is about one word-part: pieces per second = speed)
                    now = time.perf_counter() - began
                    self.last_stats.setdefault("first_token", now)
                    self.last_stats["tokens"], self.last_stats["gen_s"] = count, now
                    yield chunk["message"]["content"]

            for sentence in sentences_from(pieces(), limit):
                spoken.append(sentence)
                yield sentence
        except SkillRequested:
            raise                                     # not remembered as conversation
        except Exception as exc:
            self._server_ok = False                   # check again (and restart) next time
            raise BrainOffline(str(exc)) from exc

        self._remember(text, spoken, private)

    def _remember(self, text: str, spoken: list[str], private: str):
        """Keep the exchange for context. Only exchanges that passed the privacy check are ever shown to the online brain."""
        self.history.append({"role": "user", "content": text})
        self.history.append({"role": "assistant", "content": " ".join(spoken)})
        if not private:
            self.cloud_history.append({"role": "user", "content": text})
            self.cloud_history.append({"role": "assistant", "content": " ".join(spoken)})
