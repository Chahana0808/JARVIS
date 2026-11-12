"""The fast router: turns the words you said into a Command, using plain rules.

No AI model is involved here, so it answers in well under a millisecond. Anything the
rules don't recognise returns None, and the engine then tries the slower paths
(a more careful transcription, then the language model).

Permission tiers (see the plan document):
    0 = read-only (time, battery)      1 = reversible (open an app)
    2 = risky, needs a spoken "yes"    (none yet in Phase 1)
"""
import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from .skills import maths


@dataclass
class Command:
    intent: str                      # e.g. "open_apps", "time", "not_yet"
    args: dict = field(default_factory=dict)
    tier: int = 0
    source: str = "rules"            # "rules", "careful" (second transcription) or "llm"


# --- tidying up what was heard -------------------------------------------------

_GREETINGS = ("hey", "hi", "hello", "ok", "okay", "yo")

# "Hey Jarvis," at the start of a sentence (with the spellings Whisper produces).
_WAKE_PREFIX = re.compile(
    r"^\s*(?:(?:hey|hi|hello|ok|okay|yo)[\s,]+)?(?:jarvis|jairus|jervis|jarvus|jarves|javis|joris|jovis)\b[\s,.!?]*",
    re.IGNORECASE,
)
# "J," or "Hey J," at the start: only honoured right after JARVIS has spoken.
_J_PREFIX = re.compile(r"^\s*(?:hey[\s,]+)?(?:j|jay|g|gee)\b[\s,.!?]+", re.IGNORECASE)

# Politeness that can be dropped anywhere in a sentence...
_POLITE = re.compile(r"\b(?:please|kindly|for me)\b", re.IGNORECASE)
# ...and request openers, dropped only at the START ("can you open Word"), so that
# "what can you do" keeps its meaning.
_POLITE_OPENER = re.compile(r"^(?:can you|could you|would you|will you|i want you to|i need you to|i'd like you to)\b[\s,]*")
_LEADING_FILLER = re.compile(r"^(?:(?:hey|hi|hello|ok|okay|so|uh|um|well|now|and|then|alright|all right)[\s,]+)+")

# Whisper invents these when it hears only noise. Ignored in the follow-up window.
NOISE_PHRASES = {"", "you", "thank you", "thanks", "thanks for watching", "bye", "okay", "ok", "so", "hmm", "uh", "um"}


def _letters(word: str) -> str:
    return re.sub(r"[^a-z]", "", word.lower())


def _sounds_like_jarvis(word: str) -> bool:
    """'Jovis', 'Jairus', 'Jervis', even 'Travis': close enough to be the wake word misheard."""
    word = _letters(word)
    return bool(word) and fuzz.ratio(word, "jarvis") >= 60


def strip_wake_words(text: str, follow_up: bool = False) -> str:
    """Remove a leading 'Hey Jarvis' (and, after a reply, a leading 'J' or 'Hey <something like Jarvis>')."""
    text = _WAKE_PREFIX.sub("", text, count=1)
    if follow_up:
        text = _J_PREFIX.sub("", text, count=1)
        words = text.split()
        # "Hey, Travis, tell me a joke" -> "tell me a joke" (a greeting must come first here,
        # so a sentence that merely starts with a name is left alone)
        if len(words) >= 2 and _letters(words[0]) in _GREETINGS and _sounds_like_jarvis(words[1]):
            text = " ".join(words[2:])
    return text.strip()


def strip_heard_wake(text: str) -> str:
    """Right after the wake word fired, the first word or two ARE the wake word, however
    the speech model spelled them ("Jovis", "Hey Jairus", "Jervis"). Remove them.

    Only used immediately after a wake-up, so being generous here is safe.
    """
    text = strip_wake_words(text)
    words = text.split()
    for skip in (0, 1):                                   # the name may follow "hey"/"hi"/"ok"
        if len(words) > skip:
            greeting_ok = skip == 0 or _letters(words[0]) in _GREETINGS + ("a", "he")
            if greeting_ok and _sounds_like_jarvis(words[skip]):
                return " ".join(words[skip + 1:]).strip()
    return text


def is_wake_like(text: str) -> bool:
    """A short utterance that is really just someone calling JARVIS, e.g. "Hey, Joe is"
    (what Whisper made of "Hey Jarvis" during the follow-up window)."""
    words = [_letters(w) for w in text.split()]
    words = [w for w in words if w]
    if not 1 <= len(words) <= 3:
        return False
    if route_rules(text, follow_up=True) is not None:
        return False
    return words[0] in _GREETINGS or any(_sounds_like_jarvis(w) for w in words)


def clean(text: str, follow_up: bool = False) -> str:
    """Lower-case, drop the wake word, polite filler and stray punctuation."""
    text = strip_wake_words(text, follow_up).lower()
    text = text.replace("’", "'")
    # Drop punctuation. Commas are kept (they separate app names), and so are the dots
    # and colons inside numbers ("2.5 times 4", "10:24").
    text = re.sub(r"[!?;\"]|(?<!\d)[.:]|[.:](?!\d)", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" ,")
    text = _LEADING_FILLER.sub("", text)         # "hey, so, open word" -> "open word"
    text = _POLITE_OPENER.sub("", text)          # "can you open word" -> "open word"
    text = _POLITE.sub(" ", text)                # "open word for me, please" -> "open word"
    return re.sub(r"\s+", " ", text).strip(" ,")


def is_noise(text: str) -> bool:
    return clean(text) in NOISE_PHRASES


# --- the rules -----------------------------------------------------------------

_OPEN = re.compile(r"^(?:open|launch|start|run|fire up|bring up|pull up|load)[\s,]+(?:up\s+)?(.+)$")
_SEARCHY = re.compile(r"\b(?:search|look up|lookup|find|google)\b")
_SEPARATOR = re.compile(r"\s*(?:,|&|\band then\b|\band also\b|\band\b|\bthen\b|\balso\b|\bplus\b)\s*")

# After "open X and ...", a part that starts with one of these is a second command,
# not another app: "open calculator and calculate 5 x 5".
_NEXT_COMMAND = re.compile(
    r"^(?:calculate|compute|tell|show|check|turn|switch|set|close|type|write|send|go|make|give|read|play|"
    r"what|what's|whats|how|who|when|where|why|is|are|do|does|i)\b")

# Features that belong to later phases: recognised now so JARVIS can say so honestly,
# instead of handing them to the language model, which would make something up.
_LATER = [
    ("The college portal", 5, re.compile(r"\b(?:attendance|marks|result|results|apply (?:for )?(?:a )?leave|leave application|portal)\b")),
    ("System control", 4, re.compile(
        r"\b(?:bluetooth|wi-?fi|brightness|volume|mute|unmute|screen ?saver|shut ?down|restart|reboot|"
        r"lock (?:the |my )?(?:screen|laptop|computer|pc)|end all tasks|close (?:all|everything)|"
        r"turn off all|close all)\b|^(?:close|kill|end|quit)\s+\w+")),
    ("Briefings", 3, re.compile(r"\b(?:news|headlines|stock|stocks|share market|market|nifty|sensex|weather|forecast|rain|raining|temperature)\b")),
    ("Web search", 2, re.compile(r"\b(?:search|look up|lookup|google|find)\b|^play\s+\w+")),
]

_ACTION_WORDS = re.compile(
    r"\b(?:open|launch|start|run|close|turn|switch|set|play|pause|search|find|show|check|enable|disable|"
    r"mute|increase|decrease|lock|shut|restart|send|create|delete|remind)\b"
)


def looks_actionable(text: str) -> bool:
    """True if the sentence sounds like an instruction rather than conversation."""
    return bool(_ACTION_WORDS.search(clean(text)))


def _tidy_app_name(part: str) -> str:
    part = re.sub(r"^(?:open|launch|start|run)\s+", "", part.strip())   # "open A and open B"
    part = re.sub(r"^(?:the|my|a|an)\s+", "", part)
    return re.sub(r"\s+(?:app|application|program|now|too|as well)$", "", part)


def split_app_names(rest: str) -> list[str]:
    """'whatsapp, linkedin and spotify' -> ['whatsapp', 'linkedin', 'spotify']"""
    return split_open_target(rest)[0]


def split_open_target(rest: str) -> tuple[list[str], str]:
    """Split what follows "open" into app names and, possibly, a second command.

    'whatsapp, linkedin and spotify'   -> (['whatsapp', 'linkedin', 'spotify'], '')
    'calculator and calculate 5 x 5'   -> (['calculator'], 'calculate 5 x 5')
    """
    parts = [p for p in _SEPARATOR.split(rest) if p and p.strip()]
    names: list[str] = []
    for i, part in enumerate(parts):
        if names and _NEXT_COMMAND.match(part.strip()):
            return names, " and ".join(p.strip() for p in parts[i:])
        name = _tidy_app_name(part)
        if name:
            names.append(name)
    return names, ""


def route_rules(text: str, follow_up: bool = False) -> Command | None:
    """Return a Command if a rule matches, else None."""
    t = clean(text, follow_up)
    if not t:
        return None

    # Ending things
    if re.fullmatch(r"(?:goodbye|good bye|bye|exit|quit)(?: jarvis)?|(?:shut ?down|exit|quit|stop) jarvis", t):
        return Command("quit")
    if re.fullmatch(r"(?:go to sleep|sleep|stop listening|that'?s all|that is all|that will be all)(?: jarvis)?", t):
        return Command("sleep")
    if re.fullmatch(r"(?:never ?mind|cancel|nothing|forget it|no thanks?|no thank you)", t):
        return Command("cancel")

    # Guest mode (no nicknames)
    if "guest mode" in t:
        on = not re.search(r"\b(?:off|disable|stop|end|exit|leave)\b", t)
        return Command("guest_mode", {"on": on})

    # "What can you do?" gets a true, fixed answer rather than the language model's guess.
    if re.search(r"\bwhat (?:all )?(?:can|could) you do\b|\bwhat are you (?:able|capable)\b|\byour (?:skills|abilities|features)\b", t) or t == "help":
        return Command("capabilities")

    # Open apps and websites: "open whatsapp, linkedin and spotify"
    m = _OPEN.match(t)
    if m and not _SEARCHY.search(m.group(1)):
        names, then = split_open_target(m.group(1))
        args = {"names": names}
        if then:
            args["then"] = then                       # a second command to run afterwards
        return Command("open_apps", args, tier=1)

    # Arithmetic: "calculate 5 x 5", "what's 20 percent of 150"
    sum_ = maths.solve(t)
    if sum_ is not None:
        return Command("maths", sum_)

    # Features from later phases
    for feature, phase, pattern in _LATER:
        if pattern.search(t):
            return Command("not_yet", {"feature": feature, "phase": phase})

    # Small built-ins
    if re.search(r"\bwhat(?:'s| is)? ?(?:the )?time\b|\btime is it\b|\bcurrent time\b|\btell me the time\b", t) or t in ("time", "the time"):
        return Command("time")
    if re.search(r"\bwhat(?:'s| is)? ?(?:the |today'?s )?date\b|\bwhat day\b|\bwhich day\b|\btoday'?s date\b", t):
        return Command("date")
    if re.search(r"\bbattery\b|\bcharge (?:is )?left\b|\bhow much charge\b|\bpower left\b", t):
        return Command("battery")

    return None
