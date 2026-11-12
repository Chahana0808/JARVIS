"""JARVIS's manner of speaking: what he calls you, and his ready-made lines.

All the wording lives in config/persona.yaml so you can change it without touching code.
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


def clean_for_speech(text: str) -> str:
    """Strip emojis, links and markdown so the voice reads only real words."""
    text = _URL.sub("", text)
    text = _EMOJI.sub("", text)
    text = _MARKDOWN.sub("", text)
    text = text.replace("—", ", ").replace("–", ", ")  # long dashes become pauses
    return re.sub(r"\s+", " ", text).strip()


def join_names(names: list[str]) -> str:
    """['A', 'B', 'C'] -> 'A, B and C' (how you would say a list aloud)."""
    names = list(names)
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


class Persona:
    def __init__(self, data: dict | None = None, rng: random.Random | None = None):
        data = data if data is not None else load_yaml("persona")
        self.user_name: str = data.get("user_name", "C")
        self.pet_names: list[str] = data.get("pet_names", [])
        self.pet_name_chance: float = float(data.get("pet_name_chance", 0.0))
        self.guest_mode: bool = bool(data.get("guest_mode", False))
        self.lines: dict[str, list[str]] = data.get("lines", {})
        self.system_prompt: str = data.get("system_prompt", "You are JARVIS. Be brief.")
        self.examples: list[dict] = data.get("examples", [])
        self.rng = rng or random.Random()

    def name(self, plain: bool = False) -> str:
        """What to call you this time: usually 'C', sometimes a pet name.

        plain=True forces 'C' (used for confirmations, and always in guest mode).
        """
        if plain or self.guest_mode or not self.pet_names:
            return self.user_name
        if self.rng.random() < self.pet_name_chance:
            return self.rng.choice(self.pet_names)
        return self.user_name

    def line(self, key: str, plain: bool = False, **values) -> str:
        """Pick one of the ready-made lines for `key` and fill in the blanks."""
        options = self.lines.get(key) or ["{name}?"]
        template = self.rng.choice(options)
        values.setdefault("name", self.name(plain=plain))
        try:
            return template.format(**values)
        except KeyError:  # a line in persona.yaml uses a blank this situation doesn't provide
            return options[0].format_map(_Blank(values))

    def all_variants(self, key: str) -> list[str]:
        """Every wording of a line with every name: used to pre-make voice clips."""
        names = [self.user_name] + ([] if self.guest_mode else self.pet_names)
        out = []
        for template in self.lines.get(key, []):
            for n in names:
                try:
                    out.append(template.format(name=n))
                except KeyError:
                    pass
        return sorted(set(out))


class _Blank(dict):
    def __missing__(self, key):
        return ""
