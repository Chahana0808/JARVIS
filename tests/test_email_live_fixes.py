"""Fixes from C's live email test (2026-11-28): chat recognised at once, a new email is never an edit of the old one, no name given,
a misheard name, the subject, "shorter" really shorter, her name under the email, the profile asked once, open then send, and
dictation pauses. All names and addresses are made up."""
import random
import re

import pytest

from jarvis import engine_mail, router
from jarvis.compose import Contacts
from jarvis.skills import chrome
from jarvis.skills import email as gmail_skill

from tests.test_email import FakeGmail, said
from tests.test_whatsapp import DESKTOP, WHATSAPP, FakeHud, control

PEOPLE = {"sam": "sam@example.com", "priya": "priya@example.com", "meera": "meera@example.com", "rahul verma": "rahul@example.com"}


# ------------------------------------------------------------------ chat is recognised at once
@pytest.mark.parametrize("said_", ["how are you today", "hey jarvis how are you doing today", "why is the sky blue",
                                   "what is quantum computing", "tell me a joke", "explain how vaccines work", "who invented the telephone",
                                   "can you explain black holes", "how does a rainbow form", "what do you think about ai"])
def test_questions_and_small_talk_go_straight_to_chat(said_):
    assert router.looks_like_chat(said_), said_


@pytest.mark.parametrize("said_", ["what time is it", "what's my battery", "how far is mumbai", "open chrome", "what's the weather",
                                   "how do i open my downloads", "send an email to sam", "what is on my screen", "play some music"])
def test_commands_are_not_taken_for_chat(said_):
    assert not router.looks_like_chat(said_), said_


@pytest.fixture
def jarvis(monkeypatch):
    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.persona.rng = random.Random(4)
    j.hud = FakeHud()
    j.system = control(DESKTOP + [WHATSAPP], front=3)
    j.profiles = [chrome.Profile("Default", "Personal"), chrome.Profile("Profile 1", "Work")]
    j.profile_order = chrome.ordered(j.profiles, None, {})
    j.gmail = FakeGmail()
    monkeypatch.setattr(engine_mail, "Contacts", lambda: Contacts(PEOPLE))
    j.written, j.revised, j.subjects = [], [], []

    def write(kind, instruction, channel="email", depth="normal", names=()):
        j.written.append((kind, instruction))
        body = " ".join(["This sentence is about the matter at hand."] * 10)
        return {"subject": "About the matter", "body": body, "source": "online", "cloud_safe": False}

    def revise(body, instruction, safe, channel="email", context=None, names=()):
        j.revised.append((instruction, context))
        return {"body": "Shorter now. Only key points.", "subject": "", "source": "online", "changed": True}

    j.brain.write_message, j.brain.revise_message = write, revise
    j.brain.rewrite_subject = lambda subject, body, how="", names=(): j.subjects.append(how) or "Leave request, 2 to 4 December"
    return j


def test_how_are_you_today_skips_the_second_opinion_and_the_classifier(jarvis):
    asked = []
    jarvis.stt.careful = lambda audio: asked.append("careful") or "how are you today"
    jarvis._ask_brain_to_route = lambda text: asked.append("classifier")
    jarvis.brain.chat = lambda text, name=None, now="": iter(["Very well, thank you."])
    jarvis.handle("How are you today?", audio=object())
    assert asked == [] and ("understood", "chat  (via fast)") in jarvis.events


# ------------------------------------------------------------------ a new email is a new email
def test_a_new_email_while_a_draft_waits_starts_a_new_draft(jarvis):
    jarvis.handle("write an email to sam about how ai is changing the world")
    jarvis.handle("write an email to priya that i will not be attending the seminar tomorrow")
    assert jarvis.revised == [] and jarvis.draft.to_addr == "priya@example.com"
    assert jarvis.written[-1] == ("text", "i will not be attending the seminar tomorrow")
    assert "new email" in " ".join(said(jarvis)).lower()


def test_a_new_email_after_saying_no_is_still_a_new_email(jarvis):
    jarvis.handle("write an email to sam about the project")
    jarvis.handle("no")
    jarvis.handle("no")
    jarvis.handle("write an email to priya about my leave")
    assert jarvis.revised == [] and jarvis.draft.to_addr == "priya@example.com"


def test_make_the_email_shorter_is_a_change_not_an_email_to_someone():
    cmd = router.route_rules("make the email shorter")
    assert cmd is None or cmd.intent != "compose"


# ------------------------------------------------------------------ no name, a misheard name
@pytest.mark.parametrize("said_", [
    "draft an email that i will be on leave for the next three days because of my health",
    "send an email that i will be on leave for next three days",
    "write an email about a leave for next three days because of my sick health",
    "compose an email saying the report is late",
])
def test_an_email_without_a_name_is_understood(said_):
    cmd = router.route_rules(said_)
    assert cmd is not None and cmd.intent == "compose" and cmd.args["who"] == "" and cmd.args["content"]


def test_without_a_name_he_asks_who_then_writes(jarvis):
    jarvis.handle("draft an email that i will be on leave for the next three days because of my health")
    assert jarvis.pending["kind"] == "mail_who" and jarvis.written == []
    jarvis.handle("to priya")
    assert jarvis.written and jarvis.draft.to_addr == "priya@example.com"


@pytest.mark.parametrize("heard", ["mira", "myra"])          # ("meara" is close enough to be found directly)
def test_a_misheard_name_is_offered_not_guessed(jarvis, heard):
    jarvis.handle(f"send an email to {heard} saying i will be late tomorrow")
    assert jarvis.pending["kind"] == "mail_name_yes" and jarvis.written == [] and "Meera" in " ".join(said(jarvis))
    jarvis.handle("yes")
    assert jarvis.draft.to_addr == "meera@example.com"


def test_no_to_the_suggestion_writes_nothing(jarvis):
    jarvis.handle("send an email to mira saying i will be late tomorrow")
    jarvis.handle("no")
    assert jarvis.written == [] and jarvis.draft is None


def test_saying_misheard_as_sending_still_works():
    cmd = router.route_rules("send an email to sam sending i will be late tomorrow")
    assert cmd.intent == "compose" and cmd.args["who"] == "sam" and cmd.args["content"] == "i will be late tomorrow"


# ------------------------------------------------------------------ the subject
@pytest.mark.parametrize("ask", ["can you change the subject", "change the subject", "make the subject a little shorter and to the point",
                                 "give it a better subject", "change the subject to something more formal"])
def test_a_described_subject_is_written_by_the_model(jarvis, ask):
    jarvis.handle("write an email to sam about my leave")
    jarvis.handle(ask)
    assert jarvis.subjects and jarvis.draft.subject == "Leave request, 2 to 4 December"


def test_a_dictated_subject_is_used_as_it_is(jarvis):
    jarvis.handle("write an email to sam about my leave")
    jarvis.handle("change the subject to project update")
    assert jarvis.subjects == [] and jarvis.draft.subject == "Project update"


# ------------------------------------------------------------------ shorter is really shorter, and says so
def test_shorter_gives_a_word_target_and_reports_the_new_size(jarvis):
    jarvis.handle("write an email to sam about my leave")
    jarvis.handle("make it shorter")
    instruction, context = jarvis.revised[0]
    assert "80 words now" in instruction and "at most 44 words" in instruction
    assert re.search(r"80 words.*5|5 now|from 80", " ".join(said(jarvis)))
    assert context["request"] == "my leave"


# ------------------------------------------------------------------ her name under every email
def test_her_name_is_always_under_the_email(jarvis):
    jarvis.handle("write an email to sam about my leave")
    jarvis.handle("yes")
    jarvis.handle("personal")
    assert jarvis.gmail.calls[0][3].endswith("Kind regards,\nC")


def test_sign_my_emails_as_sets_the_name(jarvis, monkeypatch, tmp_path):
    from jarvis import settings

    monkeypatch.setattr(settings, "CONFIG", tmp_path)
    monkeypatch.setattr(engine_mail, "load_yaml", lambda name: {"sign_name": "Sam Bhatt"} if name == "local_email" else {})
    cmd = router.route_rules("sign my emails as sam bhatt")
    assert cmd.intent == "mail_sign" and cmd.args["name"] == "sam bhatt"
    jarvis.handle("sign my emails as sam bhatt")
    assert "Sam Bhatt" in (tmp_path / "local_email.yaml").read_text(encoding="utf-8")
    assert "Sam Bhatt" in " ".join(said(jarvis)) and jarvis._sign_name() == "Sam Bhatt"


# ------------------------------------------------------------------ the profile is asked once; open, then send
def test_the_profile_is_asked_once_and_open_then_send_sends_that_page(jarvis):
    jarvis.handle("write an email to sam about my leave")
    jarvis.handle("open it in gmail")
    assert jarvis.pending["kind"] == "profile"
    jarvis.handle("work")
    assert [c[0] for c in jarvis.gmail.calls] == ["open"] and jarvis.gmail.calls[0][4] == "Profile 1"
    assert jarvis.pending["kind"] == "mail_draft"
    jarvis.handle("send")
    assert [c[0] for c in jarvis.gmail.calls] == ["open", "send"]                # no second page, no second profile question


def test_a_profile_named_with_the_request_is_not_asked(jarvis):
    jarvis.handle("write an email to sam about my leave from my work profile")
    jarvis.handle("yes")
    assert jarvis.gmail.calls[0][4] == "Profile 1"


def test_drop_it_after_opening_drops_the_draft(jarvis):
    jarvis.handle("write an email to sam about my leave")
    jarvis.handle("open it in gmail")
    jarvis.handle("personal")
    jarvis.handle("drop it")
    assert jarvis.draft is None


# ------------------------------------------------------------------ Gmail opened as a new TAB in a Chrome window that is already open
class TabbedSystem:
    def __init__(self):
        self.title = "Inbox - Gmail - Google Chrome - Work"

    def apps(self):
        return [{"exe": "chrome", "name": "Google Chrome", "hwnds": [42], "titles": [self.title], "pids": [7], "protected": False}]


def test_a_compose_tab_in_an_open_chrome_window_is_found():
    system = TabbedSystem()

    def open_url(url, profile):
        system.title = "Compose Mail - me@example.com - Gmail - Google Chrome - Work"
        return True

    g = gmail_skill.Gmail(system, object(), open_url, front=lambda h: True, sleep=lambda s: None, wait_s=4)
    assert g.open_draft("sam@example.com", "Hi", "Body", "Profile 1")["hwnd"] == 42


def test_a_second_compose_tab_with_the_same_title_is_found_after_a_moment():
    system = TabbedSystem()
    system.title = "Compose Mail - me@example.com - Gmail - Google Chrome - Work"
    g = gmail_skill.Gmail(system, object(), lambda url, profile: True, front=lambda h: True, sleep=lambda s: None, wait_s=8)
    assert g.open_draft("sam@example.com", "Hi", "Body", None)["hwnd"] == 42


# ------------------------------------------------------------------ dictation: a pause to think does not end it
@pytest.mark.parametrize("text", ["send an email to sam that i will be on leave", "write an email about my leave because",
                                  "also mention that i have attached the reports", "send a message to sam describing"])
def test_dictation_is_recognised(jarvis, text):
    assert jarvis._is_dictation(text)


@pytest.mark.parametrize("text", ["open chrome", "what time is it", "how are you today"])
def test_ordinary_commands_are_not_dictation(jarvis, text):
    assert not jarvis._is_dictation(text)
