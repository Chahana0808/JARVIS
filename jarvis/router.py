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
_POLITE_OPENER = re.compile(r"^(?:can you|could you|would you|would you mind|will you|i want you to|i need you to|i'd like you to|i would like you to|"
                            r"go ahead and|go on and|just|you can|you could|you should|why don't you|do me a favou?r and|how about you|"
                            r"let's|let us|try to|try and)\b[\s,]*")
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
    short = first in short_names or (greeted and first in ("g", "gee", "jae", "je", "jee", "jea", "jeh"))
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
    for _ in range(3):                           # "okay, can you just go ahead and open word" -> "open word"
        text = _LEADING_FILLER.sub("", text)     # "hey, so, open word" -> "open word"
        text = _POLITE_OPENER.sub("", text)      # "can you open word" -> "open word"
    text = _POLITE.sub(" ", text)                # "open word for me, please" -> "open word"
    text = re.sub(r"^(close|open|launch|start|quit|exit|lock|mute|show|turn|switch|set|go|play|search|find|check|kill|end),\s+", r"\1 ", text.strip())   # "close, claude"
    trimmed = re.sub(r"\s+(?:right now|now)$", "", text.strip())             # "turn the volume up now"
    text = trimmed if trimmed not in ("not", "no", "nope", "") and not trimmed.endswith(" for") else text   # ("not now", "for now" stay)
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
    ("The college portal", None, re.compile(r"\b(?:attendance|marks|result|results|apply (?:for )?(?:a )?leave|leave application|portal)\b")),
    ("The rest of system control", 4, re.compile(
        r"\b(?:shut ?down (?:the |my )?(?:laptop|computer|pc)|restart|reboot|hibernate)\b")),
]

# --- system control (Phase 4): the parsing lives in router_system.py (many ways of saying each thing) ------------
def parse_system(t: str):
    from .router_system import parse_system as parse
    return parse(t)


def parse_folder(t: str):
    from .router_system import parse_folder as parse
    return parse(t)


def parse_show_hud(t: str):
    from .router_system import parse_show_hud as parse
    return parse(t)


def parse_screen_read(t: str):
    from .router_system import parse_screen_read as parse
    return parse(t)


_CHATTY = re.compile(
    r"(?:(?:hey|hi|hello|so|ok|okay|well|and|but|jarvis)[\s,]+)*(?:"
    r"how (?:are|r) (?:you|u)|how(?:'s| is| has) (?:it going|your day|life|everything|things)|how do you (?:feel|do)|what(?:'s| is) up|"
    r"good (?:morning|afternoon|evening)|who (?:are|made|built|created) you|what are you|are you (?:there|ok|okay|real|alive|human)|"
    r"tell me (?:a joke|a story|a fact|something|about yourself|about)|(?:can|could) you (?:explain|tell me|describe|help me understand)|"
    r"explain|describe|define|elaborate|what (?:is|are|was|were|does|do|did|would|happens|causes|makes)\b|why\b|"
    r"how (?:do|does|did|can|could|is|are|was|were|would|should|much|many|long|far|old|big)\b|"
    r"who (?:is|was|were|invented|wrote|discovered|founded|won)|when (?:did|was|is|were|will)|where (?:is|was|are|were|do|does|did)|"
    r"which (?:is|are|was)|is it true|should i|do you (?:think|know|like)|what do you think|compare|give me (?:an? )?(?:idea|example|tip|advice))")
_NOT_CHATTY = re.compile(
    r"\b(?:open|close|launch|start|play|pause|send|e-?mail|mail|whatsapp|message|text|volume|brightness|wi-?fi|bluetooth|battery|"
    r"weather|forecast|rain|news|headlines|market|stocks?|sensex|nifty|screen|read this|search|google|youtube|remind|timer|alarm|"
    r"calculate|plus|minus|times|divided|percent|my|mine|time is it|the time|what day|which day|date today|today'?s date|"
    r"how far is|how long (?:does it take|to get|will it take)|directions?|distance)\b")


_THEME_NAMES = {"classic": "arc", "original": "arc", "default": "arc", "arc": "arc", "stark": "stark", "iron man": "stark", "mission": "mission", "mission control": "mission", "console": "mission", "christmas": "xmas", "xmas": "xmas",
                "holiday": "xmas", "festive": "xmas", "santa": "xmas", "snow": "xmas"}


def _theme_slips(t: str) -> str:
    """How theme requests are usually misheard: "which to the stark team", "which do the next theme", "which team do christmas"."""
    if not re.search(r"\b(?:theme|themes|team|teams)\b", t) or not re.search(
            r"\b(?:stark|iron man|christmas|xmas|classic|mission|next|another|different|other|new|theme|themes|switch|change)\b", t):
        return t
    fixed = re.sub(r"\bteams?\b", "theme", t)
    fixed = re.sub(r"^(?:which|witch|swish|switched|it'?s sure|its sure|sure|so which|switch)(?: (?:to|do|two|the|too))?\b", "switch to", fixed)
    fixed = re.sub(r"^switch to theme (?:to|do|two)\b", "switch theme to", fixed)
    fixed = re.sub(r"^switch to themes?$", "switch theme", fixed)                       # "switch teams"
    fixed = re.sub(r"\s+", " ", fixed).strip()
    return fixed if fixed != t else t


def looks_like_chat(text: str) -> bool:
    """A question or small talk that no rule claimed ("how are you today", "why is the sky blue"): straight to conversation, without
    the second-opinion speech model and the slow local classifier (C's rule: chat must be recognised at once)."""
    t = clean(text)
    return bool(t) and bool(_CHATTY.match(t)) and not _NOT_CHATTY.search(t)


def parse_compose(t: str):
    """"Write an email to Sam about ...": a message to compose (the channel is in the command; WhatsApp and Telegram can use it too)."""
    from .router_compose import parse
    return parse(t)


def parse_whatsapp(t: str):
    """Sentences plainly about WhatsApp: the unread overview, reading a named chat, writing to a named person."""
    from .router_whatsapp import parse
    return parse(t)


def parse_whatsapp_context(t: str):
    """The short forms that only make sense right after WhatsApp was talked about ("what does he want", "tell him ...")."""
    from .router_whatsapp import parse_contextual
    return parse_contextual(t)


# --- briefings: weather, news, markets -------------------------------------------------
_WEATHER_WORDS = re.compile(r"\b(?:weather|forecast|rain|raining|rainy|temperature|how hot|how cold|climate)\b")
_NEWS_WORDS = re.compile(r"\b(?:news|headlines|updates? (?:on|about)|what(?:'s| is) (?:happening|going on)(?! (?:on|with|in) (?:my|the) (?:system|laptop|computer|pc|machine|screen|calendar|phone))|current events|"
                         r"what happened (?:with|to|at|in|today|in the world|this week)|top (?:stories|news)|breaking news|world news)\b")
_MARKET_WORDS = re.compile(r"\b(?:stock market|stocks?|share market|shares|nifty|sensex|market (?:update|updates|status|today)|"
                           r"the market|the markets|markets|dalal street|market today)\b")
_NUMBER_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "2": 2, "3": 3, "4": 4, "5": 5,
                 "6": 6, "7": 7}
_NEWS_FILLER = {"the", "latest", "todays", "today's", "top", "breaking", "give", "me", "show", "tell", "any", "some",
                "recent", "all", "my", "what", "what's", "whats", "is", "are", "are", "there", "get", "fetch", "read",
                "new", "current", "of", "for", "and", "please", "headlines", "news", "update", "updates", "stories",
                "on", "in", "about", "from", "with", "at", "to", "around", "okay", "ok", "so", "then", "now",
                "summarise", "summarize", "summary", "brief", "briefly", "quick", "short"}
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
    if re.search(r"\b(?:on|in) (?:my |the |this )?(?:screen|window|page|tab)\b", t):       # "what's happening on my screen"
        return None
    if re.search(r"\bwhat(?:'s|s)? ?app\b|\bwhatsapp\b", t):                             # "what's happening on WhatsApp"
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
    elif m := re.search(r"\breach(?:ing)?\s+(?P<d>[a-z][a-z .'-]*)$", t):           # "how long to reach Delhi"
        dest = m.group("d")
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


# Words that suggest a sentence MIGHT be a request for one of the things JARVIS does, said in a way no rule knows. Only then is the
# language model asked to say it another way (about a second), so ordinary conversation is not slowed down.
_COMMANDISH = re.compile(
    r"\b(?:open|close|quit|exit|kill|end|dismiss|hide|show|reveal|display|lock|secure|turn|switch|put|set|make|get rid|shut|stop|start|"
    r"volume|louder|quieter|softer|loud|quiet|silent|sound|audio|mute|hear|bluetooth|blue tooth|wifi|wi-fi|wireless|internet|network|online|"
    r"storage|disk|drive|memory|ram|cpu|processor|slow|laptop|computer|machine|folder|photos|pictures|downloads|documents|desktop|window|"
    r"windows|app|apps|program|programs|screen|face|dashboard|yourself|battery saver|energy|hotspot|night light|airplane|flight|playing|"
    r"song|video|continue|resume|rest|where|running|doing|get|take|pull|bring|blaring|ears|too|hurts|hurt|whisper|can you|could you|"
    r"would you|please|i want you|i need you|go ahead)\b")


def might_be_a_command(text: str) -> bool:
    cleaned = clean(text)
    return 1 <= len(cleaned.split()) <= 14 and bool(_COMMANDISH.search(cleaned))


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
    if re.fullmatch(r"(?:go to sleep|sleep|stop listening|that'?s all|that is all|that will be all|i'?m done|that'?s it|(?:go (?:in|on|to|into) )?stand ?by(?: mode)?)(?: for now)?(?: jarvis)?", t) \
            or re.fullmatch(r"(?:(?:ok|okay|now|please|you can|you may|jarvis)[\s,]+)*(?:(?:let'?s|lets|time to|go back to|go to|back to|now) )?"
                            r"(?:go )?sleep(?: mode)?(?: now| please| for now| for a while| for a bit| jarvis)*|sleep mode(?: on)?|"
                            r"(?:go|switch|put yourself) (?:in|into|to|on) sleep(?: mode)?", t):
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
                    r"(?:read|tell me|give me|finish|say|play)(?: me)?(?: the)? (?:rest|remaining|remainder)(?: of (?:it|that|the (?:news|market|story|summary)))?|"
                    r"finish (?:reading|it|that|the (?:news|market|story))|"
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

    # Her calendar: "tell me about my day", "what's on my calendar this week", "festivals this month", "any deadlines soon"
    from .router_calendar import parse as parse_calendar
    if cal := parse_calendar(t):
        return cal

    # Writing an email ("write an email to Sam about climate change"): before the topic words (weather, news...) can claim it
    if mail := parse_compose(t):
        if profile and not mail.args.get("profile"):
            mail.args["profile"] = profile
        return mail

    # Starting with Windows: "start with windows", "turn on auto start", "don't start automatically", "is auto start on"
    if re.search(r"\b(?:auto ?-?start|start (?:up |yourself |jarvis )?(?:automatically|on (?:its|your) own)|starting (?:up )?with windows|"
                 r"(?:start|launch|open|run|load)(?: up| yourself| jarvis)? (?:with|when|on|at|after) (?:windows|the (?:laptop|computer|pc)|"
                 r"(?:my )?(?:laptop|computer|pc)|startup|start ?up|sign ?in|log ?in|boot)(?: starts?| boots?| turns on| opens)?)\b", t):
        if re.search(r"\b(?:is|are|do you|does|will you|check|status|whether)\b.*\?*$", t) and not re.search(r"\b(?:turn|switch|set|enable|disable|stop|don'?t|do not)\b", t):
            return Command("autostart", {"action": "status"})
        off = re.search(r"\b(?:off|disable|stop|don'?t|do not|no longer|never|remove|cancel|turn off|switch off)\b", t)
        return Command("autostart", {"action": "off" if off else "on"}, tier=1)

    # The screen's theme: "switch to the stark theme", "change the theme", "next theme", "use the classic look"
    t = _theme_slips(t)
    names = r"(?P<n>classic|original|arc|default|stark|iron man|mission(?: control)?|console|christmas|xmas|holiday|festive|santa|snow)"
    if m := (re.fullmatch(rf"(?:(?:change|switch|set|make|turn|put)(?: the| your)?(?: screen(?:'?s)?)? (?:theme|look|style|skin|colou?rs?)(?: (?:to|into))?|"
                          rf"(?:switch|change|go|turn) (?:to|into)|use|try|apply|show me)(?: the| a)? {names}(?: (?:theme|look|style|skin|mode))?(?: please)?", t)
             or re.fullmatch(rf"{names} (?:theme|look|style|mode)(?: please)?", t)
             or re.fullmatch(rf"(?:make|turn) (?:it|the screen|everything|your screen) (?:look )?(?:more )?{names}(?: please)?", t)):
        return Command("hud_theme", {"name": _THEME_NAMES.get(m.group("n"), m.group("n"))})
    if re.fullmatch(r"(?:(?:change|switch)(?: the| your)?(?: screen(?:'?s)?)? (?:theme|look|style|skin|colou?rs?)|next theme|another theme|"
                    r"(?:a |the )?(?:different|other|new) (?:theme|look)|show me (?:another|the next|a different) (?:theme|look))(?: please)?", t):
        return Command("hud_theme", {"name": "next"})
    if re.fullmatch(r"(?:(?:what|which) (?:themes|looks|skins|styles) (?:do you have|are there|have you got|can you (?:do|show|use))|"
                    r"(?:list|show me|tell me|name) (?:all )?(?:the |your |my )?(?:themes|looks|skins)(?: you have)?|how many themes(?: do you have)?)(?: please)?", t):
        return Command("hud_theme", {"name": "list"})
    if m := (re.fullmatch(r"(?:(?:change|switch|set|turn|put)(?: the| your)?(?: screen(?:'?s)?)? (?:theme|look|style|skin)(?: (?:to|into))?|"
                          r"(?:switch|change|go|turn) (?:to|into)|use|try|apply|show me|give me|put on)(?: the| a| an| my)? "
                          r"(?P<x>[a-z][a-z' -]{1,30}?) (?:theme|look|skin|style)(?: please)?", t)
             or re.fullmatch(r"(?P<x>[a-z][a-z' -]{1,30}?) theme(?: please)?", t)
             or re.fullmatch(r"(?:change|switch|set|make) (?:the |your )?(?:screen(?:'?s)? )?(?:theme|look|skin|style) (?:to|into) (?:the |a |an )?"
                             r"(?P<x>[a-z][a-z' -]{1,30}?)(?: one| please)?", t)):
        asked = m.group("x").strip()
        if re.fullmatch(r"(?:the )?(?:next|another|other|different|new|following)(?: one)?", asked):
            return Command("hud_theme", {"name": "next"})
        if known := re.search(r"\b(classic|original|stark|iron man|mission(?: control)?|christmas|xmas)\b", asked):
            return Command("hud_theme", {"name": _THEME_NAMES.get(known.group(1), known.group(1))})   # "turn on the christmas theme"
        return Command("hud_theme", {"name": "unknown", "asked": asked})      # "switch to the new year theme": not made yet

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

    # The JARVIS screen ("show me your face", "where are you"), folders in File Explorer ("open the pictures folder", "take me to
    # my downloads") and system control (what is open, closing apps, status, Bluetooth, locking, volume) come before journeys,
    # so "take me to my pictures" is a folder and not a trip.
    if hud := parse_show_hud(t):
        return hud
    if chat := parse_whatsapp(t):                            # "analyse my WhatsApp", "read Sam's messages", "tell Sam I'll be late"
        return chat
    if re.fullmatch(r"(?:can you |could you |please )?(?:tell me|show me|let me know|explain|describe) what(?:'s| is| i have| i'm seeing| i see) on "
                    r"(?:my |the |this )?screen(?: right now| now| please)?", t):
        return Command("screen_read", {"mode": "describe"})   # "tell me what's on the screen" (it was taken for "which window is in front")
    if reading := parse_screen_read(t):                      # "read this", "what does this say", "summarise this page"
        return reading
    if folder := parse_folder(t):
        return folder
    if system := parse_system(t):
        return system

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

    # "Run diagnostics" / "run a system check": the laptop's status, not an app called "diagnostics"
    if re.fullmatch(r"(?:please )?(?:run|do|perform|start)(?: a| the| some)?(?: full| quick)?(?: system)? (?:diagnostics?|health ?check|system check|check ?up|scan)"
                    r"(?: on| of)?(?: (?:my|the) (?:system|laptop|computer|pc|machine))?(?: please)?", t):
        return Command("status", {"focus": "all"})

    # Open apps and websites: "open whatsapp, linkedin and spotify"
    m = _OPEN.match(t)
    if m:
        target, new_chat = re.subn(r"\s+(?:(?:and|then)\s+)?(?:(?:start|begin|create|make|open|do|have)\s+(?:up\s+)?(?:a\s+)?new|for\s+(?:a\s+)?new)\s+(?:chat|conversation)$",
                                   "", m.group(1))
        names, then = split_open_target(target)
        in_browser = any(re.search(r"(?<=\S)\s+(?:on|in|with|using|through|via) (?:(?:google )?chrome|the browser|browser|the web)$", n)
                         for n in names)
        names = [re.sub(r"(?<=\S)\s+(?:on|in|with|using|through|via) (?:(?:google )?chrome|the browser|browser|the web)$", "", n)
                 for n in names]                      # "open chat gpt on chrome"
        args = {"names": names}
        if in_browser:
            args["browser"] = True                    # "open claude in chrome": the website, not the desktop app
        if then:
            args["then"] = then                       # a second command to run afterwards
        if new_chat:
            args["new_chat"] = True                   # "open claude and start a new chat": the app opens; the new chat is hers to start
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
    if _DATE.search(t) or t in ("date", "the date", "date please", "today's date please", "what date"):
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
