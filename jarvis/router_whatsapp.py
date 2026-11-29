"""Understanding WhatsApp sentences in many wordings (C's rule: every feature has aliases).

The functions take the cleaned, lower-case sentence from router.clean() and return a Command or None:

  wa_summary   "analyse my WhatsApp", "how many unread messages do I have", "who messaged me", "WhatsApp analytics"
  wa_read      "read Sam's messages", "what did Sam say"            args: who (a name, or None = the chat just talked about)
  wa_reply     "tell Sam I'll do it later", "message Sam that ..."  args: who + text, or rest ("sam i'll do it later"; the chat
               list decides where the name ends), or just text when it is "tell him ..." (the chat just talked about)

`parse` is for sentences that are clearly about WhatsApp. `parse_contextual` also accepts the short forms that only make sense
right after he has talked about WhatsApp ("what does he want", "tell him I'll do it later", "read them", "next one").
"""
import re

from .router import Command

_WA = r"whatsapp"
_PEOPLE = r"(?:people|persons|contacts|friends|chats|groups|senders)"
_NOT_WA = re.compile(r"\b(?:e-?mail|emails|mail|gmail|inbox zero|news|weather|market|stocks?|calendar)\b")
_MSG = r"(?:messages?|msgs?|texts?|chats?|dms?|conversations?|notifications?)"
_FILL = r"(?:the|my|all|all my|all the|any|some|an?)"


def _fold(t: str) -> str:
    """"whats app", "what's app", "watsapp" -> "whatsapp" ("what app am i using" is not WhatsApp); his name at the end is dropped."""
    return re.sub(r"[,\s]+jarvis$", "", re.sub(r"\bwhat(?:'s|s) ?app\b|\bwatsapp\b", _WA, t))


# ------------------------------------------------------------------ the overview
_V = (r"(?:analy[sz]e|analy[sz]ing|summari[sz]e|sum up|check|scan|review|go through|look (?:at|through|into)|read|tell me about|"
      r"show me|show|open and (?:summari[sz]e|analy[sz]e|check)|brief me on|catch me up on|update me on|inspect|examine|explain|describe|"
      r"get me|pull up|give me a look at)")
_SUMMARY_WA = [
    rf"{_V} {_FILL}? ?{_WA}(?: screen| chats?| chat list| messages| inbox| notifications| account| unread(?: messages| chats)?| overview| "
    rf"analytics| summary| stats| status| list| window| app)?",
    rf"(?:what(?:'s| is| all is| all's)|what are) (?:in|on|new in|new on|up (?:in|on)|happening (?:in|on)|going on (?:in|on)|there (?:in|on)) "
    rf"{_FILL}? ?{_WA}(?: screen| chats?| window| app)?",
    rf"what (?:does|do|did|has|have) {_FILL}? ?{_WA}(?: screen| chats?| inbox| window| app)? (?:have|contain|show|say|look like|got|got for me|"
    rf"say about me)",
    rf"what (?:do|did|have) i (?:have|got|get|missed|miss) (?:in|on) {_FILL}? ?{_WA}(?: screen| chats?)?",
    rf"(?:give me|show me|get me|i want|i need|i would like|i'd like|can i get|can i have|let me see|let's see|let me have|run|do|make|prepare|"
    rf"generate|create)(?: me)? {_FILL}? ?(?:quick |short |brief )?(?:{_WA} )?(?:analytics|analysis|summary|overview|report|rundown|stats|"
    rf"statistics|status|update|insights?|breakdown|digest|recap|snapshot)(?: (?:of|on|for|from|about|in))?(?: {_FILL})?(?: {_WA})?"
    rf"(?: screen| chats?| messages| inbox| notifications)?",
    rf"{_WA} (?:analytics|analysis|summary|overview|report|rundown|stats|statistics|status|update|insights?|breakdown|digest|recap|"
    rf"inbox|unread|unread messages|unread chats|messages|notifications|chats|screen)",
    rf"(?:any|do i have any|have i got any|are there any|is there any) (?:new |unread |missed |pending )?(?:{_WA} )?{_MSG}(?: on {_WA})?",
    rf"(?:any|anything|something) (?:new|important|interesting|urgent) (?:on|in) {_FILL}? ?{_WA}",
    rf"(?:am i|have i|do i) (?:missing|missed|got|have) (?:anything|something|any messages)(?: (?:on|in) {_WA})?",
]
_UA = r"(?:unread|new|pending|missed|waiting|unseen|unanswered)"
_TAIL = r"(?: (?:today|right now|so far|lately|recently|on whatsapp|in whatsapp|in total|altogether|in all|waiting|pending|for me))*"
_UNREAD_Q = [
    # how many ...
    rf"(?:from )?how many (?:{_UA} )?(?:{_PEOPLE}|{_MSG}) (?:do i have|have i got|did i get|did i miss|have i missed|are there|are waiting|"
    rf"are pending|are unread|have messaged me|have texted me|have written to me|have sent me (?:messages|texts)|messaged me|texted me|wrote to me)"
    rf"(?: (?:{_UA}|messages|chats|texts|from|from them))*{_TAIL}",
    rf"(?:from )?how many (?:people|persons|contacts|friends|chats|groups|senders) (?:do i have|have i got|did i get) (?:{_UA} )?{_MSG}(?: from)?{_TAIL}",
    rf"how many (?:{_UA} )?{_MSG} (?:do i have|have i got|did i get|did i miss|are there|are waiting|are pending)"
    rf"(?: (?:from how many (?:people|persons|contacts|friends|chats|groups|senders)|from))*{_TAIL}",
    rf"(?:what(?:'s| is| are)(?: the)?|tell me the|give me the|show me the) (?:number|count|total)(?: of)? (?:{_UA} )?{_MSG}(?: (?:i have|i got))?{_TAIL}",
    # who ...
    rf"who (?:all )?(?:has |have |had |is |was |else |all |just )?(?:been )?(?:messaged|messaging|texted|texting|written|writing|wrote|pinged|pinging|"
    rf"sent|sending|dm'?d|called|calling|trying to reach|looking for)(?: me)?(?: (?:a message|messages|a text|texts|to me))?{_TAIL}"
    rf"(?: (?:since morning|since yesterday|while i was away|while i was gone))?",
    rf"(?:who|which (?:people|persons|contacts|friends|chats|groups|ones)) (?:do i have|have i got|did i get|am i missing) (?:{_UA} )?{_MSG}(?: from)?{_TAIL}",
    rf"from (?:who|whom|which (?:people|persons|contacts|friends|chats|groups)|how many (?:people|persons|contacts|friends|chats|groups|senders)) "
    rf"(?:do i have|have i got|did i get|are there)(?: any)? (?:{_UA} )?{_MSG}{_TAIL}",
    rf"(?:did |has |have )?(?:anyone|anybody|someone|somebody)(?: (?:has|have|just))? (?:messaged|texted|written|wrote|pinged|messaging|texting|"
    rf"sent me|message|text|ping)(?: me)?{_TAIL}",
    rf"how many (?:people|persons|contacts|friends|chats|groups|senders) (?:have|has|had) (?:{_UA} )?(?:{_MSG}|messaged me|texted me|written to me)"
    rf"(?: for me)?{_TAIL}",
    rf"(?:tell me|let me know|show me|i want to know|i need to know|i'd like to know|can you tell me)(?: how many| the number of| the count of| the total of) "
    rf"(?:{_UA} )?(?:{_PEOPLE}|{_MSG})(?: (?:do i have|have i got|i have|i got|are there|are waiting|are pending))?{_TAIL}",
    # list / show
    rf"(?:show|list|tell|give|read|check|display|get|count)(?: me)?(?: {_FILL})? ?(?:my )?{_UA} (?:whatsapp )?(?:{_MSG}|{_PEOPLE})"
    rf"(?: (?:on|in) whatsapp)?(?: list| summary| overview| count)?",
    rf"(?:{_FILL} )?{_UA} (?:whatsapp )?(?:{_MSG}|{_PEOPLE})(?: (?:on|in) whatsapp)?",
    rf"(?:do i have|have i got|are there|is there|got) (?:any |some )?{_UA}(?: {_MSG}| {_PEOPLE})?(?: (?:on|in) whatsapp)?",
    rf"(?:do i have|have i got|are there|is there) (?:any|some) {_MSG}{_TAIL}",
    rf"(?:check|read|show|open|scan|look at|go through|summari[sz]e|analy[sz]e|list)(?: me)? {_FILL}? ?(?:my )?(?:messages|chats|texts|dms|inbox|notifications)",
    rf"(?:am i|have i) (?:missing|missed) (?:any |some )?{_MSG}",
]


def parse_summary(t: str) -> Command | None:
    t = _fold(t)
    if _NOT_WA.search(t):
        return None
    t = re.sub(r"\s+(?:please|now|for me|right now|today)$", "", t)
    if _WA in t:
        for pattern in _SUMMARY_WA:
            if re.fullmatch(pattern, t):
                return Command("wa_summary")
    for pattern in _UNREAD_Q:
        if re.fullmatch(pattern, t):
            return Command("wa_summary")
    return None


# ------------------------------------------------------------------ reading a chat
_WHO = r"(?P<who>[a-z][a-z0-9 .'-]{0,30}?)"
_POSS = r"(?:'s|’s| s)?"
_READ_NAMED = [
    rf"(?:read|open|show|get|pull up|play|check|go to|go into|see|let me hear|tell me)(?: me)?(?: out)?(?: {_FILL})? ?(?:unread |new )?{_MSG}"
    rf" (?:from|of|by|with|between me and|i got from|i have from) {_WHO}(?: (?:on|in) {_WA})?(?: out loud| aloud| to me)?",
    rf"(?:read|open|show|get|pull up|play|check|go to|go into|see|let me hear)(?: me)?(?: out)? {_WHO}{_POSS} (?:unread |new )?{_MSG}"
    rf"(?: (?:on|in) {_WA})?(?: out loud| aloud| to me)?",
    rf"(?:read|open|show|get|pull up|check|go to|go into) {_FILL}? ?{_WA} {_MSG} (?:from|of|by|with) {_WHO}(?: out loud| aloud| to me)?",
    rf"(?:read|open|show|go to|pull up)(?: me)? {_WHO}{_POSS} {_WA}(?: {_MSG})?",
    rf"(?:open|show|go to|pull up) (?:my )?(?:{_WA} )?chat (?:with|of|from) {_WHO}",
    rf"(?:open|show|go to|pull up) {_WHO}{_POSS} (?:chat|conversation)",
]
_GIST_NAMED = [
    rf"(?:summari[sz]e|sum up|give me the gist of|what(?:'s| is) the gist of|brief me on|analy[sz]e|explain|interpret) {_WHO}{_POSS} "
    rf"(?:unread |new )?{_MSG}(?: (?:on|in) {_WA})?",
    rf"(?:summari[sz]e|sum up|give me the gist of|brief me on|analy[sz]e|interpret) (?:the )?(?:chat|conversation|messages?) "
    rf"(?:with|from|of|by) {_WHO}(?: (?:on|in) {_WA})?",
]


def _who(m: re.Match) -> str | None:
    who = (m.group("who") or "").strip(" '")
    if re.search(r"\b(?:and|then|start|begin|create|search|new|for)\b", who):          # "open claude and start a new chat" is not a chat called that
        return None
    return None if not who or who in ("me", "my", "the", "all", "any", "unread", "new", "whatsapp", "his", "her", "their", "your", "our",
                                       "these", "those", "this", "that", "it", "them", "him", "next", "last") else who


def parse_read(t: str) -> Command | None:
    t = _fold(t)
    if _NOT_WA.search(t):
        return None
    for pattern in _READ_NAMED:
        if m := re.fullmatch(pattern, t):
            who = _who(m)
            if who:
                return Command("wa_read", {"who": who, "mode": "read"})
    for pattern in _GIST_NAMED:
        if m := re.fullmatch(pattern, t):
            who = _who(m)
            if who:
                return Command("wa_read", {"who": who, "mode": "gist"})
    return None


# ------------------------------------------------------------------ writing a reply
_NOT_A_NAME = {"me", "myself", "us", "him", "her", "them", "it", "jarvis", "everyone", "everybody", "something", "anything", "a", "the", "that"}
_DELIM = re.compile(r"^(?P<who>.+?)\s+(?:that|saying|says|to say|and say|and tell (?:him|her|them)|with|telling (?:him|her|them))\s+(?P<text>.+)$")
_ON_WA = re.compile(r"\s+(?:on|in|via|through|using|over) whatsapp\b")
_REPLY_VERBS = [
    r"(?:message|text|whatsapp|ping|dm|msg|drop a message to|drop a line to|send a message to|send a whatsapp to|send a text to|send a msg to|"
    r"send an? (?:quick )?(?:message|text|whatsapp|msg) to|shoot a message to|shoot a text to|write to|write a message to|"
    r"write a text to|message back|reply to|respond to|get back to|text back|write back to|let|tell)"
    r"\s+(?P<rest>.+)",
    r"send\s+(?P<rest>(?!(?:it|that|this|the message|the reply|the text|message|now|please)\b).+?\s+(?:a|an)\s+(?:quick |short )?"
    r"(?:whatsapp |text )?(?:message|msg|text|whatsapp|dm)\b.*)",
]
_STOP_FIRST = {"the", "a", "an", "me", "us", "him", "her", "them", "it", "that", "this", "my", "your", "our", "what", "when", "where", "why",
               "how", "who", "about", "something", "anything", "everyone", "everybody", "jarvis", "if", "whether", "to", "time", "weather",
               "news", "date", "joke", "story", "yourself", "myself", "back", "later", "now", "today", "tomorrow", "please", "i", "am", "is", "are", "was", "were", "do", "does", "did",
               "can", "could", "will", "would", "should", "has", "have", "had", "open", "close", "show", "play", "stop"}


def _split_reply(rest: str) -> dict | None:
    rest = _ON_WA.sub("", rest).strip()
    rest = re.sub(r"^(?:a|an) (?:quick |short )?(?:message|msg|text|whatsapp|dm) ", "", rest)
    m = re.match(r"^(?P<who>.+?)\s+(?:a|an)\s+(?:quick |short )?(?:whatsapp |text )?(?:message|msg|text|whatsapp|dm)\s*(?:saying|that|to say|:|,|-)?\s*(?P<text>.+)$", rest)
    if m:                                                           # "send sam a message saying hello"
        who, text = m.group("who"), m.group("text")
    elif m := re.match(r"^(?P<who>.+?) know(?: that)? (?P<text>.+)$", rest):      # "let sam know i'll be late"
        who, text = m.group("who"), m.group("text")
    elif m := _DELIM.match(rest):
        who, text = m.group("who"), m.group("text")
    else:
        words = rest.split()
        if not words or words[0] in _STOP_FIRST:
            return None
        if len(words) == 1:                                          # "write a message to sam": just a name, the text comes next
            return {"who": words[0], "text": None}
        return {"rest": rest}                                        # the chat list will say where the name ends (or it is all a name)
    who = re.sub(r"\s+know$", "", who.strip())
    if not who or who in _NOT_A_NAME or who.split()[0] in _STOP_FIRST or len(who.split()) > 3 or not text.strip():
        return None
    return {"who": who, "text": text.strip()}


def parse_reply(t: str) -> Command | None:
    t = _fold(t)
    if _NOT_WA.search(t):
        return None
    for pattern in _REPLY_VERBS:
        if m := re.fullmatch(pattern, t):
            rest = m.group("rest")
            if re.match(r"^(?:me|myself|us|him|her|them|it|that|this|jarvis|everyone|everybody)\b", rest):
                continue
            if re.match(r"^(?:to )?(?:me|myself)\b", rest):
                continue
            args = _split_reply(re.sub(r"^to\s+", "", rest))
            if args:
                if "rest" in args and re.match(r"(?:send|write|drop|shoot)\b.{0,25}?\b(?:message|text|whatsapp|msg|line) to\b", t):
                    args["explicit"] = True            # "send a message to <name>": what follows is a name, not the message itself
                return Command("wa_reply", args, tier=2)
    return None


# ------------------------------------------------------------------ short forms right after he has talked about WhatsApp
_HE = r"(?:he|she|they|sam)"
_IT = r"(?:it|that|them|those|these|his|her|their|the)"
_CONTEXT_READ = [
    rf"(?:what|what's|whats)(?: does| did| is| was| has| had| do| are| were)? (?:he|she|they)(?: just)? (?:want|wants|say|says|said|send|sent|"
    rf"write|wrote|text|texted|message|messaged|ask|asked|saying|writing|mean|meant|need|needs|wanting)(?: to me| me| now)?",
    rf"(?:read|play)(?: me)?(?: out)? {_IT}(?: new| unread)?(?: message| messages| text| texts| chat| one| ones)?(?: out| aloud| to me| out loud)?",
    rf"(?:yes |yeah |ok |okay |sure |please )?(?:read|play) (?:them|those|these|all|everything|all of them|all of it|the messages|"
    rf"the unread ones|the unread messages|the new ones)(?: out| aloud| to me| out loud)*(?: please)?",
    r"(?:what|what's|whats)(?: does| did| do| is| was| are| were)? (?:the|that|this|his|her|their) (?:new |unread )?(?:message|messages|text|texts|chat)(?: say| says| said)?",
    rf"(?:what|what's|whats) (?:does|did|is|was|has|had) (?P<who>[a-z][a-z0-9 .'-]{{0,24}}?) (?:want|wants|say|says|said|send|sent|write|wrote|"
    rf"text|texted|message|messaged|ask|asked|saying|writing|mean|meant|need|needs)(?: to me| me| now)?",
    rf"(?:read|open|show|play) (?P<who2>[a-z][a-z0-9 .'-]{{0,24}}?)(?:'s|’s) ?(?:unread |new )?(?:messages?|texts?|chat|one|ones)?(?: out| aloud| to me)?",
    rf"(?:read|open|show|play|check) (?:the )?(?:unread |new )?(?:messages?|texts?|chat) (?:from|of|by) (?P<who3>[a-z][a-z0-9 .'-]{{0,24}}?)(?: out| aloud| to me)?",
    r"(?:and |ok |okay |then )?(?:the |read the |read |go to the |show the |what about the |how about the |now the )?next(?: one| chat| person| group| message| messages)?(?: please)?",
    r"(?:read|check|open|go to|show) (?:the )?(?:next|second|third|first) (?:one|chat|person|group)",
]
_CONTEXT_GIST = [
    rf"(?:summari[sz]e|sum up|give me the gist of|what(?:'s| is) the gist of|brief me on|analy[sz]e|interpret|explain)(?: {_IT})?(?: (?:new |unread )?"
    rf"(?:message|messages|chat|conversation))?",
    rf"what(?:'s| is) (?:it|that|this|the chat|the conversation|the message|the messages) (?:all )?about",
    r"(?:give me|tell me) (?:the )?(?:gist|summary)",
]
_CONTEXT_REPLY = [
    rf"(?:tell|text|message|whatsapp|ping|answer|reply to|respond to|write to|let)\s+(?:him|her|them)(?: know)?(?: that| to say| saying)?\s+(?P<text>.+)",
    rf"(?:reply|respond|answer|write back|text back|message back|get back)(?: to (?:him|her|them))?(?: back)?(?: with| saying| that| and say| and tell (?:him|her|them))\s+(?P<text>.+)",
    rf"(?:reply|respond|answer|write back|text back|message back)\s+(?P<text>(?!(?:to |with |saying |that |him|her|them)).{{6,}})",
    rf"(?:say|type|write|put)(?: back)?(?: to (?:him|her|them))?\s+(?P<text>.+?)(?: (?:to (?:him|her|them)|in (?:the )?(?:chat|reply)|as (?:a |the )?reply))?",
    rf"(?:send|shoot|drop)(?: (?:him|her|them))?(?: a| an)? (?:quick |short )?(?:message|reply|text|whatsapp|msg|line)(?: back)?(?: saying| that| with| to say|:)?\s+(?P<text>.+)",
]
_NOT_TEXT = re.compile(r"^(?:it|that|this|the message|the reply|the text|message|now|please|yes|no|ok|okay|hello|hi|jarvis|something|anything|"
                       r"the weather|the news|the time|the date)$")


def parse_contextual(t: str) -> Command | None:
    """Short forms for right after WhatsApp was talked about (the engine only tries these while that is fresh)."""
    t = _fold(t)
    if _NOT_WA.search(t) and _WA not in t:
        return None
    if named := parse_reply(t):                                      # "write a message to sam on whatsapp" is about Sam, not "a message to sam"
        return Command(named.intent, named.args, tier=named.tier, source="context")
    for pattern in _CONTEXT_REPLY:
        if m := re.fullmatch(pattern, t):
            text = m.group("text").strip()
            text = re.sub(r"^(?:a |the |new )*(?:message|reply|text|whatsapp|msg)(?: saying| that| with| to say)?\s+", "", text)
            text = re.sub(r"\s+(?:on|in) whatsapp$", "", text)
            text = re.sub(r"\s+(?:to|for) (?:him|her|them)$", "", text).strip()
            if not text or _NOT_TEXT.match(text) or len(text.split()) < 2 and text not in ("ok", "okay", "yes", "no", "thanks", "sure"):
                continue
            if _NOT_TEXT.match(text):
                continue
            return Command("wa_reply", {"who": None, "text": text}, tier=2, source="context")
    for pattern in _CONTEXT_READ:
        if m := re.fullmatch(pattern, t):
            gd = m.groupdict()
            who = gd.get("who") or gd.get("who2") or gd.get("who3")
            if who and who.strip() in ("he", "she", "they", "it", "the", "that", "this", "them", "him", "her", "me", "my", "next", "last"):
                who = None
            if re.fullmatch(r".*\bnext\b.*", t) and not who:
                return Command("wa_read", {"who": "next", "mode": "read"}, source="context")
            return Command("wa_read", {"who": who.strip() if who else None, "mode": "read"}, source="context")
    for pattern in _CONTEXT_GIST:
        if re.fullmatch(pattern, t):
            return Command("wa_read", {"who": None, "mode": "gist"}, source="context")
    if named := parse_reply(t):
        return Command(named.intent, named.args, tier=named.tier, source="context")
    return None


def parse(t: str) -> Command | None:
    """Sentences that are plainly about WhatsApp: the overview, reading a named chat, writing to a named person."""
    if re.fullmatch(r"(?:whats ?app|whatsapp) (?:updates?|summary|status|overview|report|news)(?: please)?|"
                    r"how many (?:unread |new )?(?:messages|texts|chats)(?: do i have| have i got| are there| are unread)?(?: please)?|"
                    r"(?:any|do i have any|have i got any) (?:unread|new) (?:messages|texts)(?: please)?", t):
        return Command("wa_summary", {})                   # (WhatsApp is her only messaging app here; email is "check my email")
    return parse_summary(t) or parse_read(t) or parse_reply(t)
