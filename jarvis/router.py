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


@dataclass
class Command:
    intent: str                      # e.g. "open_apps", "time", "not_yet"
    args: dict = field(default_factory=dict)
    tier: int = 0
    source: str = "rules"            # "rules", "careful" (second transcription) or "llm"


# --- tidying up what was heard -------------------------------------------------

# "Hey Jarvis," at the start of a sentence (with the spellings Whisper produces).
_WAKE_PREFIX = re.compile(
    r"^\s*(?:(?:hey|hi|hello|ok|okay|yo)[\s,]+)?(?:jarvis|jairus|jervis|jarvus|jarves|javis|joris)\b[\s,.!?]*",
    re.IGNORECASE,
)
# "J," or "Hey J," at the start: only honoured right after JARVIS has spoken.
_J_PREFIX = re.compile(r"^\s*(?:hey[\s,]+)?(?:j|jay|g|gee)\b[\s,.!?]+", re.IGNORECASE)

_POLITE = re.compile(
    r"\b(?:please|kindly|can you|could you|would you|will you|for me|i want you to|i need you to|i'd like you to)\b",
    re.IGNORECASE,
)

_LEADING_FILLER = re.compile(r"^(?:(?:hey|hi|hello|ok|okay|so|uh|um|well|now|and|then|alright|all right)[\s,]+)+")

# Whisper invents these when it hears only noise. Ignored in the follow-up window.
NOISE_PHRASES = {"", "you", "thank you", "thanks", "thanks for watching", "bye", "okay", "ok", "so", "hmm", "uh", "um"}


def strip_wake_words(text: str, follow_up: bool = False) -> str:
    """Remove a leading 'Hey Jarvis' (and, after a reply, a leading 'J')."""
    text = _WAKE_PREFIX.sub("", text, count=1)
    if follow_up:
        text = _J_PREFIX.sub("", text, count=1)
    return text.strip()


def strip_heard_wake(text: str) -> str:
    """Right after the wake word fired, the first word or two ARE the wake word, however
    the speech model spelled them ("Jovis", "Hey Jairus", "Jervis"). Remove them.

    Only used immediately after a wake-up, so being generous here is safe.
    """
    from rapidfuzz import fuzz

    text = strip_wake_words(text)
    words = text.split()
    for skip in (0, 1):                                   # the name may follow "hey"/"hi"/"ok"
        if len(words) > skip:
            first = re.sub(r"[^a-z]", "", words[skip].lower())
            greeting_ok = skip == 0 or re.sub(r"[^a-z]", "", words[0].lower()) in ("hey", "hi", "hello", "ok", "okay", "a", "he")
            if first and greeting_ok and fuzz.ratio(first, "jarvis") >= 60:
                return " ".join(words[skip + 1:]).strip()
    return text


def clean(text: str, follow_up: bool = False) -> str:
    """Lower-case, drop the wake word, polite filler and stray punctuation."""
    text = strip_wake_words(text, follow_up).lower()
    text = text.replace("’", "'")
    text = _POLITE.sub(" ", text)
    text = re.sub(r"[.!?;:\"]", " ", text)       # commas are kept: they separate app names
    text = re.sub(r"\s+", " ", text).strip(" ,")
    text = _LEADING_FILLER.sub("", text)         # "hey, so, open word" -> "open word"
    return text.strip(" ,")


def is_noise(text: str) -> bool:
    return clean(text) in NOISE_PHRASES


# --- the rules -----------------------------------------------------------------

_OPEN = re.compile(r"^(?:open|launch|start|run|fire up|bring up|pull up|load)\s+(?:up\s+)?(.+)$")
_SEARCHY = re.compile(r"\b(?:search|look up|lookup|find|google)\b")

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


def split_app_names(rest: str) -> list[str]:
    """'whatsapp, linkedin and spotify' -> ['whatsapp', 'linkedin', 'spotify']"""
    parts = re.split(r"\s*(?:,|&|\band then\b|\band also\b|\band\b|\bthen\b|\balso\b|\bplus\b)\s*", rest)
    names = []
    for part in parts:
        part = re.sub(r"^(?:open|launch|start|run)\s+", "", part.strip())   # "open A and open B"
        part = re.sub(r"^(?:the|my|a|an)\s+", "", part)
        part = re.sub(r"\s+(?:app|application|program|now|too|as well)$", "", part)
        if part:
            names.append(part)
    return names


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

    # Guest mode (plain "C" only, no pet names)
    if "guest mode" in t:
        on = not re.search(r"\b(?:off|disable|stop|end|exit|leave)\b", t)
        return Command("guest_mode", {"on": on})

    # Open apps and websites: "open whatsapp, linkedin and spotify"
    m = _OPEN.match(t)
    if m and not _SEARCHY.search(m.group(1)):
        return Command("open_apps", {"names": split_app_names(m.group(1))}, tier=1)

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
