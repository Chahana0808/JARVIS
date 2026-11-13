"""JARVIS's manner of speaking: his ready-made lines, and when he uses your name.

All the wording lives in config/persona.yaml so you can change it without touching code.

How a reply is built:
  1. Pick a line for the situation. Lines are dealt like a shuffled deck of cards, so
     the same one never comes up twice in a row and all get used before any repeats.
  2. Fill in the blanks ({app}, {time}, ...).
  3. Most of the time, that's it. But about one reply in three (address_chance) gets
     your name added, at the start ("C, it's 10:24.") or the end ("It's 10:24, C."),
     and some of those use a nickname instead of "C".
"""
import random
import re

from .settings import load_yaml

# Things a voice should never try to pronounce.
_EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\U00002190-\U000021FF\U0000FE0F\U0000200D]"
)
_URL = re.compile(r"https?://\S+")
_MARKDOWN = re.compile(r"[*_#`>|]")
_FIRST_SENTENCE = re.compile(r"^(.*?)([.!?])(?=\s|$)", re.DOTALL)

# Blanks that hold proper names. A line starting with one keeps its capital letter
# when your name is put in front ("C, WhatsApp is open", never "C, whatsApp is open").
_PROPER_BLANKS = ("{app}", "{apps}", "{missing}", "{feature}", "{date}", "{weekday}", "{month}", "{name}", "{site}",
                 "{origin}", "{dest}", "{place}")
_I_WORDS = ("i", "i'm", "i'd", "i'll", "i've")


def clean_for_speech(text: str) -> str:
    """Strip emojis, links and markdown so the voice reads only real words."""
    text = _URL.sub("", text)
    text = _EMOJI.sub("", text)
    text = _MARKDOWN.sub("", text)
    text = re.sub(r"\s*[—–]\s*", ", ", text)           # long dashes become pauses
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"^[\s,;:.]+", "", text)                       # no sentence starts with a stray comma


def join_names(names: list[str]) -> str:
    """['A', 'B', 'C'] -> 'A, B and C' (how you would say a list aloud)."""
    names = list(names)
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def add_address(text: str, name: str, at_start: bool, keep_capital: bool = False) -> str:
    """Put a name into a finished sentence.

    at_start=True : "It's 10:24."  -> "C, it's 10:24."
    at_start=False: "It's 10:24."  -> "It's 10:24, C."   (after the first sentence if there are several)
    """
    if at_start:
        first_word = text.split(" ", 1)[0].strip(",.!?").lower()
        body = text if keep_capital or first_word in _I_WORDS else text[:1].lower() + text[1:]
        return f"{name}, {body}"
    m = _FIRST_SENTENCE.match(text)
    if not m:
        return f"{text}, {name}"
    return f"{m.group(1)}, {name}{m.group(2)}{text[m.end():]}"


class Persona:
    def __init__(self, data: dict | None = None, rng: random.Random | None = None):
        data = data if data is not None else load_yaml("persona")
        self.user_name: str = data.get("user_name", "C")
        self.nicknames: list[str] = data.get("nicknames", [])
        self.address_chance: float = float(data.get("address_chance", 0.3))
        self.nickname_share: float = float(data.get("nickname_share", 0.4))
        self.name_gap: int = int(data.get("name_gap", 0))    # replies without a name after one with a name
        self._since_name = 99                                # replies since a name was last used
        self.guest_mode: bool = bool(data.get("guest_mode", False))
        # The same line written twice counts once, so it can't come up back to back.
        self.lines: dict[str, list[str]] = {key: list(dict.fromkeys(options or []))
                                            for key, options in data.get("lines", {}).items()}
        # Spots a name you typed straight into a line ("At your service, C."), so a
        # second name is never added on top of it.
        names = sorted([self.user_name] + self.nicknames, key=len, reverse=True)
        self._typed_name = re.compile(r"(?<![\w'])(?:" + "|".join(map(re.escape, names)) + r")(?![\w'])",
                                      re.IGNORECASE)
        self.system_prompt: str = data.get("system_prompt", "You are JARVIS. Be brief.")
        self.examples: list[dict] = data.get("examples", [])
        self.rng = rng or random.Random()
        self._decks: dict[str, list[str]] = {}     # lines not yet used this round, per situation
        self._last: dict[str, str] = {}

    # ---- names ----
    def name(self, plain: bool = False) -> str:
        """Which name to use, once it has been decided to use one: 'C' or a nickname.

        plain=True forces 'C' (used for confirmations, and always in guest mode).
        """
        if plain or self.guest_mode or not self.nicknames:
            return self.user_name
        if self.rng.random() < self.nickname_share:
            return self.rng.choice(self.nicknames)
        return self.user_name

    def _roll_for_name(self) -> bool:
        """Chance decides, but never soon after the last name (name_gap), so names don't bunch up."""
        if self._since_name < self.name_gap:
            return False
        return self.rng.random() < self.address_chance

    def _note(self, used_name: bool):
        self._since_name = 0 if used_name else self._since_name + 1

    def maybe_name(self) -> str | None:
        """A name some of the time, otherwise None. Used for free conversation."""
        use = self._roll_for_name()
        self._note(use)
        return self.name() if use else None

    # ---- lines ----
    def _deal(self, key: str) -> str:
        """Next line for this situation: shuffled, no immediate repeats."""
        options = self.lines.get(key) or []
        if not options:
            return ""
        deck = self._decks.get(key)
        if not deck:
            deck = list(options)
            self.rng.shuffle(deck)
            if len(deck) > 1 and deck[-1] == self._last.get(key):   # the next one dealt is deck[-1]
                deck[0], deck[-1] = deck[-1], deck[0]
            self._decks[key] = deck
        line = deck.pop()
        self._last[key] = line
        return line

    def line(self, key: str, plain: bool = False, address: bool | None = None, **values) -> str:
        """A ready-made line for `key` with the blanks filled in.

        address=None lets chance decide whether your name is added; True/False forces it.
        A line that contains {name} in persona.yaml always uses a name, exactly there.
        """
        template = self._deal(key)
        if not template:
            return ""
        if "{name}" in template:
            values.setdefault("name", self.name(plain=plain))
            self._note(True)
            return self._fill(template, values)
        text = self._fill(template, values)
        if self._typed_name.search(template):            # the line already has a name typed into it
            self._note(True)
            return text
        if address is None:
            address = self._roll_for_name()
        at_start = self.rng.random() < 0.5
        if template.startswith("{apps}"):
            # A name beside a list of apps sounds like one more app ("C, WhatsApp, LinkedIn...").
            if template.startswith("{apps}."):
                address = False                      # the list is the whole sentence: leave it alone
            at_start = False                         # otherwise the name goes after: "... are open, C."
        if address:
            text = add_address(text, self.name(plain=plain), at_start=at_start,
                               keep_capital=template.startswith(_PROPER_BLANKS))
        self._note(bool(address))
        return text

    @staticmethod
    def _fill(template: str, values: dict) -> str:
        text = template.format_map(_Blank(values))
        return text[:1].upper() + text[1:]

    def ready_lines(self, key: str) -> list[str]:
        """Lines for `key` that need no blanks filled: used to pre-make voice clips."""
        return sorted({t for t in self.lines.get(key, []) if "{" not in t})


class _Blank(dict):
    """A blank the situation didn't provide becomes empty instead of crashing."""

    def __missing__(self, key):
        return ""
