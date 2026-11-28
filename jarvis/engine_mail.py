"""Writing and sending messages from the Jarvis engine (email now; the same draft-and-confirm flow later serves WhatsApp and Telegram).

Flow: "write an email to Sam about ..." -> contact lookup (her private file) -> the body is written (online brain for a bare general
topic that passes the privacy check, the local model for anything personal or her own words) -> the local model adds the subject ->
a draft is KEPT IN MEMORY, shown on the screen and summarised aloud -> only her spoken yes opens Gmail in the Chrome profile she named
and presses send. Until then, and for 30 minutes after, she can change it: "make it shorter", "also mention ...", "I do not want that".
"""
import re
import time

from . import compose, router
from .compose import Contacts, Draft, assemble, instruction_for, parse_edit, spoken_summary, subject_is_instruction
from .cloud import privacy_check
from .hud import window as hud_window
from .llm import BrainOffline
from .router import Command
from .settings import load_yaml
from .skills import chrome, screen
from .skills import email as email_skill
from .skills import whatsapp as wa_skill

_YES = re.compile(r"(?:(?:yes|yeah|yep|yup|sure|ok|okay|alright|all right|please|absolutely|definitely|go ahead|go on|send it|send|proceed|"
                  r"confirm|do it|fire away|looks good|sounds good|that'?s (?:right|good|fine|correct)|and send it|and|then|now)[\s,]*)+")
_STRONG_YES = re.compile(r"\b(?:yes|yeah|yep|yup|sure|ok|okay|alright|all right|absolutely|definitely|go ahead|go on|send|proceed|confirm|do it|"
                         r"fire away|looks good|sounds good|that'?s (?:right|good|fine|correct))\b")
_NO = re.compile(r"(?:no|nope|nah|not yet|not now|wait|hold on|hold it|stop|negative|no thanks?|don'?t(?: send(?: it)?)?|do not(?: send(?: it)?)?|"
                 r"leave it|never ?mind|that'?s (?:ok|okay|fine|all)|skip(?: it)?)(?: please| yet| now| for now)?")
_DROP = re.compile(r"(?:(?:no|ok|okay|yes|please|just)[\s,]+)?(?:throw (?:it|that|this) away|(?:drop|discard|delete|erase|scrap|remove|clear|trash|abort|"
                   r"dismiss|bin|cancel|forget)(?: it| that| this| the e-?mail| the draft| the mail| it all| everything| all| about it)?"
                   r"(?: please| now)?)|start over|start again")
_PERSONAL = re.compile(r"\b(?:i|i'm|i've|i'll|my|me|we|our|us)\b")


class MailMixin:
    draft: Draft | None = None
    gmail = None

    # ------------------------------------------------------------------ helpers
    def _gmail(self):
        if self.gmail is None:
            self.gmail = email_skill.Gmail(
                self.system, self.hands, open_url=lambda url, profile: chrome.open_url(url, profile, self.dry_run),
                front=(lambda hwnd: True) if self.dry_run else hud_window.bring_to_front, dry=self.dry_run,
                sleep=(lambda s: None) if self.dry_run else time.sleep)
        return self.gmail

    def _mail_fresh(self) -> bool:
        return self.draft is not None and self.draft.fresh()

    def _sign_name(self) -> str:
        """The name under every email: the one she set ("sign my emails as ..."), else the name JARVIS calls her."""
        name = str((load_yaml("local_email") or {}).get("sign_name") or "").strip()
        return name or str(getattr(self.persona, "user_name", "") or "").strip()

    def _mail_sign(self, cmd: Command):
        """"Sign my emails as ...": kept in the private file config/local_email.yaml (never committed)."""
        from .settings import CONFIG

        name = " ".join(w.capitalize() if len(w) > 1 else w.upper() for w in cmd.args["name"].split())
        (CONFIG / "local_email.yaml").write_text(f'# PRIVATE: the name under your emails. Never committed to git.\nsign_name: "{name}"\n',
                                                 encoding="utf-8")
        if self.draft is not None:
            self._show_mail(self.draft)
        reply = self.persona.line("mail_signed", sign=name, address=False)
        self.say(reply)
        return reply, {"_spoken": True}

    def _show_mail(self, d: Draft):
        paragraphs = d.body
        self._show_sheet({"type": "mail_draft", "to": d.to_name.title(), "address": d.to_addr, "subject": d.subject,
                          "greeting": f"Dear {d.first_name}," if d.first_name else "Hello,", "body": paragraphs,
                          "closing": "Kind regards" + (f", {self._sign_name()}" if self._sign_name() else ","), "source": d.source})

    def _mail_audit(self, heard: str, intent: str, args: dict, result: dict, reply: str):
        self.last = self.audit.write(heard=heard, intent=intent, args=args, tier=2, result=result, reply=reply, dry_run=self.dry_run)

    def _mail_note(self, text: str):
        if not self.quiet:
            print(f"[mail] {text}", flush=True)

    # ------------------------------------------------------------------ starting a draft
    def _compose(self, cmd: Command, heard: str = ""):
        p, a = self.persona, cmd.args
        if a.get("channel") == "whatsapp":
            return self._compose_chat(cmd, heard)
        contacts = Contacts()
        if not contacts:
            self.say(p.line("mail_no_contacts", address=False))
            return "(no contacts)", {"_spoken": True, "error": "no_contacts"}
        if not a.get("who"):                                            # "draft an email that I'm on leave ...": to whom?
            self.say(p.line("mail_who", address=False))
            self.pending = {"kind": "mail_who", "cmd": cmd, "tries": 0}
            return "(asked who it is for)", {"_spoken": True}
        name, addr, close = contacts.find(a.get("who", ""), a.get("channel", "email"))
        if not name:
            guess = contacts.suggest(a.get("who", ""))
            if guess:                                                   # "mira" for "meera": ask, never guess silently
                self.say(p.line("mail_did_you_mean", heard=a.get("who", "").title(), who=guess.title(), address=False))
                self.pending = {"kind": "mail_name_yes", "cmd": cmd, "guess": guess, "tries": 0}
                return "(asked about the name)", {"_spoken": True}
            self.say(p.line("mail_unknown", who=a.get("who", "").title(), address=False))
            return "(unknown contact)", {"_spoken": True, "error": "unknown"}
        if not addr:
            self.say(p.line("mail_no_address", who=name.title(), address=False))
            return "(no address)", {"_spoken": True, "error": "no_address"}
        if close:
            options = [name] + close[:2]
            self.say(p.line("mail_pick", options=", ".join(n.title() for n in options[:-1]) + " or " + options[-1].title(), address=False))
            self.pending = {"kind": "mail_pick", "options": options, "cmd": cmd, "tries": 0}
            return "(asked which person)", {"_spoken": True}
        if not a.get("kind") or not a.get("content"):
            self.say(p.line("mail_what", address=False))
            self.pending = {"kind": "mail_what", "name": name, "addr": addr, "profile": a.get("profile"), "tries": 0}
            return "(asked what to write)", {"_spoken": True}
        return self._mail_write(name, addr, a["kind"], a["content"], a.get("profile"), heard, a.get("depth", "normal"))

    # ------------------------------------------------------------------ the WhatsApp adapter: the model writes, WhatsApp's own flow delivers
    def _compose_chat(self, cmd: Command, heard: str = ""):
        """"Send a message to Sam describing ...": the body is written (online for a bare general topic, else local), kept as the draft, and
        typed into the chat by the existing WhatsApp flow, which asks for her yes before anything is sent."""
        p, a = self.persona, cmd.args
        spoken_name = a["who"]
        _name, address, _close = Contacts().find(spoken_name, "whatsapp")
        chat = address or spoken_name                                   # a chat name saved in her contacts file, else the name she said
        online = not privacy_check(a["content"]) and not self.brain.cloud.usable()
        self.say(p.line("mail_working" if online else "mail_working_slow", address=False))
        try:
            out = self.brain.write_message("topic", a["content"], "whatsapp", a.get("depth", "normal"))
        except BrainOffline:
            self.say(p.line("mail_offline", address=False))
            return "(writer offline)", {"_spoken": True, "error": "offline"}
        text = wa_skill.tidy_message(out["body"])
        self.draft = Draft(channel="whatsapp", to_name=chat, to_addr="", instruction=a["content"], kind="topic", body=out["body"],
                           source=out["source"], cloud_safe=out["cloud_safe"])
        self._mail_note(f"message written by the {out['source'].upper()} brain" + ("" if out["source"] == "online" else
                        f" ({self.brain.cloud.last_reason or 'kept local'})") + "; the chat name stayed on this laptop")
        command = Command("wa_reply", {"who": chat, "text": text})
        try:
            return self._wa_draft(chat, text, brief=True)
        except wa_skill.WhatsAppError as exc:
            if exc.kind == "not_open" and not self._wa_opening:
                self._wa_opening = True
                try:
                    opened = self._open_whatsapp()
                finally:
                    self._wa_opening = False
                if opened:
                    try:
                        return self._wa_draft(chat, text, brief=True)
                    except wa_skill.WhatsAppError as again:
                        return self._wa_failed(again, command)
            return self._wa_failed(exc, command)
        except screen.ScreenError:
            reply = p.line("wa_failed", address=False)
            self.say(reply)
            return reply, {"error": "screen", "_spoken": True}

    def _wa_revise(self, kind: str, text: str, heard: str, pending: dict):
        """"Make it shorter" for a typed WhatsApp draft: the same remembered draft, changed by the model, typed again (still unsent)."""
        p, d = self.persona, self.draft
        instruction = instruction_for(kind, text)
        self.say(p.line("mail_working" if d.cloud_safe and not privacy_check(instruction) else "mail_working_slow", address=False))
        try:
            out = self.brain.revise_message(d.body, instruction, d.cloud_safe, "whatsapp")
        except BrainOffline:
            self.say(p.line("mail_offline", address=False))
            return True
        if not out["changed"]:
            self.say(p.line("mail_nothing_changed", address=False))
            return True
        d.set_body(out["body"])
        d.source = out["source"]
        self._mail_note(f"change '{kind}' done by the {out['source'].upper()} brain")
        self.pending = None
        self._whatsapp_safe_draft(pending["name"], wa_skill.tidy_message(out["body"]), brief=True)
        return True

    def _mail_write(self, name: str, addr: str, kind: str, content: str, profile: str | None, heard: str = "", depth: str = "normal"):
        p = self.persona
        online = not self.brain.cloud.usable() and (self.brain.email_online() or (kind == "topic" and not privacy_check(content)))
        self.say(p.line("mail_working" if online else "mail_working_slow", address=False))
        try:
            out = self.brain.write_message(kind, content, "email", depth, names=self._private_names(name))
        except BrainOffline:
            self.say(p.line("mail_offline", address=False))
            return "(writer offline)", {"_spoken": True, "error": "offline"}
        draft = Draft(channel="email", to_name=name, to_addr=addr, instruction=content, kind=kind, subject=out["subject"],
                      body=out["body"], profile=profile, source=out["source"], cloud_safe=out["cloud_safe"])
        self.draft = draft
        self._mail_note(f"body written by the {out['source'].upper()} brain" + ("" if out["source"] == "online" else
                        f" ({self.brain.cloud.last_reason or 'kept local'})") + "; names, addresses and numbers were hidden from it, "
                        "and the recipient never left this laptop")
        return self._mail_read_back(draft, "mail_ready")

    @staticmethod
    def _private_names(*extra: str) -> list[str]:
        """Names the online writer must never see: everyone in her contacts file, and the person the email is for."""
        from .compose import name_parts

        full = set(Contacts().names()) | {e for e in extra if e}
        names: set[str] = set()
        for name in full:
            parts = name_parts(name)
            names.update(parts)
            if parts:                                               # "c amit": hide "c amit" and "amit"; "c personal": nothing to hide
                names.add(name)
        return sorted(names)

    def _mail_read_back(self, draft: Draft, key: str, **extra):
        p = self.persona
        self._show_mail(draft)
        self.say(p.line(key, who=draft.to_name.title(), subject=draft.subject.rstrip(".") , first=spoken_summary(draft), address=False, **extra))
        self.pending = {"kind": "mail_draft", "tries": 0}
        return "(drafted an email, waiting for yes)", {"drafted": True, "words": draft.words(), "source": draft.source, "_spoken": True}

    # ------------------------------------------------------------------ changing it
    def _mail_edit(self, kind: str, text: str, heard: str = ""):
        """Apply one change to the remembered draft. Returns (reply, result)."""
        p, d = self.persona, self.draft
        if d is None or not d.fresh():
            self.say(p.line("mail_no_draft", address=False))
            return "(no draft)", {"_spoken": True}
        if kind in ("send", "open"):
            return self._mail_deliver_ask(d, send=kind == "send", heard=heard)
        if kind == "read":
            return self._mail_read_back(d, "mail_ready")
        if kind == "subject" and subject_is_instruction(text):          # "change the subject" / "make it shorter and to the point"
            self.say(p.line("mail_working", address=False))
            try:
                d.subject = self.brain.rewrite_subject(d.subject, d.body, text, names=self._private_names(d.to_name)) or d.subject
            except BrainOffline:
                self.say(p.line("mail_offline", address=False))
                return "(writer offline)", {"_spoken": True, "error": "offline"}
            self._show_mail(d)
            self.say(p.line("mail_subject_changed", subject=d.subject.rstrip("."), address=False))
            self.pending = {"kind": "mail_draft", "tries": 0}
            return "(subject rewritten)", {"_spoken": True}
        if kind == "subject":
            d.subject = text[:1].upper() + text[1:]
            self._show_mail(d)
            self.say(p.line("mail_subject_changed", subject=d.subject, address=False))
            self.pending = {"kind": "mail_draft", "tries": 0}
            return "(subject changed)", {"_spoken": True}
        if kind == "to":
            name, addr, _close = Contacts().find(text, d.channel)
            if not name or not addr:
                self.say(p.line("mail_unknown", who=text.title(), address=False))
                self.pending = {"kind": "mail_draft", "tries": 0}
                return "(unknown contact)", {"_spoken": True}
            d.to_name, d.to_addr = name, addr
            self._show_mail(d)
            self.say(p.line("mail_to_changed", who=name.title(), address=False))
            self.pending = {"kind": "mail_draft", "tries": 0}
            return "(recipient changed)", {"_spoken": True}
        if kind == "remove" and not text:                                 # "I do not want this": which part?
            self.say(p.line("mail_which_part", address=False))
            self.pending = {"kind": "mail_part", "tries": 0}
            return "(asked which part)", {"_spoken": True}
        instruction = instruction_for(kind, text)
        before = d.words()
        if kind == "shorter":
            instruction = (f"Make it clearly shorter: it is {before} words now; rewrite it in at most {max(35, before * 55 // 100)} words, "
                           "keeping every key point and fact but cutting background, repetition and filler.")
        elif kind == "longer":
            instruction = (f"Make it longer and more complete: it is {before} words now; aim for about {before * 3 // 2 + 30} words with more "
                           "detail on the points already there. Invent no new facts.")
        if kind in ("add", "rewrite") and text and privacy_check(text):
            d.cloud_safe = False                    # something personal went in: from now on only the local model touches it
        online = not self.brain.cloud.usable() and (self.brain.email_online() or (d.cloud_safe and not privacy_check(instruction)))
        self.say(p.line("mail_working" if online else "mail_working_slow", address=False))
        try:
            context = {"request": d.instruction, "changes": list(d.changes), "subject": d.subject}
            out = self.brain.revise_message(d.body, instruction, d.cloud_safe, "email", context=context,
                                            names=self._private_names(d.to_name))
            target = max(35, before * 55 // 100)
            got = len(out["body"].split())
            if kind == "shorter" and out["changed"] and got > target * 1.25:    # still too long: one firmer pass
                out = self.brain.revise_message(
                    out["body"], f"It is still {got} words. Cut it to at most {target} words: keep only the key points and facts.",
                    d.cloud_safe, "email", context=context, names=self._private_names(d.to_name))
                out["changed"] = True
        except BrainOffline:
            self.say(p.line("mail_offline", address=False))
            return "(writer offline)", {"_spoken": True, "error": "offline"}
        if not out["changed"]:
            self.say(p.line("mail_nothing_changed", address=False))
            self.pending = {"kind": "mail_draft", "tries": 0}
            return "(nothing changed)", {"_spoken": True}
        d.set_body(out["body"])
        d.changes.append(instruction_for(kind, text))
        if out.get("subject"):
            d.subject = out["subject"]
        d.source = out["source"]
        self._mail_note(f"change '{kind}' done by the {out['source'].upper()} brain (it saw the request and all {len(d.changes)} changes so far)"
                        f"; {before} -> {d.words()} words")
        if kind in ("shorter", "longer"):
            return self._mail_read_back(d, "mail_resized", before=before, after=d.words())
        return self._mail_read_back(d, "mail_changed")

    # ------------------------------------------------------------------ sending
    def _mail_deliver_ask(self, d: Draft, send: bool, heard: str = ""):
        """Which Chrome profile (asked only if it is unknown), then open Gmail with the draft, and press send if `send`."""
        def finish(profile):
            d.chosen = profile                                          # (not asked again for this draft)
            return self._mail_deliver(d, profile, send, heard)

        if d.chosen is not None:
            reply, extra = finish(d.chosen)
        else:
            reply, extra = self._with_profile(d.profile, finish)
        if reply:
            self.say(reply)
        return ("(asked which profile)" if (extra or {}).get("asked") else "(sent or opened)"), {"_spoken": True, **(extra or {})}

    def _mail_deliver(self, d: Draft, profile, send: bool, heard: str = ""):
        """Returns (line to say, result for the log)."""
        p = self.persona
        gmail = self._gmail()
        text = assemble(d, self._sign_name())
        profile_dir = profile.dir if profile else None
        try:
            if send and d.window is not None and gmail.still_open(d.window):    # opened earlier and looked over: send that page
                window = d.window
            else:
                self.say(p.line("mail_opening", address=False))
                window = gmail.open_draft(d.to_addr, d.subject, text, profile_dir)
            if not send:
                d.window = window
                self.pending = {"kind": "mail_draft", "tries": 0, "opened": True}   # "send it" / "drop it" still refer to this draft
                self._mail_audit(heard, "mail_open", {"to": d.to_name}, {"opened": True}, "(opened)")
                return p.line("mail_opened", address=False), {"sent": False, "opened": True}
            out = gmail.send(window)
        except email_skill.EmailError as exc:
            key = {"too_long": "mail_too_long", "not_found": "mail_not_found", "no_front": "mail_no_front"}.get(exc.kind, "mail_failed")
            self.pending = {"kind": "mail_draft", "tries": 0}
            self._mail_audit(heard, "mail_send", {"to": d.to_name}, {"sent": False, "error": exc.kind}, key)
            return p.line(key, address=False), {"sent": False, "error": exc.kind}
        self.pending = None
        self._show_sheet({"type": "dismiss"})
        d.made = 0.0                                                    # sent: no longer a draft to change
        self.draft = None
        self._mail_audit(heard, "mail_send", {"to": d.to_name, "confirmed": True}, {"sent": True, "words": d.words(), "seen_gone": out["cleared"]}, "(sent)")
        return p.line("mail_sent" if out["cleared"] else "mail_sent_unsure", who=d.to_name.title(), address=False), {"sent": True}

    # ------------------------------------------------------------------ answers to her questions
    def _answer_mail(self, text: str, follow_up: bool) -> bool:
        pending, p = self.pending, self.persona
        t = router.clean(text, follow_up)
        kind = pending["kind"]
        if kind == "mail_pick":
            name, _addr, _close = Contacts().find(t, "email")
            chosen = next((o for o in pending["options"] if o == name), None)
            if not chosen:
                pending["tries"] += 1
                if pending["tries"] >= 2:
                    self.pending = None
                    self.say(p.line("cancel", address=False))
                else:
                    self.say(p.line("mail_pick", options=" or ".join(o.title() for o in pending["options"]), address=False))
                return True
            self.pending = None
            cmd = pending["cmd"]
            cmd.args["who"] = chosen
            reply, result = self._compose(Command("compose", {**cmd.args, "who": chosen}), text)
            return True
        if kind == "mail_who":                                           # "who should it go to?" -> a name
            cmd = pending["cmd"]
            if _NO.fullmatch(t) or _DROP.fullmatch(t) or not t:
                self.pending = None
                self.say(p.line("cancel", address=False))
                return True
            self.pending = None
            who = re.sub(r"^(?:to|for|it'?s (?:for|to)|send it to|it goes to|my)\s+", "", t).strip()
            self._compose(Command("compose", {**cmd.args, "who": who}), text)
            return True
        if kind == "mail_name_yes":                                      # "did you mean Meera?"
            cmd = pending["cmd"]
            self.pending = None
            if _YES.fullmatch(t) and _STRONG_YES.search(t) or re.fullmatch(r"(?:yes|yeah|yep)?[\s,]*(?:that'?s (?:right|her|him|the one)|correct|right)", t):
                self._compose(Command("compose", {**cmd.args, "who": pending["guess"]}), text)
            elif _NO.fullmatch(t):
                self.say(p.line("mail_unknown", who=cmd.args.get("who", "").title(), address=False))
            else:
                return self.handle(text, None, follow_up)
            return True
        if kind == "mail_part":
            self.pending = None
            if _NO.fullmatch(t) or _DROP.fullmatch(t) or not t:
                self.pending = {"kind": "mail_draft", "tries": 0, "quiet": True}
                self.say(p.line("mail_not_sent", address=False))
                return True
            self._mail_edit("remove", t, text)
            return True
        if kind == "mail_what":
            if _NO.fullmatch(t) or _DROP.fullmatch(t) or not t:
                self.pending = None
                self.say(p.line("cancel", address=False))
                return True
            if (again := router.parse_compose(t)) is not None:      # she said the whole command again
                self.pending = None
                return self.handle(text, None, follow_up)
            kind_, content = self._topic_or_text(t)
            self.pending = None
            self._mail_write(pending["name"], pending["addr"], kind_, content, pending.get("profile"), text)
            return True
        return self._answer_mail_draft(text, t, follow_up)

    @staticmethod
    def _topic_or_text(t: str) -> tuple[str, str]:
        """What she said to "what should it say?": a subject to write about, or her own words."""
        m = re.match(r"(?:about|regarding|concerning|on|describing|explaining)\s+(?P<c>.+)", t)
        if m:
            return "topic", m.group("c")
        m = re.match(r"(?:saying|that|to say|tell (?:him|her|them)(?: that)?|let (?:him|her|them) know(?: that)?)\s+(?P<c>.+)", t)
        if m:
            return "text", m.group("c")
        if _PERSONAL.search(t) or len(t.split()) > 14:
            return "text", t
        return "topic", t

    def _answer_mail_draft(self, text: str, t: str, follow_up: bool) -> bool:
        """The draft is waiting. Yes sends it; no keeps it unsent; drop it erases it; anything about changing it changes it."""
        pending, p, d = self.pending, self.persona, self.draft
        if d is None:
            self.pending = None
            return False
        if (fresh := router.parse_compose(t)) is not None and fresh.intent == "compose":
            self.pending = None                                         # "write an email to Priya ...": a NEW email, not a change
            self._show_sheet({"type": "dismiss"})
            self.say(p.line("mail_new", address=False))
            return self.handle(text, None, follow_up)
        if _YES.fullmatch(t) and _STRONG_YES.search(t):
            reply, result = self._mail_deliver_ask(d, True, text)
            return True
        if _DROP.fullmatch(t):
            self.pending, self.draft = None, None
            self._show_sheet({"type": "dismiss"})
            self.say(p.line("mail_dropped", address=False))
            self._mail_audit(text, "mail_drop", {}, {"dropped": True}, "(dropped)")
            return True
        if edit := parse_edit(t, open_question=True):
            self.pending = None
            self._mail_edit(edit[0], edit[1], text)
            return True
        if _NO.fullmatch(t):
            self.pending = {**pending, "quiet": True, "tries": 0}      # still open for "also mention ..." / "drop it"
            self._show_sheet({"type": "dismiss"})
            self.say(p.line("mail_not_sent", address=False))
            self._mail_audit(text, "mail_no_send", {}, {"sent": False}, "(not sent)")
            return True
        if pending.get("quiet"):
            self.pending = None
            return self.handle(text, None, follow_up)
        if self._route(text, follow_up) is not None:                   # a whole new command: the draft stays in memory, unsent
            self.pending = None
            self._show_sheet({"type": "dismiss"})
            self.say(p.line("mail_unsent", address=False))
            return self.handle(text, None, follow_up)
        pending["tries"] += 1
        if pending["tries"] >= 3:
            self.pending = None
            self._show_sheet({"type": "dismiss"})
            self.say(p.line("mail_unsent", address=False))
            return True
        self.say(p.line("mail_unclear", address=False))
        return True

    def _mail_context_command(self, t: str):
        """With a draft in memory and no question open: "change this in the email", "also mention ... in the email", "send the email"."""
        if not self._mail_fresh() or not t:
            return None
        if self.draft.channel != "email" or router.parse_compose(t) is not None:
            return None                                                 # (a new email is never taken for a change to the old one)
        edit = parse_edit(t, open_question=False)
        return Command("compose_edit", {"kind": edit[0], "text": edit[1]}, tier=2) if edit else None
