"""Email (Phase 6 part 2): understanding the request in many wordings, contacts, changing a remembered draft, the spoken yes before
anything is sent, the split between the online and the local brain, and the Gmail adapter. All names and addresses are made up."""
import random
import re
import sys
import types
from types import SimpleNamespace

import pytest

from jarvis import compose, engine_mail, router
from jarvis.compose import Contacts, Draft, clean_body, parse_edit
from jarvis.skills import chrome, email as gmail_skill, hands

from tests.test_whatsapp import DESKTOP, WHATSAPP, FakeHud, control

PEOPLE = {"sam": "sam@example.com", "priya": {"email": "priya@example.com", "whatsapp": "Priya S"}, "rahul verma": "rahul@example.com"}


# ------------------------------------------------------------------ understanding the request
@pytest.mark.parametrize("said, who, kind, content", [
    ("write an email to sam about how ai is changing the world today", "sam", "topic", "how ai is changing the world today"),
    ("send an email to sam about the project update", "sam", "topic", "the project update"),
    ("email priya about the meeting on friday", "priya", "topic", "the meeting on friday"),
    ("send sam an email about the quarterly results", "sam", "topic", "the quarterly results"),
    ("draft an email to rahul verma regarding leave", "rahul verma", "topic", "leave"),
    ("compose a formal email to sam describing how electric cars work", "sam", "topic", "how electric cars work"),
    ("can you write an email to priya explaining what machine learning is", "priya", "topic", "what machine learning is"),
    ("please send a short email to sam on climate change", "sam", "topic", "climate change"),
    ("i want to write an email to priya about space exploration", "priya", "topic", "space exploration"),
    ("write a mail to sam about the history of the internet", "sam", "topic", "the history of the internet"),
    ("send an email to sam saying i will be late tomorrow", "sam", "text", "i will be late tomorrow"),
    ("email priya saying thanks for the help", "priya", "text", "thanks for the help"),
    ("send an email to sam telling him the report is ready", "sam", "text", "the report is ready"),
    ("write an email to priya that the meeting is moved to monday", "priya", "text", "the meeting is moved to monday"),
    ("i want to send an email to priya asking if she is free on friday", "priya", "text", "asking if she is free on friday"),
    ("send an email to sam letting him know i got the job", "sam", "text", "i got the job"),
    ("send an email to sam", "sam", None, ""),
    ("write an email to rahul verma", "rahul verma", None, ""),
    ("draft an email to priya", "priya", None, ""),
])
def test_requests_are_understood(said, who, kind, content):
    cmd = router.route_rules(said)
    assert cmd is not None and cmd.intent == "compose", said
    assert cmd.args["who"] == who and cmd.args["kind"] == kind and cmd.args["content"] == content


def test_a_chrome_profile_named_in_the_request_is_carried():
    cmd = router.route_rules("send an email to sam about ai using my work profile")
    assert cmd.args["profile"] == "work" and cmd.args["content"] == "ai"
    cmd = router.route_rules("write an email to priya about the trip from my personal profile")
    assert cmd.args["profile"] == "personal" and cmd.args["content"] == "the trip"


@pytest.mark.parametrize("said", [
    "read my email", "check my emails", "how many unread emails do i have", "open gmail", "show me my inbox",
    "send a message to sam about ai", "what is the weather", "send a whatsapp message to sam about the email",
])
def test_other_sentences_are_not_mistaken_for_writing_an_email(said):
    cmd = router.route_rules(said)
    assert cmd is None or cmd.intent != "compose", said


# ------------------------------------------------------------------ contacts
def test_contacts_find_by_name_part_and_sound():
    c = Contacts(PEOPLE)
    assert c.find("sam")[:2] == ("sam", "sam@example.com")
    assert c.find("rahul")[:2] == ("rahul verma", "rahul@example.com")           # a first name is enough
    assert c.find("rahul verma")[1] == "rahul@example.com"
    assert c.find("priyaa")[0] == "priya"                                          # a near miss in hearing
    assert c.find("zebediah") == ("", None, [])
    assert c.find("")[0] == ""


def test_contacts_keep_one_address_per_channel():
    c = Contacts(PEOPLE)
    assert c.find("priya", "email")[1] == "priya@example.com"
    assert c.find("priya", "whatsapp")[1] == "Priya S"
    assert c.find("priya", "telegram")[1] is None                                  # known person, no address on that channel
    assert not Contacts({})


# ------------------------------------------------------------------ the text of the email
def test_a_models_reply_is_cleaned_into_a_body_and_a_subject():
    reply = "Subject: How AI is changing work\n\nDear Sam,\n\n**AI** is changing work.\n- It automates tasks.\n\nKind regards,\n[Your Name]"
    subject, body = clean_body(reply)
    assert subject == "How AI is changing work"
    assert body == "AI is changing work.\nIt automates tasks."


def test_the_email_is_put_together_with_greeting_and_closing():
    d = Draft("email", "rahul verma", "r@example.com", "x", "topic", subject="S", body="Body.")
    assert compose.assemble(d) == "Dear Rahul,\n\nBody.\n\nKind regards,"
    assert compose.assemble(d, "C") == "Dear Rahul,\n\nBody.\n\nKind regards,\nC"


# ------------------------------------------------------------------ changing a remembered draft
@pytest.mark.parametrize("said, kind, text", [
    ("make it shorter", "shorter", ""), ("make the email shorter", "shorter", ""), ("shorten it", "shorter", ""),
    ("make it more formal", "formal", ""), ("make it a bit more casual", "casual", ""),
    ("make it longer", "longer", ""), ("expand it", "longer", ""),
    ("also mention the deadline", "add", "the deadline"), ("add that i will be away on monday", "add", "i will be away on monday"),
    ("mention the budget", "add", "the budget"), ("and also say thanks for the help", "add", "thanks for the help"),
    ("don't mention the price", "remove", "the price"), ("remove the part about the weather", "remove", "the weather"),
    ("i do not want this", "remove", ""), ("leave out the last line", "remove", "last line"),
    ("change the subject to project update", "subject", "project update"),
    ("the subject should be quarterly review", "subject", "quarterly review"),
    ("change it to priya", "to", "priya"), ("send it to priya instead", "to", "priya"),
    ("rewrite it again", "rewrite", ""), ("no change this in this email", "rewrite", ""),
    ("open it in gmail", "open", ""), ("let me see it", "open", ""),
    ("read it again", "read", ""), ("send it", "send", ""), ("send the email", "send", ""),
])
def test_what_she_says_about_an_open_draft(said, kind, text):
    got = parse_edit(router.clean(said, False), open_question=True)
    assert got is not None and got[0] == kind, (said, got)
    if text and kind != "to":
        assert got[1] == text


@pytest.mark.parametrize("said, kind", [
    ("also mention the deadline in the email", "add"), ("make the email shorter", "shorter"),
    ("send the email", "send"), ("don't mention the price in the draft", "remove"),
    ("change this in this email", "rewrite"), ("no change the email and say thanks", "rewrite"),
    ("open the email in gmail", "open"),
])
def test_with_no_question_open_a_change_must_name_the_email(said, kind):
    assert (parse_edit(router.clean(said, False), open_question=False) or ("",))[0] == kind, said


@pytest.mark.parametrize("said", ["send it", "make it shorter", "add milk to the list", "remove the folder", "mention it later",
                                  "what is the weather", "i do not want this", "open it", "read it again"])
def test_ordinary_sentences_never_change_a_draft_when_nothing_is_open(said):
    assert parse_edit(router.clean(said, False), open_question=False) is None, said


# ------------------------------------------------------------------ the whole flow in the engine
class FakeGmail:
    def __init__(self, cleared=True, fail=None):
        self.calls, self.cleared, self.fail = [], cleared, fail

    def open_draft(self, to, subject, body, profile_dir):
        if self.fail:
            raise gmail_skill.EmailError(self.fail)
        self.calls.append(("open", to, subject, body, profile_dir))
        return {"hwnd": 5, "pid": 0, "title": "Compose - Gmail"}

    def send(self, window):
        self.calls.append(("send",))
        return {"cleared": self.cleared}

    def still_open(self, window):
        return window is not None


@pytest.fixture
def jarvis(monkeypatch):
    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.persona.rng = random.Random(4)
    j.hud = FakeHud()
    j.system = control(DESKTOP + [WHATSAPP], front=3)
    j.profiles = [chrome.Profile("Default", "Personal")]
    j.gmail = FakeGmail()
    monkeypatch.setattr(engine_mail, "Contacts", lambda: Contacts(PEOPLE))
    j.written = []
    j.brain.write_message = lambda kind, instruction, channel="email", depth="normal", names=(): (
        j.written.append((kind, instruction)) or {"subject": "How AI is changing work", "body": "AI is changing how people work.\n\nIt also changes how they study.",
                                                  "source": "online" if kind == "topic" else "local", "cloud_safe": kind == "topic"})
    j.revised = []
    j.brain.revise_message = lambda body, instruction, safe, channel="email", context=None, names=(): (
        j.revised.append((instruction, safe)) or {"body": body + "\n\n[" + instruction + "]", "source": "local", "changed": True})
    return j


def said(j):
    return [d for s, d in j.events if s == "jarvis"]


def sheets(j):
    return [d for k, d in j.hud.sent if k == "briefing" and d.get("type") == "mail_draft"] if hasattr(j.hud, "sent") else []


def test_a_draft_is_read_back_and_nothing_is_sent_without_a_yes(jarvis):
    jarvis.handle("write an email to sam about how ai is changing the world today")
    assert jarvis.written == [("topic", "how ai is changing the world today")]
    assert jarvis.draft is not None and jarvis.draft.to_addr == "sam@example.com" and jarvis.draft.subject == "How AI is changing work"
    spoken = " ".join(said(jarvis))
    assert "Sam" in spoken and "How AI is changing work" in spoken and "Shall I send it" in spoken or "Send it" in spoken
    assert jarvis.gmail.calls == []                                            # not even opened yet
    assert jarvis.pending and jarvis.pending["kind"] == "mail_draft"


def test_yes_opens_gmail_with_the_filled_draft_and_sends(jarvis):
    jarvis.handle("send an email to priya about space exploration")
    jarvis.handle("yes")
    kinds = [c[0] for c in jarvis.gmail.calls]
    assert kinds == ["open", "send"]
    _o, to, subject, body, profile_dir = jarvis.gmail.calls[0]
    assert to == "priya@example.com" and subject == "How AI is changing work"
    assert body.startswith("Dear Priya,\n\nAI is changing how people work.") and body.endswith("Kind regards,\nC")   # (her name, always)
    assert profile_dir == "Default"
    assert jarvis.draft is None and jarvis.pending is None
    assert re.search(r"Sent", " ".join(said(jarvis)))


@pytest.mark.parametrize("yes", ["yes", "yeah send it", "go ahead", "send it", "sure", "yes please send it", "okay send"])
def test_many_ways_of_saying_yes_send(jarvis, yes):
    jarvis.handle("email sam about the project update")
    jarvis.handle(yes)
    assert [c[0] for c in jarvis.gmail.calls] == ["open", "send"], yes


@pytest.mark.parametrize("no", ["no", "not yet", "wait", "don't send it", "never mind", "hold on"])
def test_no_leaves_it_unsent_but_remembered(jarvis, no):
    jarvis.handle("email sam about the project update")
    jarvis.handle(no)
    assert jarvis.gmail.calls == [] and jarvis.draft is not None
    assert "Not sent" in " ".join(said(jarvis)) or "haven't sent" in " ".join(said(jarvis)) or "dropped" in " ".join(said(jarvis)).lower() or no == "never mind"


def test_drop_it_throws_the_draft_away(jarvis):
    jarvis.handle("email sam about the project update")
    jarvis.handle("drop it")
    assert jarvis.draft is None and jarvis.gmail.calls == []
    assert "thrown away" in " ".join(said(jarvis))


def test_open_it_in_gmail_opens_but_does_not_send(jarvis):
    jarvis.handle("email sam about the project update")
    jarvis.handle("open it in gmail")
    assert [c[0] for c in jarvis.gmail.calls] == ["open"]
    assert "not sent" in " ".join(said(jarvis)).lower() or "haven't sent it" in " ".join(said(jarvis))
    assert jarvis.pending and jarvis.pending["kind"] == "mail_draft"          # "send it" still refers to this draft


def test_a_change_is_applied_to_the_same_draft_and_asks_again(jarvis):
    jarvis.handle("email sam about the project update")
    jarvis.handle("make it shorter")
    assert jarvis.revised and "shorter" in jarvis.revised[0][0].lower() and "12 words now" in jarvis.revised[0][0]
    assert "[Make it clearly shorter" in jarvis.draft.body
    assert jarvis.pending["kind"] == "mail_draft"
    jarvis.handle("yes")
    assert "[Make it clearly shorter" in jarvis.gmail.calls[0][3]


def test_she_can_come_back_after_saying_no_and_change_it(jarvis):
    """The pause problem: the draft is kept, so a later 'also mention ...' edits it instead of starting over."""
    jarvis.handle("email sam about the project update")
    jarvis.handle("no")
    jarvis.handle("also mention the deadline in the email")
    assert "the deadline" in jarvis.draft.body
    jarvis.handle("yes send it")
    assert [c[0] for c in jarvis.gmail.calls] == ["open", "send"] and "the deadline" in jarvis.gmail.calls[0][3]


def test_the_draft_is_still_there_minutes_later_with_no_question_open(jarvis):
    jarvis.handle("email sam about the project update")
    jarvis.handle("no")
    jarvis.handle("no")                                                        # (the quiet question is over)
    jarvis.handle("what is two plus two")
    assert jarvis.pending is None and jarvis.draft is not None
    jarvis.handle("make the email shorter")
    assert jarvis.revised and jarvis.draft is not None


def test_an_old_draft_is_forgotten(jarvis):
    jarvis.handle("email sam about the project update")
    jarvis.pending = None
    jarvis.draft.made -= 31 * 60
    jarvis.handle("make the email shorter")
    assert jarvis.revised == []


def test_i_do_not_want_this_asks_which_part_then_removes_it(jarvis):
    jarvis.handle("email sam about the project update")
    jarvis.handle("i do not want this")
    assert jarvis.pending["kind"] == "mail_part" and "Which part" in " ".join(said(jarvis)) or "mention" in " ".join(said(jarvis))
    jarvis.handle("the part about prices")
    assert jarvis.revised and "prices" in jarvis.revised[0][0]


def test_the_subject_and_the_person_can_be_changed(jarvis):
    jarvis.handle("email sam about the project update")
    jarvis.handle("change the subject to quarterly review")
    assert jarvis.draft.subject == "Quarterly review"
    jarvis.handle("send it to priya instead")
    assert jarvis.draft.to_addr == "priya@example.com" and jarvis.revised == []


def test_an_unknown_name_is_said_plainly_and_nothing_is_written(jarvis):
    jarvis.handle("send an email to zebediah about the project update")
    assert jarvis.written == [] and "zebediah" in " ".join(said(jarvis)).lower()


def test_without_a_subject_to_write_about_he_asks_what_it_should_say(jarvis):
    jarvis.handle("send an email to sam")
    assert jarvis.pending["kind"] == "mail_what" and jarvis.written == []
    jarvis.handle("about the new office layout")
    assert jarvis.written == [("topic", "the new office layout")]
    assert jarvis.pending["kind"] == "mail_draft"


def test_her_own_words_are_kept_for_the_local_writer(jarvis):
    jarvis.handle("send an email to sam saying i will be late tomorrow because of my appointment")
    assert jarvis.written == [("text", "i will be late tomorrow because of my appointment")]
    assert jarvis.draft.cloud_safe is False


def test_with_two_chrome_profiles_it_asks_which_one_before_opening_gmail(jarvis):
    jarvis.profiles = [chrome.Profile("Default", "Personal"), chrome.Profile("Profile 1", "Work")]
    jarvis.profile_order = chrome.ordered(jarvis.profiles, None, {})
    jarvis.handle("email sam about the project update")
    jarvis.handle("yes")
    assert jarvis.gmail.calls == [] and jarvis.pending["kind"] == "profile"
    jarvis.handle("work")
    assert [c[0] for c in jarvis.gmail.calls] == ["open", "send"] and jarvis.gmail.calls[0][4] == "Profile 1"


def test_a_profile_named_in_the_request_is_used_without_asking(jarvis):
    jarvis.profiles = [chrome.Profile("Default", "Personal"), chrome.Profile("Profile 1", "Work")]
    jarvis.profile_order = chrome.ordered(jarvis.profiles, None, {})
    jarvis.handle("email sam about the project update using my work profile")
    jarvis.handle("yes")
    assert jarvis.gmail.calls[0][4] == "Profile 1"


@pytest.mark.parametrize("failure, words", [("not_found", "didn't come up"), ("no_front", "took the keyboard"), ("too_long", "too long")])
def test_a_failed_send_says_so_and_keeps_the_draft(jarvis, failure, words):
    jarvis.gmail = FakeGmail(fail=failure)
    jarvis.handle("email sam about the project update")
    jarvis.handle("yes")
    assert words in " ".join(said(jarvis)) and jarvis.draft is not None
    assert jarvis.pending and jarvis.pending["kind"] == "mail_draft"


def test_an_unconfirmed_send_says_to_check(jarvis):
    jarvis.gmail = FakeGmail(cleared=False)
    jarvis.handle("email sam about the project update")
    jarvis.handle("yes")
    assert "check Gmail" in " ".join(said(jarvis))


def test_the_log_never_keeps_the_words_of_an_email(jarvis):
    cmd = router.route_rules("send an email to sam saying the secret plan is on")
    logged = jarvis._log_args(cmd)
    assert "sam" not in str(logged) and "secret" not in str(logged) and logged["content_chars"] > 0


def test_the_screen_gets_the_whole_email_but_the_address_stays_off_the_audio(jarvis):
    jarvis.handle("email sam about the project update")
    spoken = " ".join(said(jarvis))
    assert "example.com" not in spoken


# ------------------------------------------------------------------ who writes the body: the online or the local brain
class FakeCloud:
    def __init__(self, reply="Subject: AI at work\n\nAI is changing work.", usable=""):
        self.reply, self._usable, self.sent, self.failed_at, self.last_reason = reply, usable, [], 0.0, ""
        self.cfg = SimpleNamespace(enabled=True)

    def usable(self):
        return self._usable

    def complete(self, messages, max_tokens, timeout=None):
        self.sent.append(messages)
        return self.reply


def make_brain(monkeypatch, cloud, local="Subject: Local subject\n\nWritten locally."):
    from jarvis.llm import Brain
    from jarvis.persona import Persona

    brain = Brain(SimpleNamespace(model="m", keep_alive="1m", max_reply_tokens=60, max_reply_sentences=2), Persona())
    brain.cloud, brain.local_calls = cloud, []
    brain.ensure_server = lambda: True
    fake = types.ModuleType("ollama")

    def chat(model, messages, **kw):
        brain.local_calls.append(messages)
        return {"message": {"content": local}}

    fake.chat = chat
    monkeypatch.setitem(sys.modules, "ollama", fake)
    return brain


def test_a_general_topic_is_written_by_the_online_brain_and_only_the_topic_is_sent(monkeypatch):
    cloud = FakeCloud()
    brain = make_brain(monkeypatch, cloud)
    out = brain.write_message("topic", "how ai is changing the world today")
    assert out["source"] == "online" and out["subject"] == "AI at work" and out["body"] == "AI is changing work." and out["cloud_safe"]
    sent = " ".join(m["content"] for m in cloud.sent[0])
    assert "how ai is changing the world today" in sent
    for private in ("sam", "example.com", "Dear"):
        assert private not in sent.replace("Samples", "")
    assert brain.local_calls == []


@pytest.mark.parametrize("topic", ["my health and the doctor visit", "the email from my boss", "call me on 9876543210", "our home address"])
def test_with_email_text_off_a_personal_topic_is_written_on_this_laptop_only(monkeypatch, topic):
    cloud = FakeCloud()
    cloud.cfg.email_text = False
    brain = make_brain(monkeypatch, cloud)
    out = brain.write_message("topic", topic)
    assert cloud.sent == [] and out["source"] == "local" and out["cloud_safe"] is False and brain.local_calls


def test_her_own_email_words_go_online_with_names_and_addresses_hidden(monkeypatch):
    cloud = FakeCloud(reply="Subject: Leave request\n\nI request leave. [PERSON_1] will cover; reach me at [PHONE_1].")
    brain = make_brain(monkeypatch, cloud)
    out = brain.write_message("text", "i am on leave from 2 to 4 december because of a family wedding, priya will cover, "
                                      "call 98765 43210 or mail me at me@example.com", names=["priya"])
    sent = " ".join(m["content"] for m in cloud.sent[0])
    assert "priya" not in sent.lower() and "98765" not in sent and "me@example.com" not in sent
    assert "[PERSON_1]" in sent and "2 to 4 december" in sent and "family wedding" in sent          # every point, nothing hidden but names
    assert out["source"] == "online" and "Priya will cover" in out["body"] and "98765 43210" in out["body"]


def test_with_email_text_switched_off_her_words_stay_local(monkeypatch):
    cloud = FakeCloud()
    cloud.cfg.email_text = False
    brain = make_brain(monkeypatch, cloud)
    out = brain.write_message("text", "the report is ready")
    assert cloud.sent == [] and out["source"] == "local"


def test_her_own_words_for_a_whatsapp_message_never_go_online(monkeypatch):
    cloud = FakeCloud()
    brain = make_brain(monkeypatch, cloud)
    assert brain.write_message("text", "the report is ready", "whatsapp")["source"] == "local" and cloud.sent == []


def test_the_email_writer_has_no_word_limit_and_keeps_every_point():
    from jarvis.llm import _MAIL_TEXT_SYSTEM, _topic_system

    assert "no word limit" in _MAIL_TEXT_SYSTEM and "EVERY point" in _MAIL_TEXT_SYSTEM and "never invent" in _MAIL_TEXT_SYSTEM
    assert "no word limit" in _topic_system(False, "normal", "today") and "words)" not in _topic_system(False, "long", "today")


def test_if_the_online_brain_is_off_or_fails_the_local_one_writes(monkeypatch):
    for cloud in (FakeCloud(usable="no API key yet"), type("Boom", (FakeCloud,), {"complete": lambda *a, **k: (_ for _ in ()).throw(OSError("net"))})()):
        brain = make_brain(monkeypatch, cloud)
        out = brain.write_message("topic", "how rainbows form")
        assert out["source"] == "local" and out["body"] == "Written locally."


def test_an_email_change_sees_the_request_every_earlier_change_and_the_current_text(monkeypatch):
    cloud = FakeCloud(reply="Subject: Leave request, 2 to 5 December\n\nA new body.")
    brain = make_brain(monkeypatch, cloud)
    out = brain.revise_message("Body about leave.", "Change the dates to 2 to 5 December", cloud_safe=False, channel="email",
                               context={"request": "leave for a wedding", "changes": ["Make it more formal", "Also mention Sam covers"],
                                        "subject": "Leave request"}, names=["sam"])
    sent = cloud.sent[0][1]["content"]
    assert "leave for a wedding" in sent and "1. Make it more formal" in sent and "2. Also mention [PERSON_1] covers" in sent
    assert "Body about leave." in sent and "Change the dates" in sent and "sam" not in sent.lower().replace("[person", "")
    assert out["source"] == "online" and out["subject"] == "Leave request, 2 to 5 December" and out["body"] == "A new body."


def test_with_email_text_off_email_changes_follow_the_privacy_check(monkeypatch):
    cloud = FakeCloud(reply="A new body.")
    cloud.cfg.email_text = False
    brain = make_brain(monkeypatch, cloud)
    assert brain.revise_message("Body.", "Make it shorter", cloud_safe=True)["source"] == "online"
    assert brain.revise_message("Body.", "Make it shorter", cloud_safe=False)["source"] == "local"
    assert brain.revise_message("Body.", "Also mention my exam on friday", cloud_safe=True)["source"] == "local"


# ------------------------------------------------------------------ the Gmail adapter
def test_the_compose_link_carries_the_recipient_subject_and_body():
    url = gmail_skill.compose_url("sam@example.com", "Q&A: update", "Line one.\n\nLine two é")
    assert url.startswith("https://mail.google.com/mail/?view=cm") and "to=sam@example.com" in url
    assert "su=Q%26A%3A%20update" in url and "body=Line%20one.%0A%0ALine%20two%20%C3%A9" in url


def test_a_very_long_email_does_not_fit_a_link():
    with pytest.raises(gmail_skill.EmailError) as caught:
        gmail_skill.compose_url("a@b.co", "s", "word " * 3000)
    assert caught.value.kind == "too_long"


def _gmail(windows, opened=None, **kw):
    system = control(windows, front=3)
    dry = hands.DryHands(pid=kw.pop("pid", 30))
    g = gmail_skill.Gmail(system, dry, open_url=lambda url, profile: (opened if opened is not None else []).append((url, profile)) or True,
                          front=lambda hwnd: True, sleep=lambda s: None, wait_s=3, **kw)
    return g, dry


def test_dry_open_returns_a_window_without_touching_anything():
    opened = []
    g, dry = _gmail(DESKTOP, opened, dry=True)
    window = g.open_draft("sam@example.com", "Hi", "Body", "Profile 1")
    assert opened and opened[0][1] == "Profile 1" and dry.calls == [] and g.send(window) == {"cleared": True}


def test_sending_presses_ctrl_enter_only_when_chrome_has_the_keyboard():
    g, dry = _gmail(DESKTOP, dry=False, pid=30)
    window = {"hwnd": 3, "pid": 30, "title": "Compose - Gmail"}
    g.send(window)
    assert ("press", "ctrl+enter") in dry.calls
    g2, dry2 = _gmail(DESKTOP, dry=False, pid=99)                                # another program has the keyboard
    with pytest.raises(gmail_skill.EmailError) as caught:
        g2.send(window)
    assert caught.value.kind == "no_front" and dry2.calls == []


def test_no_compose_window_means_nothing_is_sent():
    g, dry = _gmail(DESKTOP, dry=False)
    with pytest.raises(gmail_skill.EmailError) as caught:
        g.open_draft("sam@example.com", "Hi", "Body", None)
    assert caught.value.kind == "not_found" and dry.calls == []


def test_the_email_sheet_script_is_well_formed():
    js = open("jarvis/hud/static/system.js", encoding="utf-8").read()
    assert r"split(/\n{2,}/)" in js and "mail_draft" in js and "mail_draft" in open("jarvis/hud/static/hud.js", encoding="utf-8").read()


def test_a_personal_email_topic_is_treated_as_her_notes_and_written_online(monkeypatch):
    cloud = FakeCloud(reply="Subject: Leave request\n\nI would like to request leave.")
    brain = make_brain(monkeypatch, cloud)
    out = brain.write_message("topic", "my leave from 2 to 4 december because of my sister's wedding", names=["priya"])
    assert out["source"] == "online" and "sister's wedding" in cloud.sent[0][1]["content"]
    assert "EVERY point" in cloud.sent[0][0]["content"]                      # the notes writer, not the general-subject writer


def test_a_real_closing_sentence_is_kept_but_a_sign_off_is_not():
    subject, body = clean_body("Subject: Leave\n\nI request leave.\n\nThank you for your understanding.\n\nKind regards,\n[Your Name]")
    assert body.endswith("Thank you for your understanding.") and "Kind regards" not in body


# ------------------------------------------------------------------ contacts whose name starts with a letter ("C personal")
LETTERED = {"c personal": "a@example.com", "c college": "b@example.com", "c amit": "d@example.com", "sam": "s@example.com"}


@pytest.mark.parametrize("heard, who", [
    ("c personal", "c personal"), ("see personal", "c personal"), ("sea personal", "c personal"), ("c. personal", "c personal"),
    ("personal", "c personal"), ("see college", "c college"), ("she college", "c college"), ("c amit", "c amit"),
    ("see amit", "c amit"), ("amit", "c amit"), ("sam", "sam"),
])
def test_names_with_a_letter_are_found_however_the_letter_is_written_down(heard, who):
    assert Contacts(LETTERED).find(heard)[0] == who


def test_the_letter_alone_asks_which_one():
    name, _addr, others = Contacts(LETTERED).find("see")
    assert {name, *others} == {"c personal", "c college", "c amit"}


def test_labels_in_a_contact_name_are_not_private_names():
    from jarvis.compose import name_parts

    assert name_parts("c personal") == set() and name_parts("c college") == set() and name_parts("c amit") == {"amit"}
    assert name_parts("rahul verma") == {"rahul", "verma"} and name_parts("sam work") == {"sam"}


# ------------------------------------------------------------------ "Amit" (a person) and "C Amit" (a shared account) are two contacts
TWO_AMITS = {"amit": "dad@example.com", "c amit": "shared@example.com", "c personal": "a@example.com", "dad": "dad@example.com"}


@pytest.mark.parametrize("heard, address", [
    ("amit", "dad@example.com"), ("amit ji", "dad@example.com"), ("dad", "dad@example.com"),
    ("c amit", "shared@example.com"), ("see amit", "shared@example.com"), ("sea amit", "shared@example.com"),
    ("si amit", "shared@example.com"), ("c. amit", "shared@example.com"), ("she amit", "shared@example.com"),
])
def test_amit_and_c_amit_are_never_confused(heard, address):
    assert Contacts(TWO_AMITS).find(heard)[1] == address


def test_a_run_together_name_asks_rather_than_guesses():
    name, _addr, others = Contacts(TWO_AMITS).find("seamit")
    assert others                                                        # (he asks: C Amit or Amit?)


@pytest.mark.parametrize("said, who", [("instead send it to rahul", "rahul"), ("instead, send it to priya", "priya"),
                                        ("send it to priya instead", "priya"), ("it should go to sam", "sam"), ("to sam instead", "sam")])
def test_changing_the_person_in_many_wordings(said, who):
    assert parse_edit(router.clean(said, False), open_question=True) == ("to", who)
