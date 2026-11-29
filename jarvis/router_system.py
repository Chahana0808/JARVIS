"""Understanding system-control sentences in the many ways people say them (C's rule: every feature has aliases).

The functions take the already cleaned, lower-case sentence from router.clean() and return a Command or None. Common
variations are folded together first (`normalise`), so "turn off the Bluetooth", "turn Bluetooth off", "switch the
bluetooth off" and "Bluetooth off" all reach the same rule:

  * a toggle with the state at the end ("turn X off") is rewritten as "turn off X"
  * synonyms of the verbs: shut off / power off / switch off / disable / deactivate -> turn off, and so on
  * padding like "right now", "for me", "as well", "both", "the", "my", "this" is dropped where it carries no meaning
"""
import re

from .router import Command

_ON_WORDS = r"(?:on|off)"


def normalise(t: str) -> str:
    """Fold the common variations of a sentence together (see the module note)."""
    t = re.sub(r"\bun ?mute\b", "unmute", t)
    t = re.sub(r"\b(?:right now|at the moment|at once|immediately|thanks|thank you)\b|\bas well\b(?! as)", " ", t)
    t = re.sub(r"\b(?:shut off|power off|switch off|put off)\b", "turn off", t)
    t = re.sub(r"\b(?:switch on|power on|put on)\b", "turn on", t)
    # "turn the bluetooth off" / "switch bluetooth on" / "put my wifi off": the state moves to the front
    m = re.fullmatch(r"(?:turn|switch|put|set|shut|power)\s+(?:(?:the|my|this|your)\s+)?(?P<obj>.+?)\s+(?P<st>on|off)", t)
    if m:
        t = f"turn {m.group('st')} {m.group('obj')}"
    return re.sub(r"\s+", " ", t).strip()


# ------------------------------------------------------------------ the JARVIS screen
_SCREEN_NOUN = r"(?:screen|face|display|interface|dashboard|hud|ui|window|jarvis screen)"
_SHOW_HUD = [
    rf"(?:show|display|reveal|bring up|bring|pull up|launch|open|start|put on|turn on|load)(?: me)?(?: up)?(?: your| the jarvis| the| jarvis)? ?{_SCREEN_NOUN}",
    r"(?:show|display|reveal|bring)(?: me)? (?:yourself|your self|jarvis)(?: up)?",
    rf"(?:let me see|let's see|let us see|i want to see|i wanna see|i would like to see|i'd like to see|can i see|could i see|may i see|"
    rf"can you show me|could you show me|show me)\s+(?:you|yourself|jarvis|your {_SCREEN_NOUN}|the (?:jarvis )?{_SCREEN_NOUN})",
    r"(?:can you |could you )?show (?:yourself|your ?self)",
    rf"see (?:you|yourself|your {_SCREEN_NOUN}|the (?:jarvis )?{_SCREEN_NOUN})",      # "let's see your screen" (the opener "let's" is dropped)
    r"(?:come up|come on screen|come forward|come out|show up|pop up|appear|bring yourself up|wake up your screen|come on)",
    r"where(?:'s| is| are| did| have)(?: you| your (?:screen|display|face|dashboard)| the (?:jarvis )?(?:screen|dashboard)|"
    r" jarvis)(?: go| gone| went)?",
    r"are you (?:on screen|on the screen|there on screen)",
    rf"(?:open|show|bring up)(?: me)? (?:the )?(?:jarvis )?{_SCREEN_NOUN} (?:please|again)",
]


def parse_show_hud(t: str):
    t = normalise(t)
    if re.search(r"\bscreen ?saver\b", t):
        return None
    for pattern in _SHOW_HUD:
        if re.fullmatch(pattern, t):
            return Command("show_hud", tier=1)
    return None


# ------------------------------------------------------------------ the screen: what is on it, what it means, or its exact words
_PAGE = r"(?:screen|page|window|text|article|paragraph|message|email|mail|document|doc|post|note|pdf|chat|website|site|tab|conversation)"
_THIS = rf"(?:this|that|it|here|(?:this|that|the|my) {_PAGE}|what(?:'s| is) (?:on|in) (?:my |the |this )?{_PAGE}|the text on (?:my |the )?screen)"
_WHERE = r"(?:on|in) (?:my |the |this )?(?:screen|window|page|tab)"
_NOW = r"(?: right now| now| currently| at the moment)?"
_APPS = (r"(?:whats ?app|chrome|google chrome|the browser|browser|word|excel|powerpoint|notepad|spotify|claude|outlook|teams|slack|discord|"
         r"telegram|vs code|code|file explorer|explorer|youtube|gmail|mail|email|pdf|calculator|terminal|powershell|command prompt)")
_VERBATIM = re.compile(r"\b(?:word for word|exactly|verbatim|in full|the whole (?:text|thing|page|article|message)|every word|all of it|"
                       r"as it is written|read (?:out )?(?:the )?(?:text|article|paragraph|post|email|message)s? (?:aloud|out loud|to me))\b")
_SCREEN_DESCRIBE = [
    rf"what(?:'s| is| are) {_WHERE}{_NOW}",
    rf"what(?:'s| is) (?:going on|happening|up) {_WHERE}{_NOW}",
    rf"what am i (?:looking at|reading|seeing|viewing){_NOW}",                      # ("watching" is the now-playing question)
    rf"what does (?:this|it|that|the screen|my screen|this page|the page|this window) say{_NOW}(?: here| there)?",
    rf"what does it say (?:here|there|{_WHERE})",
    rf"what(?:'s| is) (?:written|it saying|this saying) (?:here|there|{_WHERE})",
    rf"(?:describe|explain|interpret|analy[sz]e|summari[sz]e|sum up|recap|read|look at|check|tell me about|tell me what(?:'s| is)|"
    rf"give me (?:a |the )?(?:summary|gist|overview) of) (?:whatever|everything|all|what)(?:'s| is)?(?: that's| that is)? {_WHERE}",
    rf"(?:describe|explain|interpret|analy[sz]e|summari[sz]e|sum up|recap|condense|shorten|read|check|look at|tell me about) {_THIS}{_NOW}(?: for me| to me)?",
    rf"(?:give|tell) me (?:a |the )?(?:quick |short |brief )?(?:summary|gist|tl ?dr|overview|recap) (?:of|for) {_THIS}",
    r"(?:give|tell) me the gist(?: of (?:it|this|that))?",
    rf"what(?:'s| is) (?:this|that|it|(?:this|that|the|my) {_PAGE}) (?:all )?about",
    r"tl ?dr(?: this| that| it)?",
    r"summari[sz]e(?: (?:it|this|that))?",
    r"read (?:it|this|that)(?: out)?(?: to me| aloud| out loud)?",
    r"read (?:out )?(?:the )?(?:text|words)(?: (?:on|from) (?:my |the )?screen)?",
    r"read (?:from )?(?:my |the )?screen(?: to me| aloud| out loud)?",
    r"what am i reading",
]
_SCREEN_APP = rf"(?:what(?:'s| is) (?:on|in)|read|summari[sz]e|describe|explain|interpret|check|look at|tell me about|what does) (?:my |the )?(?P<a>{_APPS})(?: window| app| page| tab| chat| say)?{_NOW}"


def parse_screen_read(t: str):
    """"what's on my screen", "read my screen", "summarise this page", "what's in WhatsApp": JARVIS describes what the window is about
    (mode describe). Only "word for word" and the like give the exact words (mode verbatim)."""
    t = re.sub(r"\bwhats app\b", "whatsapp", t)                       # (two words must not trip the "apps" filter below)
    t = re.sub(r"[,\s]+jarvis$", "", t)                                # ("what's in the terminal, Jarvis")
    if re.search(r"\b(?:news|headlines|market|weather|rest|window is|windows are|apps?|programs?)\b", t):
        return None
    if m := re.fullmatch(_SCREEN_APP, t):
        return Command("screen_read", {"mode": "describe", "app": m.group("a").replace("whats app", "whatsapp")})
    for pattern in _SCREEN_DESCRIBE:
        if re.fullmatch(pattern, t):
            return Command("screen_read", {"mode": "describe"})
    if m := re.fullmatch(r"[a-z]+,? (?P<rest>.+)", t):                  # one misheard word in front ("Dryers what's on my screen")
        if any(re.fullmatch(pattern, m.group("rest")) for pattern in _SCREEN_DESCRIBE[:3]):
            return Command("screen_read", {"mode": "describe"})
    if _VERBATIM.search(t) and re.search(rf"\b(?:read|say|speak)\b.*\b(?:{_THIS[3:-1]}|screen|page|text|it|this|that|article|email|message)\b", t):
        return Command("screen_read", {"mode": "verbatim"})
    return None


# ------------------------------------------------------------------ folders in File Explorer
_FOLDER_SYN = {"download": "downloads", "pics": "pictures", "photos": "pictures", "photo": "pictures", "pictures": "pictures",
               "docs": "documents", "document": "documents", "movies": "videos", "my computer": "this pc", "computer": "this pc"}
_KNOWN = (r"(?:pictures|picture|photos|photo|pics|documents|document|docs|downloads?|desktop|music|videos|video|movies|onedrive|"
          r"this pc|my computer|recycle bin|home|[a-z] drive|drive [a-z])")
_EXPLORER = r"(?:file explorer|windows explorer|explorer|files)"


def _folder_name(raw: str) -> str:
    name = re.sub(r"^(?:the|my|to|at|in|into)\s+", "", raw.strip())
    name = re.sub(r"^(?:the|my)\s+", "", name)
    name = re.sub(r"\s+(?:folder|directory|folders)$", "", name).strip()
    if m := re.fullmatch(r"drive ([a-z])", name):
        name = f"{m.group(1)} drive"
    return _FOLDER_SYN.get(name, name)


def parse_folder(t: str):
    """"open the pictures folder", "open downloads in file explorer", "open file explorer and go to documents",
    "take me to my downloads", "go to the c drive"."""
    verb = r"(?:open|show|go to|navigate to|take me to|bring up|launch|start|browse|view|look at|visit|display)(?: me)?(?: up)?"
    name = r"[a-z0-9:_.' -]+?"
    bad = {"the", "a", "file", "explorer", "it", "that", "there", "files", "file explorer", "windows explorer", ""}
    patterns = [
        # open file explorer and (open|go to) X   /   open file explorer to X   /   open explorer at X
        (rf"(?:open|launch|start|bring up)(?: the)? {_EXPLORER}(?: and| then)?(?: (?:open|go to|navigate to|show|to|at|in))? (?:the |my )?(?P<f>{name})(?: folder| directory)?(?: in it| there)?", False),
        # open X in/on file explorer
        (rf"{verb} (?:the |my )?(?P<f>{name})(?: folder| directory)? (?:in|on|with|using|from)(?: the)? {_EXPLORER}", False),
        # open the X folder
        (rf"{verb} (?:the |my )?(?P<f>{name})(?: folder| directory)(?: in (?:it|there))?", False),
        # open / go to / take me to X, only for the usual folder names (anything else could be a place or an app)
        (rf"{verb} (?:the |my |to )?(?P<f>{_KNOWN})(?: folder| directory)?", True),
    ]
    for pattern, known_only in patterns:
        if m := re.fullmatch(pattern, t):
            folder = _folder_name(m.group("f"))
            if not folder or folder in bad:
                continue
            if known_only and not re.fullmatch(_KNOWN, folder) and folder not in _FOLDER_SYN.values():
                continue
            return Command("open_folder", {"name": folder}, tier=1)
    return None


# ------------------------------------------------------------------ settings that are only ever read
_SETTINGS = [
    ("energy_saver", re.compile(r"\b(?:energy|battery|power) sav(?:er|ing|e)\b")),
    ("hotspot", re.compile(r"\b(?:hot ?spot|tethering)\b")),
    ("night_light", re.compile(r"\b(?:night ?light|blue ?light)\b")),
    ("airplane", re.compile(r"\b(?:air ?plane|aeroplane|flight) mode\b")),
    ("wifi", re.compile(r"\b(?:wi-?fi|wireless)\b")),
    ("internet", re.compile(r"\b(?:internet|online|network)\b")),
]
_CHANGE = re.compile(r"\b(?:turn|switch|put|set|enable|disable|toggle|start|stop|activate|deactivate)\b")
_ASKING = re.compile(r"^(?:is|are|am|do|does|which|what|what's|whats|check|tell me|how's|hows|can you (?:check|see|tell|read)|"
                     r"(?:okay|ok|alright|so|and) )|\bconnected\b|\bturned on\b|\bswitched on\b|\b(?:on|off) (?:right now|now)\b|\bworking\b|\benabled\b")


def parse_setting(t: str):
    """Questions about settings are answered (read-only). Changing them is politely declined."""
    for name, pattern in _SETTINGS:
        if pattern.search(t):
            if re.search(r"\b(?:news|weather|market|stock|search|open|provider|bill|plan|speed test)\b", t):
                return None
            if _CHANGE.search(t) and not _ASKING.search(t.replace("turned on", "").replace("switched on", "")):
                if name in ("wifi", "internet"):
                    return None                                         # "turn the wifi off": handled as not yet
                return Command("not_allowed", {"what": name})
            if _ASKING.search(t):
                which = bool(re.match(r"(?:which|what)\b", t) or re.search(r"\b(?:name|called)\b", t)) and not re.search(r"(?:is|are) (?:my |the )?\w+ (?:on|working|enabled)", t)
                return Command("setting", {"name": "wifi" if name == "internet" and which else name})
            return None
    return None


# ------------------------------------------------------------------ volume
_LEVEL_WORDS = {"max": 100, "maximum": 100, "full": 100, "the max": 100, "half": 50, "zero": 0, "minimum": 0, "min": 0, "nothing": 0}


def parse_volume(t: str):
    sound = r"(?:sound|audio|volume)"
    if re.search(r"\bunmute\b", t) or re.search(rf"\bturn on (?:the |my )?(?:sound|audio)\b|\b(?:sound|audio) on\b", t):
        return Command("volume", {"action": "unmute"}, tier=1)
    if re.search(r"\bmute\b", t) or re.search(rf"\bturn off (?:the |my )?(?:sound|audio)\b|\b(?:sound|audio) off\b|\bsilence the (?:sound|laptop)\b", t):
        return Command("volume", {"action": "mute"}, tier=1)
    mentions = re.search(r"\b(?:volume|sound|audio)\b", t)
    loudness = re.search(r"\bvolume\b", t)
    # A question, not an order: "what's my volume", "how loud is it", "how much is the volume", "check the volume level".
    if re.search(r"\b(?:volume|sound level|how loud)\b", t) and not re.search(
            r"\d|\b(?:up|down|louder|quieter|softer|increase|decrease|raise|lower|reduce|boost|crank|max|maximum|full|half|zero|"
            r"minimum|min|set|make|turn|put|change|news|weather|market|of a|of an|of the|sphere|cylinder|cone|cube|box|tank)\b", t) and re.search(
            r"\b(?:what|what's|whats|how|check|tell|current|level|status|is|are|show)\b", t):
        return Command("volume", {"action": "get"})
    if loudness and not re.search(r"\b(?:news|weather|market|of a|of the|sphere|cylinder|cone|cube)\b", t):
        if m := re.search(r"\bvolume (?:to |at |of |by )?(?:the )?(?P<w>max|maximum|full|half|zero|minimum|min)\b|"
                          r"\b(?P<w2>max|maximum|full|half|zero|minimum|min) volume\b|\bvolume to the (?P<w3>max)\b", t):
            word = m.group("w") or m.group("w2") or m.group("w3")
            return Command("volume", {"action": "set", "level": _LEVEL_WORDS[word]}, tier=1)
        if m := re.search(r"\bvolume (?:to |at |=)?\s*(\d{1,3})\b|\b(\d{1,3}) ?(?:%|percent)(?: volume)?\b|\bto (\d{1,3}) ?(?:%|percent)?\b", t):
            return Command("volume", {"action": "set", "level": int(m.group(1) or m.group(2) or m.group(3))}, tier=1)
    steps = 3 if re.search(r"\b(?:little|bit|slightly|touch|tad)\b", t) else 10 if re.search(r"\b(?:lot|much|way|max)\b", t) else 5
    if by := re.search(r"\bby (\d{1,3}) ?(?:points?|percent|%|percentage)?\b", t):             # "turn it down by 40 points"
        steps = max(1, min(25, round(int(by.group(1)) / 2)))
    up = r"\b(?:up|louder|increase|raise|higher|more|bump|crank|boost)\b"
    down = r"\b(?:down|quieter|softer|decrease|lower|reduce|less|drop)\b"
    if mentions or re.search(rf"\bturn (?:it|that|this|the music|the sound) (?:up|down)\b|\b(?:louder|quieter|softer)\b|\b(?:lower|raise) it\b|"
                             rf"\bcrank it up\b|\b(?:i )?can(?:'?t|not) hear(?: you)?\b|\bspeak up\b|\btoo (?:quiet|loud|low)\b|\bnot so loud\b", t):
        if re.search(r"\b(?:i )?can(?:'?t|not) hear(?: you)?\b|\bspeak up\b|\btoo (?:quiet|low)\b", t) or re.search(up, t) and not re.search(down, t):
            return Command("volume", {"action": "up", "steps": steps}, tier=1)
        if re.search(r"\btoo loud\b|\bnot so loud\b", t) or re.search(down, t):
            return Command("volume", {"action": "down", "steps": steps}, tier=1)
    return None


# ------------------------------------------------------------------ Wi-Fi on/off, joining a network, brightness
_WIFI = r"(?:wi-?fi|wi fi|wireless)"


def parse_wifi(t: str):
    """"turn off the wifi", "wifi on", "enable wifi", "connect to the Campus WiFi network", "switch to Home wifi"."""
    if not re.search(rf"\b{_WIFI}\b|\bnetwork\b", t):
        return None
    # joining a saved network: needs the word wifi or network, so "connect to my headphones" stays something else
    if m := re.fullmatch(rf"(?:connect|join|switch|change|go)(?: back)?(?: me)?(?: to| onto| on)? (?:the |my )?(?P<n>.+?)(?: {_WIFI})?(?: network| connection| hotspot)?", t):
        name = m.group("n").strip()
        if (re.search(rf"\b{_WIFI}\b|\bnetwork\b", t) and name and not re.search(
                r"\b(?:bluetooth|headphones|earphones|earbuds|airpods|speaker|device|printer|phone|internet|the internet|vpn)\b", name)
                and name not in ("wifi", "wi-fi", "the wifi", "network", "a network", "another network", "wireless")):
            name = re.sub(rf"^{_WIFI} ", "", name)
            return Command("wifi_connect", {"name": name}, tier=1)
    if re.fullmatch(rf"(?:my |the )?{_WIFI} (?:status|info|connection|state|details)(?: please)?|check (?:my |the )?{_WIFI}(?: please)?", t):
        return Command("setting", {"name": "wifi"})                     # "wifi status": the settings reader answers it
    if re.fullmatch(rf"(?:please )?(?:connect|reconnect|get me back on|get me on)(?: me)?(?: to| onto)? (?:the |my )?{_WIFI}(?: please)?", t):
        return Command("wifi", {"state": "on"}, tier=1)                 # "connect to wifi" (no network named): switch it on
    if re.search(r"\b(?:is|are|check|status|connected|which|what|am i|do i|name|called)\b", t) and not re.search(
            r"\b(?:turn|switch|put|enable|disable|start|stop|kill|activate|deactivate)\b", t):
        return None                                                      # a question: the settings reader answers it
    if re.search(rf"\b{_WIFI}\b", t):
        if re.search(r"\b(?:off|disable|deactivate|stop|kill|shut|disconnect)\b", t):
            return Command("wifi", {"state": "off"}, tier=1)
        if re.search(r"\b(?:on|enable|activate|start)\b", t):
            return Command("wifi", {"state": "on"}, tier=1)
    return None


_BRIGHT_LEVELS = {"max": 100, "maximum": 100, "full": 100, "half": 50, "minimum": 0, "min": 0, "lowest": 0, "highest": 100}


def parse_brightness(t: str):
    """"brightness to 50", "make it brighter", "dim the screen", "it's too dark", "what's the brightness"."""
    bright = re.search(r"\bbright(?:ness|er|en)?\b", t)
    dim = re.search(r"\b(?:dim|dimmer|dimmed|darker)\b", t)
    if not bright and not dim and not re.search(r"\b(?:screen|display) (?:is )?(?:too )?(?:dark|dim|bright)\b|\bit'?s too (?:dark|dim|bright)\b", t):
        return None
    if not (re.search(r"\bbrightness\b", t) or re.search(r"\b(?:screen|display|monitor|it)\b", t)
            or re.match(r"(?:dim|brighter|dimmer|brighten|darker)\b", t)
            or re.search(r"\b(?:make|turn|set|put|raise|lower|increase|decrease|reduce|dim|brighten)\b", t)):
        return None                                                   # "my brother is bright", "I like a bright room"
    steps = 2 if re.search(r"\b(?:little|bit|slightly|touch|tad)\b", t) else 5 if re.search(r"\b(?:lot|much|way)\b", t) else 3
    if re.search(r"\btoo (?:dark|dim)\b", t):
        return Command("brightness", {"action": "up", "steps": steps}, tier=1)
    if m := re.search(r"\bbrightness (?:to |at |of |=)?(?:the )?(?P<w>max|maximum|full|half|minimum|min|lowest|highest)\b|"
                      r"\b(?P<w2>max|maximum|full|half|minimum|min|lowest|highest) brightness\b", t):
        return Command("brightness", {"action": "set", "level": _BRIGHT_LEVELS[m.group("w") or m.group("w2")]}, tier=1)
    if m := re.search(r"\bbrightness (?:to |at |of |=)?\s*(\d{1,3})\b|\b(\d{1,3}) ?(?:%|percent)? ?brightness\b|\bto (\d{1,3}) ?(?:%|percent)\b", t):
        return Command("brightness", {"action": "set", "level": int(m.group(1) or m.group(2) or m.group(3))}, tier=1)
    if m := re.search(r"\b(?:up|increase|raise|higher|more) (?:the )?brightness (?:by )?(\d{1,3})\b|\bbrightness (?:up|down|by) (\d{1,3})\b", t):
        points = int(m.group(1) or m.group(2))
        return Command("brightness", {"action": "down" if re.search(r"\bdown\b|decrease|lower|reduce|less", t) else "up",
                                      "steps": max(1, round(points / 5))}, tier=1)
    if re.search(r"\b(?:what|how)\b.*\bbright(?:ness)?\b|\bbrightness (?:level|status)\b|\bcheck (?:the |my )?brightness\b", t) \
            and not re.search(r"\b(?:up|down|increase|decrease|raise|lower|reduce|make|set|turn)\b", t):
        return Command("brightness", {"action": "get"})
    if dim or re.search(r"\b(?:down|decrease|lower|reduce|less|lowering|too bright|dimmer|darker)\b", t) and not re.search(r"\b(?:up|increase|raise|higher|more|brighter)\b", t):
        return Command("brightness", {"action": "down", "steps": steps}, tier=1)
    if re.search(r"\b(?:up|increase|raise|higher|more|brighter|too dark|too dim)\b", t) or bright:
        return Command("brightness", {"action": "up", "steps": steps}, tier=1)
    return None


# ------------------------------------------------------------------ everything else in Phase 4
_CLOSE_VERB = (r"(?:close(?: down)?|quit|exit|end|kill|terminate|dismiss|get rid of|shut(?: down)?|turn off|stop)")
_THINGS = r"(?:apps?|applications?|programs?|windows?|tasks?|things|everything|processes)"
_FRONT = (r"(?:it|that|this|this one|that one|the window|this window|that window|the app|this app|that app|the program|this program|"
          r"that program|the current window|the current app|the front window|the front app|the active window|the active app|"
          r"the top window|the window in front|the app in front)")
_ALL_TARGET = (r"(?:all|everything|every ?thing|all of them|every one|all of it|all the things|all open things|"
               r"(?:all|every)(?: of)?(?: the| my| your)?(?: open| running| active| currently open)? ?(?:apps?|applications?|programs?|windows?|tasks?|processes))")


def _clean_app_name(raw: str) -> str:
    name = re.sub(r"^(?:both|either|the|my|this|that|a|an)\s+", "", raw.strip())
    name = re.sub(r"^(?:the|my)\s+", "", name)
    name = re.sub(r"\s+(?:app|application|program|window|windows|down|now|please)$", "", name).strip()
    return name


def parse_system(t: str):
    """Phase 4 commands: what is open, closing apps, laptop status, Bluetooth, locking, volume. None if not one."""
    t = normalise(t)
    # Bluetooth
    if re.search(r"\bbluetooth\b", t) and not re.match(r"(?:please )?(?:open|launch|show)\b", t):
        if re.search(r"\b(?:is|are|check|status|connected|state|working|enabled)\b", t) and not re.search(r"\b(?:turn|switch|put|enable|disable|start|stop|kill)\b", t):
            return Command("bluetooth", {"state": None})
        if re.search(r"\b(?:off|disable|deactivate|stop|kill|shut)\b", t):
            return Command("bluetooth", {"state": "off"}, tier=1)
        if re.search(r"\b(?:on|enable|activate|start)\b", t):
            return Command("bluetooth", {"state": "on"}, tier=1)
        return Command("bluetooth", {"state": None})
    # Locking is the only thing JARVIS does to the screen
    if t in ("lock", "lock please", "lock now", "lock it up"):
        return Command("screen", {"kind": "lock"}, tier=1)
    if re.search(r"\block\b", t) and re.search(r"\b(?:screen|laptop|computer|pc|system|windows|device|it|up|down)\b", t) and not re.search(r"\b(?:bike|door|file|folder|cell|lock in)\b", t) \
            or re.fullmatch(r"(?:secure|protect) (?:my |the |this )?(?:laptop|computer|pc|device|system)", t):
        return Command("screen", {"kind": "lock"}, tier=1)
    if re.search(r"\b(?:turn|switch) off (?:the |my |this )?(?:screen|display|monitor)\b|\b(?:screen|display) off\b|\bscreen ?saver\b|"
                 r"\b(?:sleep|hibernate) (?:the |my )?(?:screen|display)\b|\b(?:put|send) (?:the |my )?(?:screen|display) (?:to sleep|asleep)\b", t):
        return Command("not_allowed", {"what": "screen"})
    if wifi := parse_wifi(t):
        return wifi
    if brightness := parse_brightness(t):
        return brightness
    if setting := parse_setting(t):
        return setting
    if volume := parse_volume(t):
        return volume
    if re.search(r"\b(?:which|what)\b.*\b(?:video|song|track|music|playing|watching|listening)\b", t) and not re.search(r"\b(?:news|weather|market|stock)\b", t):
        return Command("windows", {"mode": "playing"})
    if re.search(r"\b(?:which|what)\b.*\b(?:window|app|program)\b.*\b(?:front|active|focus|top|using|looking at|up|showing|on screen|on my screen|in)\b|"
                 r"\bwhat am i (?:looking at|doing|working on)\b|\bwhat(?:'s| is) (?:on|in) (?:my |the )?(?:screen|front|foreground)\b|"
                 r"\b(?:which|what) (?:window|app|program) (?:am i )?(?:in|using)\b", t):
        return Command("windows", {"mode": "front"})
    if re.search(r"\b(?:how many|which|what|list|show|tell me)\b.*\bchrome\b.*\b(?:profiles?|windows?|accounts?)\b.*\b(?:open|running|opened|active|in use)\b|"
                 r"\bhow many (?:chrome )?profiles\b.*\b(?:open|running|opened|active|in use)\b|\bwhich (?:chrome )?profiles? (?:is|are) (?:open|running|in use|active)\b", t):
        return Command("windows", {"mode": "chrome"})
    if re.search(r"\b(?:what|which)\b.*\b(?:apps?|windows?|programs?|applications?)\b.*\b(?:open|running|opened)\b|"
                 r"\bwhat(?:'s| is| do i have| have i got| all is| all's)? ?(?:currently |now )?(?:open|running)\b|\bwhat am i running\b|"
                 r"\b(?:show|list|tell) (?:me )?(?:all )?(?:the |my )?(?:open |running )?(?:apps|windows|programs)\b|"
                 r"\b(?:show|tell) me what(?:'s| is) (?:open|running)\b|\bwhat are my (?:open|running) (?:apps|windows|programs)\b", t):
        return Command("windows", {"mode": "list"})
    # Closing: "close calculator", "quit chrome and zoom", "close everything", "turn off all the open apps and end all tasks"
    if re.search(rf"\b{_CLOSE_VERB}\b.*\b(?:all|every|everything)\b", t) and re.search(rf"\b{_THINGS}\b", t) \
            or re.fullmatch(rf"(?:please )?{_CLOSE_VERB} (?:down )?(?:all|everything|all of them)", t) \
            or re.search(r"\bend (?:all|every)(?: the| my)? (?:open )?(?:tasks?|apps?|programs?)\b", t):
        return Command("close_apps", {"names": [], "all": True}, tier=2)
    m = re.fullmatch(rf"(?:please )?(?P<verb>{_CLOSE_VERB})(?P<mid> down)? (?P<x>.+?)(?P<tail> down)?", t)
    if m and not (m.group("verb") == "stop" and not re.fullmatch(_ALL_TARGET, m.group("x"))):
        target = m.group("x").strip()
        if re.fullmatch(_FRONT, target):
            return Command("close_apps", {"names": [], "all": False, "front": True}, tier=1)
        if re.fullmatch(_ALL_TARGET, target):
            return Command("close_apps", {"names": [], "all": True}, tier=2)
        if not re.search(r"\b(?:jarvis|tab|tabs|door|conversation|chat|loop|deal|gap|laptop|computer|pc|machine|system|device|lights?|tv|fan|ac|music|sound|"
                         r"audio|volume|wifi|wi-fi|internet|screen|display|monitor|story|news|talking|listening|reading|speaking)\b", target):
            names = [_clean_app_name(n) for n in re.split(r",|\band\b|\bthen\b|\bplus\b|\bas well as\b|\balong with\b", target)]
            names = [n for n in names if n]
            if 0 < len(names) <= 4:
                return Command("close_apps", {"names": names, "all": False}, tier=1)
    # Laptop status (many wordings: "analyze my system", "is my laptop okay", "how healthy is my pc", "what's happening on my system")
    _DEVICE = r"(?:system|laptop|computer|pc|machine|device|notebook)"
    if re.search(rf"\b(?:analy[sz]e|analy[sz]is of|diagnose|diagnosis of|inspect|review|examine|audit|evaluate|assess|monitor|report on|"
                 rf"status of|health of|condition of|performance of|stats? (?:of|for|on)|overview of|summary of|summari[sz]e)(?: on)? (?:my |the |this )?{_DEVICE}\b|"
                 rf"\bhow (?:healthy|fast|slow|hot|busy|well) is (?:my |the )?{_DEVICE}\b|"
                 rf"\bis (?:my |the )?{_DEVICE} (?:ok|okay|fine|alright|all right|healthy|working|running (?:well|fine|ok|okay|slow)|slow|fine)\b|"
                 rf"\bwhat(?:'s| is) (?:happening|going on|up) (?:on|with|in) (?:my |the )?{_DEVICE}\b|"
                 rf"\bhow(?:'s| is| are) (?:things|everything) (?:on|with) (?:my |the )?{_DEVICE}\b|"
                 rf"\b{_DEVICE} (?:analysis|diagnostics?|overview|summary|vitals)\b|"
                 rf"\b(?:why is )?(?:my |the )?{_DEVICE} (?:is )?(?:so )?(?:slow|lagging|laggy|hanging|stuck|heating|hot|sluggish|freezing)\b", t) \
            and not re.search(r"\b(?:settings|volume|screen|brightness|wallpaper)\b", t):
        return Command("status", {"focus": "all"})
    if re.search(r"\bsystem (?:status|info|information|health|stats|report|check)\b|\bhow(?:'s| is) (?:my |the )?(?:laptop|computer|pc|system|machine)\b|"
                 r"\b(?:laptop|computer|pc) (?:status|health|performance)\b|\b(?:check|look at|test|scan) (?:on )?(?:my |the )(?:laptop|computer|pc|system|machine)\b|"
                 r"\b(?:tell me about|what about|info(?:rmation)? (?:on|about)|details (?:of|on|about)|give me|show me|what(?:'s| is)) (?:my |the )?(?:system|laptop|computer|pc|machine)\b(?! (?:settings|volume|screen))|"
                 r"^(?:my |the )?system$|\b(?:my|the) (?:system|laptop|computer|pc|machine)(?:'s)? (?:details|stats|state|condition|specs)\b", t):
        return Command("status", {"focus": "all"})
    thing = re.search(r"\b(?:storage|disk space|disk|hard (?:drive|disk)|ssd|drive space|ram|memory|cpu|processor|free space|space)\b", t)
    cue = re.search(r"\b(?:how much|how is|how are|how's|how full|how busy|how hard|check|look(?:ing)? at|what(?:'s| is)|show|tell me|any|is my|usage|"
                    r"free|left|status|full|using|performance)\b", t)
    if thing and cue:
        word = thing.group(0)
        if word == "space" and not re.search(r"\b(?:left|free|disk|laptop|computer|pc|drive|storage)\b", t):
            return None
        focus = ("storage" if re.search(r"storage|disk|drive|ssd|space", word) else "memory" if re.search(r"\bram\b|memory", word) else "cpu")
        return Command("status", {"focus": focus})
    return None
