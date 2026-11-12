"""The language model (runs locally through Ollama). Used for two things only:

  1. route(): working out an oddly-worded command the rules didn't recognise
  2. chat():  conversation, in JARVIS's personality

It is slow on this laptop (about 12 words a second), so everything that can be done
by rules is done by rules. It never supplies facts or numbers for skills.
"""
import json
import re
from collections import deque

from .persona import clean_for_speech

_ROUTE_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": ["open_apps", "time", "date", "battery", "other_action", "chat"]},
        "apps": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["intent", "apps"],
}
_ROUTE_PROMPT = (
    "Classify a spoken command and answer with JSON only. intent: open_apps (apps = names of "
    "the apps or websites to open), time, date, battery, other_action (any other request to DO "
    "something: search, news, weather, settings, closing apps, messages), chat (conversation or "
    "a question). apps is an empty list unless intent is open_apps."
)
# A sentence counts as finished only once something follows it, so "J." in the middle
# of "J.A.R.V.I.S." or "3." in "3.14" is not mistaken for an ending while text streams in.
_SENTENCE = re.compile(r"(.+?[.!?][\"')\]]?)\s+", re.DOTALL)
_ENDS_CLEANLY = re.compile(r"[.!?][\"')\]]?$")

_NO_NAME = "Do not address the user by any name or nickname in this reply."
_WITH_NAME = 'In this reply you may address the user once as "{name}", where it sounds natural.'


class BrainOffline(Exception):
    """Ollama isn't running or the model is missing."""


class Brain:
    def __init__(self, cfg, persona):
        """cfg = the 'llm' section of settings.yaml."""
        self.cfg = cfg
        self.persona = persona
        self.history: deque = deque(maxlen=6)    # the last 3 exchanges, for context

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
            raise BrainOffline(str(exc)) from exc

    def chat(self, text: str, name: str | None = None):
        """Yield JARVIS's reply one finished sentence at a time, as the model writes it.

        name=None (most replies) tells the model not to use your name at all.
        """
        address_rule = _WITH_NAME.format(name=name) if name else _NO_NAME
        system = self.persona.system_prompt.replace("{address_rule}", address_rule)
        messages = [{"role": "system", "content": system}]
        for example in self.persona.examples:
            messages.append({"role": "user", "content": example["user"]})
            messages.append({"role": "assistant", "content": example["jarvis"]})
        messages.extend(self.history)
        messages.append({"role": "user", "content": text})

        limit = int(getattr(self.cfg, "max_reply_sentences", 2))
        spoken: list[str] = []
        buffer = ""
        try:
            import ollama

            stream = ollama.chat(
                model=self.cfg.model, messages=messages, stream=True,
                options={"temperature": 0.75, "num_ctx": 2048, "num_predict": int(self.cfg.max_reply_tokens)},
                keep_alive=self.cfg.keep_alive,
            )
            for chunk in stream:
                buffer += chunk["message"]["content"]
                while len(spoken) < limit and (m := _SENTENCE.match(buffer)):
                    sentence = clean_for_speech(m.group(1))
                    buffer = buffer[m.end():]
                    if len(re.findall(r"[A-Za-z0-9]+", sentence)) >= 1:
                        spoken.append(sentence)
                        yield sentence
                if len(spoken) >= limit:          # enough said: stop the model early
                    buffer = ""
                    break
        except Exception as exc:
            raise BrainOffline(str(exc)) from exc

        # What is left when the model stops: a finished last sentence is spoken; a sentence
        # cut off by the length limit is spoken only if it is all we have.
        leftover = clean_for_speech(buffer)
        if leftover and len(spoken) < limit and (_ENDS_CLEANLY.search(leftover) or not spoken):
            spoken.append(leftover)
            yield leftover

        self.history.append({"role": "user", "content": text})
        self.history.append({"role": "assistant", "content": " ".join(spoken)})
