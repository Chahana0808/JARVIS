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
NOISE_PHRASES = {"", "you", "thank you", "thanks", "thanks for watching", "okay", "ok", "so", "hmm", "uh", "um"}
_SPELLED_OUT = re.compile(r"[a-z](?:-[a-z])+")      # "J-O-S": letters, not words (seen in a live test)

# --- saying goodbye ------------------------------------------------------------
# Every phrase here means "we're done". Several can be chained: "okay bye, goodnight".
_NIGHT = r"good ?night|night ?night|nighty night|sweet dreams|sleep well|have a (?:good|nice|great|lovely) night|i'?m (?:going|off|heading) to (?:bed|sleep)|time (?:for|to go to) bed"
_BYE = (r"good ?bye|bye(?:[ -]bye)?|bye for now|see (?:you|ya)(?: (?:later|soon|tomorrow|around|then|in the morning|again))?|"
        r"(?:i'?ll )?(?:talk|speak|catch|chat)(?: (?:to|with))? (?:you|ya) (?:later|soon|tomorrow|then)|"
        r"(?:let'?s |we'?ll )?(?:catch up|talk|chat|speak) (?:later|soon|tomorrow)|catch (?:you|ya) later|laters|later|"
        r"i'?m (?:off|leaving|going|out|heading out)(?: now)?|i'?m done for (?:now|today|the day|tonight)|"
        r"(?:i )?(?:have to|gotta|got to|need to|should|must) (?:go|leave|run|head out)(?: now)?|"
        r"that'?s (?:all|it) for (?:today|tonight|the day)|take care|"
        r"have a (?:good|nice|great|lovely) (?:day|evening|one|weekend)|ciao|cheerio|ta ?ta|farewell|"
        r"until next time|till next time|signing off|peace out|i'?m signing off")
_NIGHT_RE = re.compile(_NIGHT)
_BYE_RE = re.compile(f"{_NIGHT}|{_BYE}")
_BYE_FILLER = re.compile(r"jarvis|j|c|for now|then|now|and|buddy|mate|my friend|thanks|thank you|ok|okay|alright|all right|well|so")


def farewell_kind(cleaned: str) -> str | None:
    """'night' for goodnight-type goodbyes, 'bye' for the rest, None if it isn't a goodbye.

    The WHOLE sentence must be goodbye phrases (plus filler like "okay", "Jarvis"),
    so "see you later alligator said the song" or "bye the way" don't count.
    """
    # Whatever the speech model made of the name ("Bye, Joris") counts as "Jarvis" here.
    cleaned = re.sub(r"[a-z']+", lambda w: "jarvis" if _sounds_like_jarvis(w.group(0)) else w.group(0), cleaned)
    pieces = [p.strip() for p in re.split(r",|\band\b", cleaned) if p.strip()]
    found, night = False, False
    for piece in pieces:
        rest = piece
        while rest:                                    # peel goodbye phrases and filler off the front
            m = _BYE_RE.match(rest)
            if m and (m.end() == len(rest) or rest[m.end()] == " "):
                found, night = True, night or bool(_NIGHT_RE.fullmatch(m.group(0)))
                rest = rest[m.end():].strip()
                continue
            m = _BYE_FILLER.match(rest)
            if m and (m.end() == len(rest) or rest[m.end()] == " "):
                rest = rest[m.end():].strip()
                continue
            return None
    if not found:
        return None
    return "night" if night else "bye"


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


_JARVIS_SPELLINGS = ("jarvis", "jairus", "jervis", "jarvus", "jarves", "javis", "joris", "jovis", "jarvi", "jarvice")


def spoken_wake(text: str, short_names=("j", "jay")) -> tuple[str, str] | None:
    """Does this sentence START with JARVIS's name? Used by the spoken-name wake check.

    Returns (kind, rest) or None:
        "Jarvis, open Spotify"  -> ("strong", "open Spotify")
        "Jarvis"                -> ("strong", "")
        "Hey J"  /  "J"         -> ("weak", "")
        "J, what time is it"    -> ("weak", "what time is it")
        "Jay went to the shop"  -> None    (a short name only counts alone or before a command)
        "I think Travis said"   -> None    (the name isn't at the start)
    """
    words = text.split()
    if not words:
        return None
    index = 1 if _letters(words[0]) in _GREETINGS and len(words) > 1 else 0
    greeted = index == 1
    first = _letters(words[index])
    rest = " ".join(words[index + 1:]).strip(" ,.!?")

    if first in _JARVIS_SPELLINGS or (len(first) >= 5 and fuzz.ratio(first, "jarvis") >= 72):
        return "strong", rest

    # Short names. "G"/"Gee" is how the speech model often hears "J" after "Hey".
    short = first in short_names or (greeted and first in ("g", "gee", "jae", "je"))
    if not short and not greeted and first in ("hj", "heyj", "heyjay"):
        short = True
    if short:
        if not rest or route_rules(rest, follow_up=True) is not None:
            return "weak", rest
    return None


def is_wake_like(text: str) -> bool:
    """A short utterance that is really just someone calling JARVIS, e.g. "Hey, Joe is"
    (what Whisper made of "Hey Jarvis" during the follow-up window)."""
    words = [_letters(w) for w in text.split()]
    words = [w for w in words if w]
    if not 1 <= len(words) <= 3:
        return False
    if route_rules(text, follow_up=True) is not None:
        return False
    # "okay, no worries" is not a call; "hey ..." and anything that sounds like Jarvis is
    return words[0] in ("hey", "hi", "hello", "yo") or any(_sounds_like_jarvis(w) for w in words)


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
    cleaned = clean(text)
    return cleaned in NOISE_PHRASES or bool(_SPELLED_OUT.fullmatch(cleaned))


# --- the rules -----------------------------------------------------------------

_OPEN = re.compile(r"^(?:open|launch|start|run|fire up|bring up|pull up|load)[\s,]+(?:up\s+)?(.+)$")
_SEARCHY = re.compile(r"\b(?:search|look up|lookup|find|google)\b")
_SEPARATOR = re.compile(r"\s*(?:,|&|\band then\b|\band also\b|\band\b|\bthen\b|\balso\b|\bplus\b)\s*")

# After "open X and ...", a part that starts with one of these is a second command,
# not another app: "open calculator and calculate 5 x 5".
_NEXT_COMMAND = re.compile(
    r"^(?:calculate|compute|search|look|find|google|tell|show|check|turn|switch|set|close|type|write|send|go|make|give|read|play|"
    r"what|what's|whats|how|who|when|where|why|is|are|do|does|i)\b")

# Features that belong to later phases: recognised now so JARVIS can say so honestly,
# instead of handing them to the language model, which would make something up.
_LATER = [
    ("The college portal", 5, re.compile(r"\b(?:attendance|marks|result|results|apply (?:for )?(?:a )?leave|leave application|portal)\b")),
    ("The rest of system control", 4, re.compile(
        r"\b(?:wi-?fi|brightness|shut ?down (?:the |my )?(?:laptop|computer|pc)|restart|reboot|hibernate)\b")),
]

# --- system control (Phase 4) -------------------------------------------------------------
_CLOSE_VERB = r"(?:close|quit|exit|end|kill|terminate|turn (?:off|of|up)|switch off|shut(?: down)?)"
_THINGS = r"(?:apps?|applications?|programs?|windows?|tasks?|things|everything)"
_WIN_LIST = re.compile(
    r"\b(?:what|which)\b.*\b(?:apps?|windows?|programs?|applications?)\b.*\b(?:open|running|opened)\b|"
    r"\bwhat(?:'s| is| do i have| have i got) (?:currently |now )?(?:open|running)\b|\bwhat am i running\b|"
    r"\b(?:show|list|tell) (?:me )?(?:all )?(?:the |my )?(?:open |running )?(?:apps|windows|programs)\b")
_WIN_FRONT = re.compile(
    r"\b(?:which|what)\b.*\b(?:window|app|program)\b.*\b(?:front|active|focus|top|using|looking at|up|showing|on screen|on my screen)\b|"
    r"\bwhat am i (?:looking at|doing)\b|\bwhat(?:'s| is) (?:on|in) (?:my |the )?(?:screen|front)\b")
_PLAYING = re.compile(r"\b(?:which|what)\b.*\b(?:video|song|track|music|playing|watching|listening)\b")
_STATUS_THING = re.compile(r"\b(?:storage|disk space|disk|hard (?:drive|disk)|ssd|drive space|ram|memory|cpu|processor)\b")
_STATUS_CUE = re.compile(r"\b(?:how much|how is|how are|how's|check|look(?:ing)? at|what(?:'s| is)|show|tell me|any|is my|usage|"
                         r"free|left|space|status|full|using|performance)\b")
_STATUS_WHOLE = re.compile(r"\bsystem (?:status|info|information|health|stats)\b|\bhow(?:'s| is) (?:my |the )?(?:laptop|computer|pc|"
                           r"system|machine)\b|\b(?:laptop|computer|pc) (?:status|health|performance)\b")
_VOLUME = re.compile(r"\b(?:volume|louder|quieter|softer|mute|unmute)\b|\bturn (?:it|that|the music|the sound) (?:up|down)\b")


_SETTINGS = [
    ("energy_saver", re.compile(r"\b(?:energy|battery|power) sav(?:er|ing|e)\b")),
    ("hotspot", re.compile(r"\b(?:hot ?spot|tethering)\b")),
    ("night_light", re.compile(r"\b(?:night ?light|blue light)\b")),
    ("airplane", re.compile(r"\b(?:air ?plane|aeroplane|flight) mode\b")),
    ("wifi", re.compile(r"\b(?:wi-?fi|wireless)\b")),
    ("internet", re.compile(r"\b(?:internet|online|network)\b")),
]
_CHANGE = re.compile(r"\b(?:turn|switch|put|set|enable|disable|toggle|start|stop|activate|deactivate)\b")
_ASKING = re.compile(r"^(?:is|are|am|do|does|which|what|what's|whats|check|tell me|how's|hows|can you (?:check|see|tell|read)|"
                     r"(?:okay|ok|alright|so|and) )|\bconnected\b|\bturned on\b|\bswitched on\b|\b(?:on|off) (?:right now|now)\b")


def _parse_setting(t: str):
    """Questions about settings are answered (read-only). Changing them is politely declined."""
    for name, pattern in _SETTINGS:
        if pattern.search(t):
            if _CHANGE.search(t) and not _ASKING.search(t.replace("turned on", "").replace("switched on", "")):
                if name in ("wifi", "internet"):
                    return None                                         # "turn the wifi off": handled as not yet
                return Command("not_allowed", {"what": name})
            if _ASKING.search(t) and not re.search(r"\b(?:news|weather|market|stock|search|open)\b", t):
                return Command("setting", {"name": "wifi" if name == "internet" and re.search(r"\b(?:which|what|name)\b", t) else name})
            return None
    return None


_FOLDER_WORDS = r"(?:pictures|photos|documents|downloads?|desktop|music|videos|movies|onedrive|this pc|my computer|recycle bin|[a-z] drive)"


def parse_folder(t: str):
    """"open the pictures folder", "open file explorer and open the downloads folder in it", "open my documents"."""
    verb = r"(?:please )?(?:open|show|go to|navigate to|take me to|bring up|launch|start)(?: me)?"
    name = r"[a-z0-9:_.' -]+?"
    for pattern in (
        rf"{verb} (?:the |my )?(?:file )?explorer(?: and| then)?(?: open| go to| navigate to| show)? (?:the |my )?(?P<f>{name})(?: folder| directory)?(?: in (?:it|there))?",
        rf"{verb} (?:the |my )?(?P<f>{name})(?: folder| directory)(?: in (?:it|file explorer|explorer|the file explorer))?",
        rf"(?:open|go to|show)(?: me)? (?:the |my )?(?P<f>{_FOLDER_WORDS})",
    ):
        if m := re.fullmatch(pattern, t):
            folder = m.group("f").strip()
            if folder and folder not in ("the", "a", "file", "explorer", "it", "that"):
                return Command("open_folder", {"name": folder}, tier=1)
    return None


def parse_system(t: str):
    """Phase 4 commands: what is open, closing apps, laptop status, Bluetooth, locking, volume. None if not one."""
    if re.search(r"\bbluetooth\b", t) and not re.match(r"(?:please )?(?:open|launch|show)\b", t):
        if re.search(r"\b(?:is|are|check|status|connected|state)\b", t) and not re.search(r"\b(?:turn|switch|put|enable|disable)\b", t):
            return Command("bluetooth", {"state": None})
        if re.search(r"\b(?:off|disable|deactivate)\b", t):
            return Command("bluetooth", {"state": "off"}, tier=1)
        if re.search(r"\b(?:on|enable|activate|start)\b", t):
            return Command("bluetooth", {"state": "on"}, tier=1)
        return Command("bluetooth", {"state": None})
    if re.search(r"\block\b.*\b(?:screen|laptop|computer|pc|system|windows)\b", t):
        return Command("screen", {"kind": "lock"}, tier=1)
    # C's rule: JARVIS only LOCKS the screen. No turning the display off, no screen saver.
    if re.search(r"\b(?:turn|switch|put|shut) off (?:the |my )?(?:screen|display|monitor)\b|\b(?:screen|display) off\b|\bscreen ?saver\b|"
                 r"\b(?:sleep|hibernate) (?:the )?(?:screen|display)\b", t):
        return Command("not_allowed", {"what": "screen"})
    # Settings JARVIS may READ (never change): internet, Wi-Fi, energy saver, hotspot, night light, airplane mode
    if setting := _parse_setting(t):
        return setting
    if _VOLUME.search(t) and not re.search(r"\b(?:news|weather|market)\b", t):
        if m := re.search(r"\b(?:set|put|make|change)?\s*(?:the )?volume (?:to|at)\s+(\d{1,3})\b|\bvolume (\d{1,3})\b", t):
            return Command("volume", {"action": "set", "level": int(m.group(1) or m.group(2))}, tier=1)
        steps = 3 if re.search(r"\b(?:little|bit|slightly|touch)\b", t) else 10 if re.search(r"\b(?:lot|much|way|max)\b", t) else 5
        if re.search(r"\bunmute\b", t):
            return Command("volume", {"action": "unmute"}, tier=1)
        if re.search(r"\bmute\b", t):
            return Command("volume", {"action": "mute"}, tier=1)
        if re.search(r"\b(?:up|louder|increase|raise|higher|more)\b", t):
            return Command("volume", {"action": "up", "steps": steps}, tier=1)
        if re.search(r"\b(?:down|quieter|softer|decrease|lower|reduce|less)\b", t):
            return Command("volume", {"action": "down", "steps": steps}, tier=1)
    if _PLAYING.search(t) and not re.search(r"\b(?:news|weather|market|stock)\b", t):
        return Command("windows", {"mode": "playing"})
    if _WIN_FRONT.search(t):
        return Command("windows", {"mode": "front"})
    if _WIN_LIST.search(t):
        return Command("windows", {"mode": "list"})
    # Closing: "close calculator", "close spotify and zoom", "close everything", "turn off all the open apps and end all tasks"
    if re.search(rf"\b{_CLOSE_VERB}\b.*\b(?:all|every|everything)\b", t) and re.search(rf"\b{_THINGS}\b", t) \
            or re.fullmatch(rf"(?:please )?{_CLOSE_VERB} (?:down )?everything", t):
        return Command("close_apps", {"names": [], "all": True}, tier=2)
    if m := re.fullmatch(rf"(?:please )?(?:close|quit|exit|end|kill|terminate|shut(?: down)?) (?P<x>.+?)(?: please)?", t):
        target = m.group("x").strip()
        if re.fullmatch(r"(?:this|the (?:current|front|active|top)|that)(?: (?:window|app|program|application))?|"
                        r"(?:this|the current|the front|the active) (?:window|app|program)", target):
            return Command("close_apps", {"names": [], "all": False, "front": True}, tier=1)
        if not re.search(r"\b(?:jarvis|tab|tabs|door|conversation|chat|loop|deal|gap|laptop|computer|pc|machine|system|device)\b", target):
            names = [n.strip() for n in re.split(r",|\band\b|\bthen\b|\bplus\b", target) if n.strip()]
            if 0 < len(names) <= 4:
                return Command("close_apps", {"names": names, "all": False}, tier=1)
    if _STATUS_WHOLE.search(t):
        return Command("status", {"focus": "all"})
    if _STATUS_THING.search(t) and _STATUS_CUE.search(t):
        focus = ("storage" if re.search(r"storage|disk|drive|ssd", t) else "memory" if re.search(r"\bram\b|memory", t) else "cpu")
        return Command("status", {"focus": focus})
    return None

# --- briefings: weather, news, markets -------------------------------------------------
_WEATHER_WORDS = re.compile(r"\b(?:weather|forecast|rain|raining|rainy|temperature|how hot|how cold|climate)\b")
_NEWS_WORDS = re.compile(r"\b(?:news|headlines|updates? (?:on|about)|what(?:'s| is) (?:happening|going on)|current events|"
                         r"what happened (?:with|to|at|in))\b")
_MARKET_WORDS = re.compile(r"\b(?:stock market|stocks?|share market|shares|nifty|sensex|market (?:update|updates|status|today)|"
                           r"the market|dalal street)\b")
_NUMBER_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "2": 2, "3": 3, "4": 4, "5": 5,
                 "6": 6, "7": 7}
_NEWS_FILLER = {"the", "latest", "todays", "today's", "top", "breaking", "give", "me", "show", "tell", "any", "some",
                "recent", "all", "my", "what", "what's", "whats", "is", "are", "are", "there", "get", "fetch", "read",
                "new", "current", "of", "for", "and", "please", "headlines", "news", "update", "updates", "stories",
                "on", "in", "about", "from", "with", "at", "to", "around", "okay", "ok", "so", "then", "now"}
_briefing_cache: dict = {}


def _market_aliases() -> dict:
    if "aliases" not in _briefing_cache:
        from .settings import load_yaml

        _briefing_cache["aliases"] = (load_yaml("briefings").get("markets") or {}).get("aliases") or {}
    return _briefing_cache["aliases"]


def parse_weather(t: str) -> dict | None:
    """"what's the weather for the next five days, can I plan a trip" / "will it rain in Goa this weekend" """
    if not _WEATHER_WORDS.search(t):
        return None
    place = None
    m = re.search(r"\b(?:in|for|at|around)\s+(?!the next\b|next\b|this\b|today\b|tomorrow\b|the week\b|the weekend\b|"
                  r"a few\b|\d)(?P<p>[a-z][a-z .'-]*?)(?:\s+(?:this|next|today|tomorrow|over|for|and|can|will|on|during|"
                  r"please|right now|now)\b.*)?$", t)
    if m:
        place = re.sub(r"^(?:the|a)\s+", "", m.group("p").strip()) or None
    when = "tomorrow" if re.search(r"\btomorrow\b", t) else "weekend" if re.search(r"\bweekend\b", t) else \
        "today" if re.search(r"\b(?:today|right now|now)\b", t) else None
    days = 5
    if d := re.search(r"\b(?:next|coming)\s+(\w+)\s+days\b", t):
        days = _NUMBER_WORDS.get(d.group(1), 5)
    trip = bool(re.search(r"\b(?:trip|travel|plan|planning|going|picnic|outing|holiday|vacation|can i go)\b", t))
    rain = bool(re.search(r"\b(?:rain|raining|rainy|umbrella|showers?)\b", t))
    return {"place": place, "days": days, "when": when, "trip": trip, "rain": rain}


def parse_news(t: str) -> dict | None:
    """"give me the latest news on technology" / "tech news" / "what's the news" """
    if not _NEWS_WORDS.search(t) or _MARKET_WORDS.search(t):
        return None
    from .skills import news

    topic = None
    if m := re.search(r"\b(?:news|headlines|updates|stories)\s+(?:on|about|for|in|from|regarding)\s+(?P<t>.+)$", t):
        topic = m.group("t")
    elif m := re.search(r"\b(?:happening|going on|happened)\s+(?:in|with|around|to|at)\s+(?P<t>.+)$", t):
        topic = m.group("t")
    elif m := re.search(r"(?P<t>[a-z][a-z' ]*?)\s+(?:news|headlines)\b", t):
        topic = " ".join(w for w in m.group("t").split() if w not in _NEWS_FILLER)
    return {"topic": news.canonical_topic(topic)}


def parse_markets(t: str) -> dict | None:
    """"what are the updates on the stock market" / "how is Nifty doing" / "how is Reliance doing" """
    from .skills import markets

    aliases = _market_aliases()
    symbols = markets.find_symbols(t, aliases)
    if not _MARKET_WORDS.search(t) and not (symbols and re.search(r"\b(?:how|doing|price|share|stock|trading)\b", t)):
        return None
    return {"symbols": symbols, "names": unknown_company_names(t, aliases)}


_NAME_LEAD = re.compile(r"\b(?:how (?:is|are)|how'?s|what(?:'s| is| are) (?:the )?(?:price of |share price of |stock price of )?|"
                        r"price of|share price of|stock price of|how about|what about)\s+(?P<x>.+?)"
                        r"(?:\s+(?:doing|performing|trading|today|now|stock|stocks|share|shares|price|going|looking)\b.*)?$")
_NAME_STOP = {"the", "a", "an", "market", "markets", "stock", "stocks", "share", "shares", "today", "now", "it", "they",
              "everything", "all", "my", "your", "our", "that", "this", "doing", "bank", "index", "indices", "watchlist"}


def unknown_company_names(t: str, aliases: dict) -> list[str]:
    """Company names in "how is Reliance and Apple doing" that are not in the alias list ("apple")."""
    from .skills import markets

    m = _NAME_LEAD.search(t)
    if not m:
        return []
    text = " " + m.group("x").replace("&", " and ") + " "
    for name in sorted(aliases, key=len, reverse=True):               # take the known names out
        text = text.replace(f" {name.lower()} ", " ")
    names = []
    for part in re.split(r"\s+and\s+|,", text):
        words = [w for w in re.findall(r"[a-z0-9.&']+", part.lower()) if w not in _NAME_STOP]
        if words and len(" ".join(words)) <= 30:
            names.append(" ".join(words))
    return names[:3]


# --- follow-ups that only make sense right after a briefing ("tell me more", "how about Apple", "can I plan a trip") ---
_ORDINALS = {"first": 0, "1st": 0, "1": 0, "second": 1, "2nd": 1, "2": 1, "third": 2, "3rd": 2, "3": 2, "fourth": 3,
             "4th": 3, "4": 3, "fifth": 4, "5th": 4, "5": 4, "sixth": 5, "6th": 5, "6": 5, "last": -1}
_MORE_LEAD = (r"(?:tell me more|more details?|more info(?:rmation)?|give me more(?: details?| info)?|a bit more|"
              r"go deeper|dig deeper|dig into|deep dive|deeper dive|elaborate|expand|explain|details|more)")
_TRIP_Q = re.compile(r"\b(?:can i|could i|should i|may i|is it (?:good|okay|ok|safe|fine|a good time)|good time|"
                     r"when (?:should|can|do) i)\b.*\b(?:trip|travel|go out|picnic|outing|holiday|vacation|visit|go)\b")


def _ref_or_subject(s: str) -> dict:
    s = s.strip(" .?!")
    if not s or re.fullmatch(r"(?:this|that|it|these|those|the news|the story|this one|that one|"
                             r"(?:this|that|the) (?:news|story|headline|article|one))", s):
        return {"ref": "this"}
    m = re.fullmatch(r"(?:the |number |story |item |news )*(first|second|third|fourth|fifth|sixth|last|[1-6](?:st|nd|rd|th)?)"
                     r"(?: (?:one|story|news|headline|item|article))?", s)
    if m:
        return {"ref": _ORDINALS[m.group(1)]}
    s = re.sub(r"^(?:the )?(?:news|story|stories|latest|update|updates)\s+(?:on|about|for|with|regarding)\s+", "", s)
    return {"subject": re.sub(r"^(?:the|a|an)\s+", "", s)}


def parse_followup(t: str) -> dict | None:
    """A short sentence whose meaning depends on what was just shown:
    {'kind': 'trip'} | {'kind': 'more', 'ref'|'subject'} | {'kind': 'about', 'subject'} | {'kind': 'deep', 'subject'}"""
    if _TRIP_Q.search(t) and not re.search(r"\b(?:trip|travel|go|visit)\s+(?:to|in|at)\s+[a-z]{3,}", t):
        return {"kind": "trip"}                  # (with a destination it is a journey, not a weather question)
    m = re.fullmatch(rf"(?:(?:can|could|would) you )?(?:please )?{_MORE_LEAD}(?:\s+(?:about|on|regarding|into|of|with))?(?:\s+(?P<s>.+))?", t)
    if m:
        return {"kind": "more", **_ref_or_subject(m.group("s") or "")}
    m = re.fullmatch(r"(?:(?:what|how) about|and what about|and)\s+(?P<s>.+)", t)
    if m:
        return {"kind": "about", "subject": m.group("s").strip(" .?!")}
    m = re.search(r"\b(?:what happened (?:with|to|at|in|on)|what(?:'s| is) (?:going on|happening|new) (?:with|in|at|on)|"
                  r"latest (?:news )?(?:on|about)|updates? (?:on|about))\s+(?P<s>.+)$", t)
    if m:
        return {"kind": "deep", **_ref_or_subject(m.group("s"))}
    return None

# --- web searches and Chrome profiles ------------------------------------------------
# "on my personal profile", "in the college chrome profile", "using work profile"
_PROFILE = re.compile(r"\b(?:on|in|using|with|from|under)\s+(?:my |the |your )?(?P<p>[a-z0-9@._]+(?: (?!chrome\b)[a-z0-9@._]+)?)\s+(?:chrome\s+)?(?:profile|account)\b")
_PROFILE_SHORT = re.compile(r"\b(?:on|in|using|with)\s+(?:my |the )?(?P<p>personal|work|college|university|school|default|main)\s+chrome\b")
_VERB = r"(?:search|look up|lookup|find|google)"


def split_profile(t: str) -> tuple[str, str | None]:
    """'open youtube on my personal profile' -> ('open youtube', 'personal')"""
    for pattern in (_PROFILE, _PROFILE_SHORT):
        m = pattern.search(t)
        if m:
            return re.sub(r"\s+", " ", t[:m.start()] + " " + t[m.end():]).strip(" ,"), m.group("p").strip()
    return t, None


_HOME_WORDS = {"here", "my location", "my place", "home", "my home", "where i am", "current location",
               "my current location", "my city", "this place"}
_MODES = [("flight", r"\b(?:flight|flights|fly|flying|plane|by air)\b"),
          ("driving", r"\b(?:by car|car|drive|driving|by road)\b"),
          ("bicycling", r"\b(?:by bike|bike|bicycle|cycle|cycling|by cycle)\b"),
          ("walking", r"\b(?:on foot|foot|walk|walking)\b"),
          ("transit", r"\b(?:by train|train|bus|by bus|metro|transit|public transport)\b")]
_TRAVEL_TRIGGER = re.compile(
    r"\b(?:how long|how much time|how many (?:hours|minutes|days)|what time (?:will|would|does|do|is it going to)|"
    r"time (?:to travel|it takes|taken|required)|travel time|journey time|distance|how far|directions?|route|"
    r"navigate|take me|way to|travel|journey|trip|drive|driving|fly|flying|walk|walking|cycle|cycling|reach)\b")


# A destination never starts with a verb: "...to learn guitar", "...to finish the project".
_NOT_A_PLACE = {"learn", "do", "make", "finish", "complete", "read", "write", "cook", "bake", "fix", "build",
                "study", "become", "be", "have", "buy", "see", "watch", "get", "go", "find", "know", "understand",
                "play", "use", "start", "stop", "clean", "wash", "charge", "sleep", "eat", "drink", "pay", "solve",
                "prepare", "pass", "win", "improve", "master", "install", "download", "upload", "save", "recover",
                "heal", "lose", "gain", "reach", "travel", "think", "work", "wait", "cool", "heat", "boil", "dry"}


def _place(text: str | None) -> str | None:
    """Tidy a spoken place: 'mumbai by car' -> 'mumbai'; 'here' -> None (meaning: from home)."""
    if not text:
        return None
    text = re.sub(r"\s+(?:by|on|via|using|with)\s+(?:a |the )?(?:car|bike|bicycle|cycle|foot|train|bus|flight|plane|"
                  r"air|road|metro)\b.*$", "", text.strip())
    text = re.sub(r"\s+(?:right now|now|today|please|for me|tomorrow)$", "", text).strip(" .,?")
    text = re.sub(r"^(?:the|a)\s+", "", text)
    return None if text in _HOME_WORDS or not text else text


def parse_travel(t: str) -> dict | None:
    """Understand a journey question. Returns {'origin': ..., 'destination': ..., 'mode': ...} or None.

        "what time will it take me to go from here to Mumbai"    "how far is Goa from Vadodara"
        "how long does it take to get to Delhi by car"          "directions to Mumbai"
    """
    if not _TRAVEL_TRIGGER.search(t):
        return None
    origin = dest = None
    if m := re.search(r"\bhow far (?:away )?(?:is|from here is)\s+(?P<d>.+?)(?:\s+from\s+(?P<o>.+))?$", t):
        dest, origin = m.group("d"), m.group("o")
    elif m := re.search(r"\bfrom\s+(?P<o>.+?)\s+to\s+(?P<d>.+)$", t):
        origin, dest = m.group("o"), m.group("d")
    elif m := re.search(r"^.*\b(?:to|towards)\s+(?P<d>[a-z][a-z .'-]*)$", t):      # the LAST "to": "get to Delhi"
        dest = m.group("d")
        if m2 := re.match(r"^(?P<d>.+?)\s+from\s+(?P<o>.+)$", dest):       # "to Mumbai from Delhi"
            dest, origin = m2.group("d"), m2.group("o")
    if not dest:
        return None
    mode = next((key for key, pattern in _MODES if re.search(pattern, t)), None)
    dest, origin = _place(dest), _place(origin)
    if not dest or dest.split()[0] in _NOT_A_PLACE:       # "how much time to learn guitar" is not a trip
        return None
    # "directions to X" only wants the map; "how long / how far" also wants the times spoken.
    wants_times = bool(re.search(r"\b(?:how long|how much time|how many|what time|time to|travel time|journey time|"
                                 r"distance|how far|takes?)\b", t))
    return {"origin": origin, "destination": dest, "mode": mode, "times": wants_times}


def parse_search(t: str) -> dict | None:
    """Understand a search request. Returns {'site': 'youtube', 'query': '...'} or None.

        "search how to make a birthday card on youtube"   open linkedin and search Satya Nadella
        "search youtube for lo-fi music"                  google best laptops under fifty thousand
        "play despacito on youtube"                       look up Taj Mahal on wikipedia
    """
    from .skills import web

    def result(site, query):
        query = query.strip(" .,!?")
        query = re.sub(r"^(?:on |in )?the (?:web|internet|net)\s+(?:for |about )?", "", query)   # "the web for X"
        query = re.sub(r"^online\s+(?:for|about)\s+", "", query)
        query = re.sub(r"^(?:for|about)\s+", "", query)
        query = re.sub(r"\s+(?:on|in) (?:it|there|that|this)$", "", query)                       # "X on it"
        query = re.sub(r"\s+(?:on|in|over) the (?:web|internet|net)$", "", query).strip()
        return {"site": site, "query": query} if query and site else None

    if m := re.match(rf"^open\s+(?P<s>.+?)\s+and\s+(?:then\s+)?{_VERB}\s+(?:for\s+)?(?P<q>.+)$", t):
        site = web.find_site(m.group("s"))
        if site:
            return result(site, m.group("q"))
        return None                                    # "open spotify and search X": an app, handled elsewhere
    if m := re.match(rf"^{_VERB}\s+(?:on\s+|in\s+)?(?P<s>[a-z ]+?)\s+for\s+(?P<q>.+)$", t):
        site = web.find_site(m.group("s"))
        if site:                                       # "search youtube for cats"
            return result(site, m.group("q"))
    if m := re.match(rf"^{_VERB}\s+(?:for\s+)?(?P<q>.+?)\s+(?:on|in|at|using|with|from)\s+(?P<s>[a-z ]+?)$", t):
        site = web.find_site(m.group("s"))
        if site:                                       # "search cats on youtube"
            return result(site, m.group("q"))
    if m := re.match(rf"^{_VERB}\s+(?:for\s+)?(?P<q>.+)$", t):
        return result("google", m.group("q"))          # no site named: Google
    if m := re.match(r"^play\s+(?P<q>.+?)(?:\s+(?:on|in|using)\s+(?P<s>[a-z ]+))?$", t):
        site = web.find_site(m.group("s") or "") if m.group("s") else None
        return result(site if site in ("youtube", "spotify") else "youtube", m.group("q"))
    return None

_ACTION_WORDS = re.compile(
    r"\b(?:open|launch|start|run|close|turn|switch|set|play|pause|search|find|show|check|enable|disable|"
    r"mute|increase|decrease|lock|shut|restart|send|create|delete|remind)\b"
)


# Words that suggest a sentence MIGHT be asking for the time, date, battery or saying goodbye,
# in wording the rules don't know. Only then is the (slow, but accurate) language-model
# classifier asked; everything else goes straight to conversation.
_SKILL_HINT = re.compile(
    r"\b(?:time|clock|hour|late|early|date|day|week|month|year|today|tonight|tomorrow|battery|charge|charging|"
    r"charger|plug|plugged|power|juice|die|dead|bye|goodbye|night|bed|sleep|leaving|leave|going|off|done|"
    r"finished|later)\b")


def has_skill_hint(text: str) -> bool:
    cleaned = clean(text)
    return len(cleaned.split()) <= 14 and bool(_SKILL_HINT.search(cleaned))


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
    t, profile = split_profile(t)            # "... on my personal profile" is set aside first

    # Ending things. Three levels:
    #   quit     "exit", "shut down Jarvis"     -> the program always stops
    #   farewell "bye", "goodnight", "see you later", ... -> a goodbye; what happens next is
    #            your choice in settings.yaml (goodbye.action: quit or sleep)
    #   sleep    "go to sleep", "that's all"    -> stays running, waits for "Hey Jarvis"
    if re.fullmatch(r"(?:exit|quit)(?: jarvis)?|(?:shut ?down|power off|turn off|switch off|close|exit|quit|stop|kill|terminate) jarvis", t):
        return Command("quit")
    if re.fullmatch(r"(?:go to sleep|sleep|stop listening|that'?s all|that is all|that will be all|i'?m done|that'?s it)(?: for now)?(?: jarvis)?", t):
        return Command("sleep")
    if re.fullmatch(r"(?:(?:no|nope|oh)[\s,]+)?(?:never ?mind|cancel|nothing|forget (?:it|about it)|leave it|drop it|"
                    r"skip(?: it)?|not now|stop|no thanks?|no thank you)(?: please)?|no|nope", t):
        return Command("cancel")
    if re.fullmatch(r"(?:please )?(?:(?:do|try|run) (?:it|that|the last one) again|again|repeat(?: that| it| the last (?:one|command))?|"
                    r"(?:one )?more time|once more|same again|try again)", t):
        return Command("repeat")
    # "continue", "continue with the news", "carry on", "where were we": pick up what he was stopped in the middle of
    if re.fullmatch(r"(?:(?:ok|okay|so|and|now|alright|please)[\s,]+)*(?:please )?(?:(?:continue|carry on|keep going|go on|go ahead|resume|"
                    r"finish|keep reading|keep talking|read on)(?: please)?(?: (?:with|reading|talking|the|my|that|it|where you left off|"
                    r"from where you (?:left off|stopped)|what you were (?:saying|reading)))*(?: (?:news|market|markets|stocks?|"
                    r"weather|briefing|story|stories|headlines|summary|analysis|report))?|where were we|what were you saying|"
                    r"(?:pick|carry|go|start) (?:up|on|back) (?:from )?where you (?:left off|stopped)|continue (?:from )?where you (?:left off|stopped))"
                    r"(?: please)?", t):
        return Command("resume")
    # "my home is Vadodara": remembered as the starting point for trips
    if m := re.fullmatch(r"(?:set )?my (?:home|home ?town|home city|city) (?:is|to) (?P<c>[a-z .'-]+)|"
                         r"i live in (?P<c2>[a-z .'-]+)|set (?:my )?home (?:city )?to (?P<c3>[a-z .'-]+)", t):
        return Command("set_home", {"city": (m.group("c") or m.group("c2") or m.group("c3")).strip()})
    kind = farewell_kind(t)
    if kind:
        return Command("farewell", {"kind": kind})

    # Guest mode (no nicknames)
    if "guest mode" in t:
        on = not re.search(r"\b(?:off|disable|stop|end|exit|leave)\b", t)
        return Command("guest_mode", {"on": on})

    # "What can you do?" gets a true, fixed answer rather than the language model's guess.
    if re.search(r"\bwhat (?:all )?(?:can|could) you do\b|\bwhat are you (?:able|capable)\b|\byour (?:skills|abilities|features)\b", t) or t == "help":
        return Command("capabilities")

    # "Show me your screen / the dashboard / the HUD": open the JARVIS screen
    if re.search(r"\b(?:show|open|bring up|display|launch|start|pull up)\b.*\b(?:(?:your|the jarvis|jarvis) "
                 r"(?:screen|interface|dashboard|display|hud)|the dashboard|hud)\b", t) \
            and not re.search(r"\bscreen ?saver\b", t):
        return Command("show_hud", tier=1)

    # Briefings. A sentence that starts with "search / look up / find / google" is an explicit
    # search ("search the web for stock market news") and stays one.
    if not re.match(rf"^{_VERB}\b", t):
        if weather := parse_weather(t):
            return Command("briefing_weather", weather)
        if markets := parse_markets(t):
            return Command("briefing_markets", markets)
        if news_ := parse_news(t):
            return Command("briefing_news", news_)

    # "open my university google account (and search ...)": Chrome, in that profile
    if m := re.match(r"^open\s+(?:up\s+)?(?:my\s+|the\s+)?(?P<p>[a-z0-9@._]+(?: (?!and\b|google\b|chrome\b)[a-z0-9@._]+)?)"
                     r"\s+(?:google\s+|chrome\s+)+(?:profile|account|browser|chrome)(?P<rest>\s+and\s+.*)?$", t):
        args = {"names": ["google chrome"], "profile": m.group("p")}
        if m.group("rest"):                                       # the profile is carried into the next part
            args["then"] = re.sub(r"^\s*and\s+(?:then\s+)?", "", m.group("rest")) + f" on my {m.group('p')} profile"
        return Command("open_apps", args, tier=1)

    # Journeys: "how long does it take to get to Mumbai", "directions to Delhi", "how far is Goa"
    # (checked before the clock, so "what time will it take..." is not "what time is it")
    trip = parse_travel(t)
    if trip:
        if profile:
            trip["profile"] = profile
        return Command("travel", trip, tier=1)

    # "open linkedin and search" / "search on linkedin": the site is known, the words come next
    if m := re.fullmatch(rf"open\s+(?P<s>.+?)\s+and\s+(?:then\s+)?{_VERB}(?:\s+(?:something|for something|there|on it|in it|for))?"
                         rf"|{_VERB}\s+(?:on|in)\s+(?P<s2>[a-z ]+)", t):
        from .skills import web

        site = web.find_site(m.group("s") or m.group("s2"))
        if site:
            args = {"site": site}
            if profile:
                args["profile"] = profile
            return Command("search_what", args)

    # Searches: "search X on youtube", "open linkedin and search X", "play X"
    if re.fullmatch(rf"{_VERB}(?: something| for something| for)?", t):
        return Command("search_what", {"profile": profile} if profile else {})
    search = parse_search(t)
    if search:
        if profile:
            search["profile"] = profile
        return Command("web_search", search, tier=1)

    # Folders in File Explorer: "open the pictures folder" (before "open ...", which would look for an app)
    if folder := parse_folder(t):
        return folder

    # System control (Phase 4): what is open, closing apps, laptop status, Bluetooth, locking, volume
    system = parse_system(t)
    if system:
        return system

    # Open apps and websites: "open whatsapp, linkedin and spotify"
    m = _OPEN.match(t)
    if m:
        names, then = split_open_target(m.group(1))
        args = {"names": names}
        if then:
            args["then"] = then                       # a second command to run afterwards
        if profile:
            args["profile"] = profile                 # which Chrome profile to open websites in
        return Command("open_apps", args, tier=1)

    # Arithmetic: "calculate 5 x 5", "what's 20 percent of 150"
    sum_ = maths.solve(t)
    if sum_ is not None:
        return Command("maths", sum_)

    # Features from later phases
    for feature, phase, pattern in _LATER:
        if pattern.search(t):
            return Command("not_yet", {"feature": feature, "phase": phase})

    # Small built-ins. Each has many ways of being asked; add more here when you find
    # one that JARVIS misses. (Truly unusual wordings are caught later by the language model.)
    if m := _TIME_IN.search(t):                        # "what time is it in London"
        return Command("time", {"place": m.group("p").strip()})
    if (_TIME.search(t) and not _TRAVEL_WORDS.search(t)) or t in ("time", "the time", "time please", "clock"):
        return Command("time")
    if _DATE.search(t):
        return Command("date")
    if _BATTERY.search(t):
        return Command("battery")

    return None


_TIME = re.compile(
    r"\bwhat(?:'s| is)? ?(?:the )?(?:current |exact )?time\b|\btime is it\b|\bcurrent time\b|\btime (?:right )?now\b|"
    r"\b(?:tell|give) me the time\b|\b(?:got|have) the time\b|\bdo you know the time\b|"
    r"\bclock (?:say|says|show|shows|showing|reading|reads)\b|\bwhat(?:'s| is) the clock\b|\bwhat(?:'s| is)? the hour\b|\bwhat hour\b|\bhow late is it\b|\bhow early is it\b|"
    r"\bcheck the time\b|\bis it (?:very |too |really |already |so )*(?:late|early)\b")
# "What time is it in London?" asks about another place, not about here.
_TIME_IN = re.compile(
    r"\b(?:what(?:'s| is)? ?(?:the )?(?:current |exact )?time|what time is it|time right now|current time|"
    r"tell me the time)\s+(?:is it\s+)?(?:right now\s+)?(?:in|at|over in)\s+(?:the\s+)?"
    r"(?P<p>[a-z .'-]+?)(?:\s+(?:right now|now|currently|today|please))?$")
# Words that turn "how much time..." into a question about a journey, not the clock.
_TRAVEL_WORDS = re.compile(r"\b(?:take|takes|taking|travel|travelling|journey|trip|drive|driving|reach|flight|fly|walk)\b")
_DATE = re.compile(
    r"\bwhat(?:'s| is)? ?(?:the |today'?s )?date\b|\bwhat day\b|\bwhich day\b|\btoday'?s date\b|\bdate today\b|"
    r"\bwhat(?:'s| is) today\b|\bday (?:is it|today)\b|\bday of the week\b|\bwhat month\b|\bwhich month\b|"
    r"\bwhat year\b|\bwhich year\b|\b(?:tell|give) me the date\b|\bcurrent date\b")
_BATTERY = re.compile(
    r"\bbattery\b|\bcharge (?:is )?(?:left|remaining)\b|\bhow much (?:charge|power|juice)\b|\b(?:power|juice) (?:is )?left\b|"
    r"\b(?:am i|is it|are we|is my laptop|is the laptop) (?:charging|plugged in)\b|\bneed (?:a |the |my )?charger\b")
