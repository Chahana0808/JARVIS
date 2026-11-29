"""Writing and sending a message, the same way for every channel (email now; WhatsApp and Telegram plug in later).

The core is channel-free: it knows people (contacts), keeps ONE draft in memory so it can be changed later ("also mention X",
"make it shorter", "I do not want that part"), and understands how she asks for changes. A channel adapter (skills/email.py for Gmail)
only knows how to open the draft and send it. The engine joins the two and keeps the spoken yes before anything is sent.

Privacy: a draft knows whether its text is still `cloud_safe` (written from a general topic only, with nothing personal added). Only
then may the online brain help change it. Names, addresses and anything personal are only ever used on this laptop.
"""
import difflib
import re
import time
from dataclasses import dataclass, field

from .settings import load_yaml

DRAFT_LIFE_S = 30 * 60           # a draft is remembered for 30 minutes (so she can come back after a pause and change it)


# ------------------------------------------------------------------ people
def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", re.sub(r"[._-]+", " ", str(name).lower())).strip()


# A single letter in a contact's name ("C personal") is written down by the speech model as a word: "see personal", "jay college".
_LETTER_SOUNDS = {"c": {"see", "sea", "cee", "si", "she"}, "j": {"jay", "jai", "jae"}, "k": {"kay", "kei"}, "a": {"ay", "eh"},
                  "b": {"be", "bee"}, "d": {"dee"}, "e": {"ee"}, "g": {"gee", "jee"}, "p": {"pee", "pea"}, "t": {"tee", "tea"},
                  "v": {"vee"}, "r": {"are", "arr"}, "m": {"em"}, "n": {"en"}, "s": {"es", "ess"}}
# Words in a contact's name that are labels, not names ("C personal", "Sam work"): never treated as private names.
GENERIC_WORDS = {"personal", "college", "work", "office", "official", "home", "school", "university", "uni", "job", "main", "old", "new",
                 "gmail", "mail", "email", "outlook", "yahoo", "account", "id", "my", "me", "self", "family", "business", "team", "the",
                 "mom", "mum", "dad", "papa", "mama", "bro", "sis", "boss", "manager", "hr", "admin", "support", "info", "contact"}


def name_parts(name: str) -> set[str]:
    """The parts of a contact's name that are really names (not single letters, not labels such as 'personal' or 'college')."""
    return {part for part in _norm(name).split() if len(part) > 2 and part not in GENERIC_WORDS}


class Contacts:
    """Her private contacts file, config/local_contacts.yaml:
          sam: sam@example.com                       (just an email address), or
          priya: {email: p@example.com, whatsapp: Priya S, telegram: priya_s}     (one entry per channel)"""

    def __init__(self, data: dict | None = None):
        raw = load_yaml("local_contacts") if data is None else data
        self.people: dict[str, dict[str, str]] = {}
        for name, value in (raw or {}).items():
            if isinstance(value, dict):
                entry = {str(k).lower(): str(v).strip() for k, v in value.items() if v}
            else:
                entry = {"email": str(value).strip()}
            if _norm(name):
                self.people[_norm(name)] = entry

    def __bool__(self):
        return bool(self.people)

    def names(self) -> list[str]:
        return list(self.people)

    def find(self, spoken: str, channel: str = "email") -> tuple[str, str | None, list[str]]:
        """(display name, address on that channel or None, other possible names). The name is "" when nobody fits."""
        want = _norm(spoken)
        if want not in self.people:                                  # "amit ji", "sharma sir": the polite word is not part of the name
            want = re.sub(r"(?:\s+(?:ji|sir|madam|maam|mam|bhai|saheb|sahab|uncle|aunty|auntie))+$", "", want).strip() or want
        if not want or not self.people:
            return "", None, []
        letters = {tok for name in self.people for tok in name.split() if len(tok) == 1}
        if letters:                                                  # "see amit" -> "c amit" when a contact's name has the letter C
            want = " ".join(next((l for l in letters if tok in _LETTER_SOUNDS.get(l, ())), tok) for tok in want.split())
        scored: list[tuple[float, str]] = []
        for name in self.people:
            tokens = name.split()
            if want == name:
                score = 100.0
            elif want in tokens or set(want.split()) <= set(tokens):
                score = 92.0                                     # "rahul" for "rahul verma"
            else:
                score = 100 * max(difflib.SequenceMatcher(None, want, name).ratio(),
                                  max((difflib.SequenceMatcher(None, want, tok).ratio() for tok in tokens), default=0))
            scored.append((score, name))
        scored.sort(reverse=True)
        best, name = scored[0]
        if best < 80:
            return "", None, []
        close = [n for s, n in scored[1:] if s >= best - 4 and self.people[n].get(channel) != self.people[name].get(channel)]
        return name, self.people[name].get(channel), close

    def suggest(self, spoken: str) -> str:
        """The contact a misheard name most likely was ("mira" / "myra" for "meera"), by how it sounds: "" if none is close."""
        want = _skeleton(spoken)
        if not want:
            return ""
        best, score = "", 0.0
        for name in self.people:
            for candidate in [name] + name.split():
                ratio = difflib.SequenceMatcher(None, want, _skeleton(candidate)).ratio()
                if ratio > score and len(candidate) > 2:
                    best, score = name, ratio
        return best if score >= 0.66 else ""


def _skeleton(word: str) -> str:
    """How a name sounds, roughly: its consonants ("meera", "mira", "myra" -> "mr")."""
    w = _norm(word).replace(" ", "")
    w = re.sub(r"(?<=.)[aeiouy]+", "", w)
    w = re.sub(r"(.)\1+", r"\1", w.replace("ph", "f").replace("ck", "k").replace("z", "s"))
    return re.sub(r"s$", "", w) if len(w) > 2 else w


# ------------------------------------------------------------------ the draft in memory
@dataclass
class Draft:
    channel: str
    to_name: str
    to_addr: str
    instruction: str                  # what she asked for (a topic, or her own words)
    kind: str                         # "topic" (the model writes it) or "text" (her words, tidied)
    subject: str = ""
    body: str = ""
    profile: str | None = None        # the Chrome profile she named, if any
    source: str = "local"             # who wrote the body: "online" or "local"
    cloud_safe: bool = False          # True while nothing personal is in it: only then may the online brain change it
    made: float = field(default_factory=time.monotonic)
    history: list[str] = field(default_factory=list)
    changes: list[str] = field(default_factory=list)          # every change she asked for, in order (the writer sees them all)
    chosen: object = None                                      # the Chrome profile she picked for this draft (not asked again)
    window: dict | None = None                                 # the Gmail compose window it was opened in ("open it", then "send it")

    def set_body(self, body: str):
        if self.body and self.body != body:
            self.history.append(self.body)
        self.body = body
        self.made = time.monotonic()

    def fresh(self, seconds: float = DRAFT_LIFE_S) -> bool:
        return time.monotonic() - self.made < seconds

    @property
    def first_name(self) -> str:
        return (self.to_name.split() or [""])[0].title()

    def words(self) -> int:
        return len(self.body.split())


_REGARDS = re.compile(r"^\s*(?:kind |best |warm |with )?(?:regards|wishes|sincerely|yours (?:sincerely|faithfully|truly)|thanks|thank you|cheers)\b.*$",
                      re.I)
_GREETING = re.compile(r"^\s*(?:dear|hi|hello|hey|good (?:morning|afternoon|evening))\b[^\n]{0,40},?\s*$", re.I)


def clean_body(text: str) -> tuple[str, str]:
    """(subject or "", body) from a model's reply: plain paragraphs, no markdown, no greeting or sign-off (those are added in code)."""
    subject = ""
    lines = [ln.rstrip() for ln in str(text).replace("\r", "").split("\n")]
    out: list[str] = []
    for ln in lines:
        stripped = ln.strip()
        if (m := re.match(r"^\W*subject\W*[:\-]\s*(?P<s>.+)$", stripped, re.I)) and not subject and not out:
            subject = re.sub(r"[*_`\"]+", "", m.group("s")).strip()
            continue
        out.append(re.sub(r"^\s*(?:[*#>]+|\d+[.)]|[-•])\s+", "", re.sub(r"[*_`]+", "", ln)))
    while out and (not out[0].strip() or _GREETING.match(out[0])):
        out.pop(0)
    # (a sign-off is short, "Kind regards," / "Thanks," / a name; "Thank you for your understanding." is a real closing sentence: kept)
    while out and (not out[-1].strip() or (_REGARDS.match(out[-1]) and len(out[-1].split()) <= 3)
                   or re.match(r"^\W*\[?your name\]?\W*$", out[-1], re.I) or re.match(r"^\W*\[?sender'?s? name\]?\W*$", out[-1], re.I)):
        out.pop()
    body = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    return subject[:120], body


def assemble(draft: Draft, sign_name: str = "") -> str:
    """The whole email text: greeting, the body, a closing."""
    greeting = f"Dear {draft.first_name}," if draft.first_name else "Hello,"
    closing = "Kind regards" + (f",\n{sign_name}" if sign_name else ",")
    return f"{greeting}\n\n{draft.body}\n\n{closing}"


def spoken_summary(draft: Draft) -> str:
    """One short sentence for reading aloud: what it says, not all of it."""
    first = re.split(r"(?<=[.!?])\s+", draft.body.strip())[0] if draft.body else ""
    return first if len(first.split()) <= 30 else " ".join(first.split()[:28]) + "..."


# ------------------------------------------------------------------ what she can say about a draft
_THE_MAIL = r"(?:the |this |that |my |an? )?(?:e-?mail|mail|draft|message)"
_THE_MAIL_OPT = rf"(?:(?:in|of|to|for|on) {_THE_MAIL} ?)?"
_IT = rf"(?: {_THE_MAIL}| it| this| that)?"
_MOD = r"(?:(?:a bit|a little|a lot|much|way|far|slightly|more|even|quite|bit) )*"
_LEAD = (r"(?:(?:no|nope|nah|wait|actually|hmm|okay|ok|please|sorry|and|also|then|just|but|oh|so|now|jarvis|instead|rather)[\s,]+|"
         r"(?:can|could|would|will) you (?:please )?|i (?:want|need|would like) you to |i'?d like you to |let'?s )*")

# Each pattern: (kind, regex). `named` patterns also need the word email/mail/draft when there is no open question.
_EDITS: list[tuple[str, re.Pattern, bool]] = [(kind, re.compile(rx), named) for kind, rx, named in (
    ("subject", rf"{_LEAD}(?:change|set|make|update|edit|fix|use|put)(?: {_THE_MAIL}'?s?)?(?: the| this| that| my)? (?:subject|title)(?: line)?(?: (?:to|as|be|says?|with|:))? (?P<text>.+)", False),
    ("subject", rf"{_LEAD}(?:the )?subject (?:should|must|will) (?:be|say|read) (?P<text>.+)", False),
    ("subject", rf"{_LEAD}(?:change|rewrite|fix|update|improve|redo|edit|make)(?: {_THE_MAIL}'?s?)?(?: the| this| that| my)? (?:subject|title)(?: line)?(?: (?:please|again|too|as well|also))*", False),
    ("subject", rf"{_LEAD}(?:give|write|find|suggest|use|pick)(?: it| me)? (?:a |an )?(?:better|new|different|another|shorter|proper|good|nicer|clearer) (?:subject|title)(?: line)?(?: (?:please|for it|instead))*", False),
    ("to", rf"{_LEAD}(?:send|address|change|switch|make|redirect|forward|mail|email)(?: {_THE_MAIL})? (?:it |this |that )?(?:to|for) (?P<text>[a-z][a-z .'-]{{1,30}})", True),
    ("to", rf"{_LEAD}(?:it(?:'s| is| should be| should go)|make it|have it go|this goes|that goes|it goes) (?:to|for) (?P<text>[a-z][a-z .'-]{{1,30}})(?: instead)?", True),
    ("to", rf"{_LEAD}(?:not (?:to )?[a-z]+[, ]+)?(?:to|for) (?P<text>[a-z][a-z .'-]{{1,30}}) instead", True),
    ("to", rf"{_LEAD}(?:change|switch) the (?:recipient|receiver|person|address) (?:to|with) (?P<text>.+)", False),
    ("shorter", rf"{_LEAD}(?:make|keep|write){_IT} {_MOD}(?:shorter|briefer|more concise|more brief|smaller|tighter)", False),
    ("shorter", rf"{_LEAD}(?:shorten|trim|cut|condense|tighten)(?: {_THE_MAIL}| it| this| that)?(?: down)?", False),
    ("longer", rf"{_LEAD}(?:make|keep|write){_IT} {_MOD}(?:longer|more detailed|more detail|more elaborate|bigger|fuller)", False),
    ("longer", rf"{_LEAD}(?:expand|elaborate on|lengthen|flesh out|add more detail to)(?: {_THE_MAIL}| it| this| that)?", False),
    ("formal", rf"{_LEAD}(?:make|keep|write){_IT} {_MOD}(?:formal|professional|polite|official)", False),
    ("casual", rf"{_LEAD}(?:make|keep|write){_IT} {_MOD}(?:casual|informal|friendly|relaxed|warmer|simpler)", False),
    ("remove", rf"{_LEAD}(?:i )?(?:do not|don'?t) (?:want|need|like|wish) (?:to (?:mention|say|include|have)|the (?:part|bit|line|sentence|paragraph) (?:about|on|where)|any mention of|anything (?:about|on)|this|that|it|the part|the bit|the line) ?(?P<text>.*)", True),
    ("remove", rf"{_LEAD}(?:do not|don'?t|never|without) (?:mention|say|include|write|talk about|bring up|add|put)(?: anything (?:about|on))?(?: about| on)? (?P<text>.+)", True),
    ("remove", rf"{_LEAD}(?:remove|delete|drop|take out|leave out|skip|cut|omit|get rid of|scrap)(?: the)?(?: (?:part|bit|line|sentence|paragraph|section|mention))?(?: (?:about|on|of|where|that says))? (?P<text>.+?)(?: (?:from|in|out of) {_THE_MAIL})?", True),
    ("add", rf"{_LEAD}(?:also |and )?(?:mention|include|say|add|put in|write|tell (?:him|her|them)|let (?:him|her|them) know|bring up|talk about|cover|touch on|refer to)(?: that| about| on| in (?:it|there|the e-?mail|the mail|the draft))? (?P<text>.+)", True),
    ("add", rf"{_LEAD}(?:add|include|append)(?: this| the following| a line| a sentence| a paragraph)?(?: to (?:it|that|the e-?mail|the mail|the draft))?:? (?P<text>.+)", True),
    ("rewrite", rf"{_LEAD}(?:rewrite|redo|rephrase|reword|rework|write)(?: {_THE_MAIL}| it| this| that)?(?: again| differently| properly| better)(?: (?:and|but|so|saying|with|to|where) (?P<text>.+))?", False),
    ("rewrite", rf"{_LEAD}(?:change|edit|fix|update|rewrite|redo)(?: {_THE_MAIL}| it| this| that)(?: (?:so (?:that )?|to |and |by |:)?(?P<text>.+))?", False),
    ("rewrite", rf"{_LEAD}(?:change|edit|fix|update) (?:this|that|it)(?: in {_THE_MAIL})?[ ,:]*(?P<text>.*)", True),
    ("open", rf"{_LEAD}(?:open|show|bring up|let me see|let me check|let me edit|let me read|i(?:'ll| will) (?:send|check|edit|look at|read))(?: me)?{_IT}(?: (?:in|on|with) (?:gmail|chrome|the browser|google chrome))?(?: first| myself)?", True),
    ("read", rf"{_LEAD}(?:read|say|tell me|repeat){_IT}(?: (?:again|back|to me|out|aloud|out loud|please))*", True),
    ("send", rf"{_LEAD}(?:please )?(?:send|ship|fire off|dispatch|go ahead and send|post)(?: {_THE_MAIL}| it| that| this)?(?: (?:now|off|please|away))*", True),
)]
_SEND_WORDS = re.compile(r"\b(?:e-?mail|mail|draft|gmail)\b")


def parse_edit(t: str, open_question: bool) -> tuple[str, str] | None:
    """How she wants a remembered draft changed: (kind, text) or None. t is the cleaned lower-case sentence.
    With no question open, the short verbs ("add ...", "remove ...") only count if she names the email or draft."""
    if not t:
        return None
    named = bool(_SEND_WORDS.search(t))
    for kind, pattern, needs_name in _EDITS:
        m = pattern.fullmatch(t)
        if m and (open_question or named or not needs_name):
            text = (m.groupdict().get("text") or "").strip(" .,")
            text = re.sub(r"^(?:in|of|to|for|on|about) (?:the |this |that |my |an? )?(?:e-?mail|mail|draft|message)\b[ ,:]*", "", text).strip(" .,")
            text = re.sub(r"[ ,]*(?:in|of|to|for|on) (?:the |this |that |my |an? )?(?:e-?mail|mail|draft|message)$", "", text).strip(" .,")
            if kind == "to":
                text = re.sub(r"\s+(?:instead|please|now|rather|then)$", "", text).strip()
            if kind in ("add", "to") and not text:
                continue
            if not open_question and kind in ("rewrite", "shorter", "longer", "formal", "casual", "subject") and not named:
                # outside a question these only count when the email is named, so ordinary sentences are never taken for an edit
                if kind != "subject" or "subject" not in t:
                    continue
            return kind, text
    return None


_SUBJECT_HOW = re.compile(r"\b(?:shorter|longer|better|clearer|clear|to the point|concise|crisp|catchy|formal|professional|relevant|"
                          r"different|another|simpler|specific|precise|appropriate|proper|suitable|snappier|short|brief|small|smaller|"
                          r"something|more|less|sensible|meaningful|neat|neater|nicer|good)\b")


def subject_is_instruction(text: str) -> bool:
    """"a little shorter and to the point" describes the subject wanted; "project update" IS the subject."""
    return not text or bool(_SUBJECT_HOW.search(text))


def instruction_for(kind: str, text: str) -> str:
    """The change as one clear instruction for the writing model."""
    return {
        "shorter": "Make it shorter: about two thirds of the length, keep the key points.",
        "longer": "Make it longer and more detailed, with one more concrete point or example.",
        "formal": "Make the tone more formal and professional.",
        "casual": "Make the tone warmer, simpler and friendlier, still polite.",
        "add": f"Also mention this, in a natural place: {text}",
        "remove": f"Remove everything about this, and do not mention it: {text}" if text else "Remove the part she does not want.",
        "rewrite": f"Rewrite it, taking this into account: {text}" if text else "Rewrite it more clearly and better.",
    }.get(kind, text)


# ------------------------------------------------------------------ hiding names and addresses from the online writer
_EMAIL_RX = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE_RX = re.compile(r"(?<!\w)\+?\d[\d\s-]{8,}\d(?!\w)")


def redact(text: str, names=()) -> tuple[str, dict]:
    """Replace email addresses, phone numbers and the given names (her contacts, the recipient) by placeholders such as [PERSON_1].
    Returns (text, {placeholder: original}) so restore() can put them back in the reply."""
    mapping: dict[str, str] = {}

    def swap(kind, found):
        for key, value in mapping.items():
            if value.lower() == found.lower() and key.startswith(f"[{kind}_"):
                return key
        key = f"[{kind}_{sum(1 for k in mapping if k.startswith(f'[{kind}_')) + 1}]"
        mapping[key] = found
        return key

    text = _EMAIL_RX.sub(lambda m: swap("EMAIL", m.group(0)), text)
    text = _PHONE_RX.sub(lambda m: swap("PHONE", m.group(0)), text)
    for name in sorted({str(n).strip() for n in names if str(n).strip() and len(str(n).strip()) > 1}, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", lambda m: swap("PERSON", m.group(0)), text, flags=re.I)
    return text, mapping


def restore(text: str, mapping: dict) -> str:
    for key, value in mapping.items():
        shown = value.title() if key.startswith("[PERSON_") and value.islower() else value
        text = text.replace(key, shown)
    return text
