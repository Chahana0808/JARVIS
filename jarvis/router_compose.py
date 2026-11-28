"""Understanding "write / send an email to X about / saying Y" in many wordings (the channel is part of the command, so WhatsApp and
Telegram can use the same parser later).

  compose   args: channel, who (a name, may be ""), kind ("topic": the model writes it from a subject | "text": her own words |
            None: she did not say what), content, profile (a Chrome profile she named, or None)
"""
import re

from .router import Command

_VERB = r"(?:write|send|draft|compose|prepare|create|type up|type|make|shoot|drop|fire off|put together|whip up)"
_FILLER = r"(?:(?:can|could|will|would) you |i (?:want|need|would like|'?d like) you to |i (?:want|need|would like) to |let'?s |please |go ahead and |now )*"
_KIND = r"(?:formal |short |quick |brief |polite |professional |detailed |long |small |nice |proper |good |new |fresh )*"
_MAIL = r"(?:e-?mail|mail|gmail(?: message)?)"
_TO = r"(?:to|for)"

_INFO = (r"(?:with |containing |including |giving (?:him |her |them )?|having |that (?:has|have|covers?|explains?|describes?) )"
         r"(?:an? |the )?(?:(?:good|great|decent|fair|large|big|nice|real|proper) (?:amount|deal) of |(?:lot|lots|plenty|loads) of |some |more |detailed |"
         r"full |complete |useful |interesting |enough |comprehensive |thorough |brief |short |quick |clear |simple )*"
         r"(?:information|info|details|facts|insights?|content|(?:explanation|summary|overview|description|breakdown|rundown|write-?up))"
         r"(?: (?:about|on|of|regarding|around|to explain))?")
_TOPIC = re.compile(r"\s(?:" + _INFO + r"|about|regarding|concerning|describing|explaining|on the topic of|on the subject of|on|covering|summari[sz]ing|"
                    r"discussing|detailing|outlining|introducing|with (?:the )?(?:topic|subject|title) (?:of )?|with details (?:of|on|about))\s+")
_TEXT = re.compile(r"\s(?:saying|sending|stating|mentioning|to inform(?: (?:him|her|them))?(?: that)?|informing(?: (?:him|her|them))?(?: that)?|telling (?:him|her|them)|to say|to tell (?:him|her|them)|informing (?:him|her|them)(?: that| about)?|"
                   r"letting (?:him|her|them) know|that|asking(?: (?:him|her|them))?|to ask(?: (?:him|her|them))?|inviting(?: (?:him|her|them))?|"
                   r"thanking(?: (?:him|her|them))?|apologi[sz]ing|wishing(?: (?:him|her|them))?|reminding(?: (?:him|her|them))?|requesting|"
                   r"to let (?:him|her|them) know)\b\s*")
_PROFILE = re.compile(r"\s(?:from|using|in|on|with|through|via|by)\s+(?:my |the )?(?P<p>[a-z0-9][a-z0-9 ]{0,24}?)\s+(?:chrome )?(?:profile|account)\s*$")

_FORMS = [re.compile(pattern) for pattern in (
    rf"{_FILLER}{_VERB} (?:an? |the |one |another )?{_KIND}{_MAIL}(?: message| draft)? {_TO} (?P<rest>.+)",
    rf"{_FILLER}{_VERB} (?P<rest>.+?) (?:an? |the )?{_KIND}{_MAIL}$",                       # "send Sam an email"  -> name only
    rf"{_FILLER}{_VERB} (?P<who>[a-z][a-z .'-]{{1,30}}?) (?:an? |the )?{_KIND}{_MAIL}(?: message| draft)?(?: (?P<rest2>.+))?",   # "send sam an email about x"
    rf"{_FILLER}(?:e-?mail|mail) (?P<rest>[a-z].+)",                                       # "email sam about x"
    rf"{_FILLER}(?:send|shoot|drop) (?:an? )?(?:quick )?{_MAIL} (?:message )?{_TO} (?P<rest>.+)",
    rf"{_FILLER}(?:i (?:want|need|would like) to|i'?d like to|let me|help me) (?:write|send|draft|compose) (?:an? )?{_KIND}{_MAIL} {_TO} (?P<rest>.+)",
)]
_NOT = re.compile(r"\b(?:my|the|any|new|unread|latest|recent|all|your) (?:e-?mails?|inbox|mails?)\b.*\b(?:read|check|show|open|how many|unread|count|summari[sz]e)\b|"
                  r"^(?:read|check|show|open|how many|summari[sz]e|any)\b")


_LONG = re.compile(r"\b(?:good amount|great deal|lot of|lots of|plenty of|loads of|detailed|in detail|in depth|in-depth|comprehensive|thorough|"
                   r"elaborate|extensive|full|complete|long|lengthy|more information|more details|a lot)\b")
_LEAD_INFO = re.compile(r"^(?:(?:and )?(?:also )?)(?:(?:an? )?(?:(?:good|great|decent|fair|large|nice|real) (?:amount|deal) of |lot of |lots of |"
                        r"plenty of |some |more |detailed |full |complete )*(?:information|info|details|facts|insights?|an explanation|a summary|"
                        r"an overview|a description)\s+)?(?:about|on|of|regarding|around|to explain)\s+")


def depth_and_topic(raw: str) -> tuple[str, str]:
    """("long" | "normal", the subject): 'a good amount of information on how ai works' -> ("long", 'how ai works')."""
    depth = "long" if _LONG.search(raw) else "normal"
    topic = raw.strip()
    for _ in range(3):
        cleaned = _LEAD_INFO.sub("", topic).strip()
        if cleaned == topic:
            break
        topic = cleaned
    return depth, topic or raw.strip()


def _split(rest: str) -> tuple[str, str | None, str]:
    """"sam about how ai is changing the world" -> ("sam", "topic", "how ai is changing the world")."""
    topic, text = _TOPIC.search(" " + rest), _TEXT.search(" " + rest)
    hits = [(m.start(), kind, m) for kind, m in (("topic", topic), ("text", text)) if m]
    if not hits:
        return rest.strip(), None, ""
    start, kind, m = min(hits, key=lambda h: h[0])
    who = (" " + rest)[:start].strip()
    content = (" " + rest)[m.end():].strip()
    if kind == "text" and re.match(r"(?:asking|to ask|inviting|thanking|apologi|wishing|reminding|requesting)", m.group(0).strip()):
        content = (m.group(0).strip() + " " + content).strip()         # keep the verb: "asking him if he is free"
    return who, kind, content


# ---- a chat message (WhatsApp) that the model should WRITE from a subject. Only clearly generative wordings count: "tell Sam I'll be
# late" and "send a message to Sam about the notes" keep typing her own words, exactly as before.
_CHAT = r"(?:whatsapp(?: message| msg| text)?|message|msg|text|dm)"
_CHAT_FORMS = [re.compile(pattern) for pattern in (
    rf"{_FILLER}{_VERB} (?:an? |the |one |another )?{_KIND}{_CHAT} {_TO} (?P<rest>.+)",
    rf"{_FILLER}(?:whatsapp|message|text|dm) (?P<rest>[a-z].+)",
)]
_CHAT_TOPIC = re.compile(r"\s(?:" + _INFO + r"|describing|explaining|summari[sz]ing|outlining|detailing|regarding|on the topic of|and (?:explain|describe|summari[sz]e)|"
                         r"about (?=(?:how|why|what|when|where|who|which)\b))\s*")


def _parse_chat(t: str) -> Command | None:
    if re.search(r"\b(?:e-?mail|mail|gmail|telegram|instagram|signal)\b", t):
        return None
    for form in _CHAT_FORMS:
        m = form.fullmatch(t)
        if not m:
            continue
        rest = m.group("rest")
        profile = None
        if pm := _PROFILE.search(" " + rest):
            profile, rest = pm.group("p").strip(), (" " + rest)[:pm.start()].strip()
        hit = _CHAT_TOPIC.search(" " + rest)
        if not hit or _TEXT.search(" " + rest[:max(hit.start() - 1, 0)]):
            continue
        who = (" " + rest)[:hit.start()].strip()
        content = (" " + rest)[hit.end():].strip()
        who = re.sub(r"^(?:my |our |the )", "", who).strip()
        if not who or not content or len(who.split()) > 4 or re.search(r"\b(?:an?|the|this|that|it)\b$", who):
            continue
        depth, content = depth_and_topic(content)
        if _LONG.search(rest):
            depth = "long"
        return Command("compose", {"channel": "whatsapp", "who": who, "kind": "topic", "content": content, "profile": None, "depth": depth}, tier=2)
    return None


_NO_WHO = re.compile(
    rf"{_FILLER}(?:{_VERB}) (?:an? |the |one )?{_KIND}{_MAIL}(?: message| draft)? "
    r"(?P<rest>(?:that|saying|stating|about|regarding|on|for|telling|informing|asking|to say|to inform|explaining|describing|"
    r"mentioning|requesting|applying for|for (?:a |my )?leave)\b.+)")
_SIGN = re.compile(r"(?:please )?(?:sign|end|close) (?:off )?(?:all )?(?:my |the )?(?:e-?mails?|mails?)? ?(?:as|with)(?: the name| my name as)? "
                   r"(?P<n>[a-z][a-z .'-]{1,40})|(?:my name (?:is|for e-?mails? is)|use the name) (?P<n2>[a-z][a-z .'-]{1,40}) (?:for|in|on) (?:my )?e-?mails?")


def _contact_split(rest: str):
    """No 'about' / 'saying' in "send an email to priya i will be late": a name from her contacts file at the start is the person."""
    try:
        from .compose import Contacts

        contacts = Contacts()
    except Exception:
        return None
    words = rest.split()
    for size in (3, 2, 1):
        head = " ".join(words[:size])
        if len(words) > size and len(head) >= 3 and contacts.find(head)[0]:
            return head, " ".join(words[size:])
    return None


def parse(t: str) -> Command | None:
    t = re.sub(r"[,\s]+jarvis$", "", t.strip())
    if not re.search(r"\b(?:e-?mails?|mails?|gmail)\b", t):
        return _parse_chat(t)
    if _NOT.search(t):
        return None
    if m := _SIGN.fullmatch(t):
        return Command("mail_sign", {"name": (m.group("n") or m.group("n2")).strip()}, tier=1)
    if re.search(r"\b(?:whatsapp|telegram|instagram|signal)\b", t):
        return None
    for form in _FORMS:
        m = form.fullmatch(t)
        if not m:
            continue
        groups = m.groupdict()
        rest = groups.get("rest") or ""
        if groups.get("who") and groups["who"].strip() in ("the", "this", "that", "it", "my", "a", "an", "your", "our"):
            continue                                                  # "make the email shorter" is a change, not an email to "the"
        if groups.get("who"):                                         # "send sam an email about x"
            rest = groups["who"] + (" " + groups["rest2"] if groups.get("rest2") else "")
        profile = None
        if pm := _PROFILE.search(" " + rest):
            profile, rest = pm.group("p").strip(), (" " + rest)[:pm.start()].strip()
        who, kind, content = _split(rest.strip())
        depth, topic = depth_and_topic(content) if kind == "topic" else ("normal", content)
        if kind == "topic" and _LONG.search(rest):
            depth = "long"
        content = topic
        who = re.sub(r"^(?:my |our |the )", "", who).strip()
        if kind is None and len(who.split()) > 4 and (split := _contact_split(who)):
            who, kind, content = split[0], "text", split[1]                # "send an email to priya i will be late tomorrow"
        if not who or len(who.split()) > 4 or re.search(r"\b(?:an?|the|this|that|it)\b$", who):
            continue
        if kind and not content:
            kind = None
        return Command("compose", {"channel": "email", "who": who, "kind": kind, "content": content, "profile": profile, "depth": depth}, tier=2)
    if m := _NO_WHO.fullmatch(t):                                       # "draft an email that I will be on leave ...": for whom? (asked)
        _who, kind, content = _split("x " + m.group("rest"))
        if not kind:
            kind, content = "text", m.group("rest")
        if kind == "topic":
            depth, content = depth_and_topic(content)
        else:
            depth = "normal"
        return Command("compose", {"channel": "email", "who": "", "kind": kind, "content": content, "profile": None, "depth": depth}, tier=2)
    return None
