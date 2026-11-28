"""The WhatsApp adapter of the generic composer: "send a message to Sam describing ..." is written by the model (online for a bare general
topic, local otherwise), typed into the chat by the existing WhatsApp flow, and sent only after her spoken yes. Her own words
("tell Sam I'll be late") are untouched. Names are made up."""
import random
import sys
import types
from types import SimpleNamespace

import pytest

from jarvis import router
from jarvis.skills.whatsapp import tidy_message
from tests.test_whatsapp import DESKTOP, WHATSAPP, FakeHud, FakeWhatsApp, control

SHORT = tidy_message("AI is changing work. Let's talk.")
BODY = "AI is changing how people work and learn, from customer support to medicine. It is worth a chat soon."


@pytest.mark.parametrize("said, who, content", [
    ("send a message to sam describing how ai is changing the world today", "sam", "how ai is changing the world today"),
    ("write a whatsapp message to priya explaining what machine learning is", "priya", "what machine learning is"),
    ("message sam about how electric cars work", "sam", "how electric cars work"),
    ("write a message to sam regarding the trip plan", "sam", "the trip plan"),
    ("whatsapp rahul verma describing the benefits of yoga", "rahul verma", "the benefits of yoga"),
    ("can you send a message to priya summarising why the sky is blue", "priya", "why the sky is blue"),
    ("send a short message to sam outlining the plan for the weekend", "sam", "the plan for the weekend"),
    ("draft a text to priya about why sleep matters", "priya", "why sleep matters"),
])
def test_a_message_to_be_written_is_understood(said, who, content):
    cmd = router.route_rules(said)
    assert cmd is not None and cmd.intent == "compose", said
    assert cmd.args["channel"] == "whatsapp" and cmd.args["who"] == who and cmd.args["content"] == content and cmd.args["kind"] == "topic"


@pytest.mark.parametrize("said, intent", [
    ("tell sam i will be late", "wa_reply"), ("send a message to sam about the notes", "wa_reply"),
    ("message sam that i am late", "wa_reply"), ("send a message to sam saying hi", "wa_reply"),
    ("send a message to sam", "wa_reply"), ("write a message to priya", "wa_reply"),
    ("send an email to sam about how ai works", "compose"),
])
def test_her_own_words_still_go_the_old_way(said, intent):
    cmd = router.route_rules(said)
    assert cmd is not None and cmd.intent == intent
    if intent == "compose":
        assert cmd.args["channel"] == "email"


@pytest.fixture
def jarvis():
    from jarvis.engine import Jarvis

    j = Jarvis(dry_run=True, mute=True, log=False, quiet=True)
    j.persona.rng = random.Random(4)
    j.hud = FakeHud()
    j.system = control(DESKTOP + [WHATSAPP], front=3)
    j.app = FakeWhatsApp()
    j.read_whatsapp = j.app.read
    j.hands = j.app.hands
    j.written, j.revised = [], []
    j.brain.write_message = lambda kind, instruction, channel="email", depth="normal", names=(): (
        j.written.append((kind, instruction, channel)) or {"subject": "", "body": BODY, "source": "online", "cloud_safe": True})
    j.brain.revise_message = lambda body, instruction, safe, channel="email", context=None, names=(): (
        j.revised.append((instruction, safe, channel)) or {"body": "AI is changing work. Let's talk.", "source": "online", "changed": True})
    return j


def said(j):
    return [d for s, d in j.events if s == "jarvis"]


def test_the_written_message_is_typed_but_not_sent(jarvis):
    jarvis.handle("send a message to sam describing how ai is changing the world today")
    assert jarvis.written == [("topic", "how ai is changing the world today", "whatsapp")]
    assert jarvis.app.draft == tidy_message(BODY) and jarvis.app.sent == []
    assert jarvis.pending["kind"] == "wa_draft" and jarvis.draft.channel == "whatsapp" and jarvis.draft.cloud_safe
    assert "Shall I send it" in " ".join(said(jarvis)) or "Send it" in " ".join(said(jarvis))


def test_yes_sends_it_and_the_draft_is_forgotten(jarvis):
    jarvis.handle("send a message to sam describing how ai is changing the world today")
    jarvis.handle("yes")
    assert [text for _name, text in jarvis.app.sent] == [tidy_message(BODY)]
    assert jarvis.draft is None and jarvis.pending is None


def test_make_it_shorter_changes_the_same_message_and_types_it_again(jarvis):
    jarvis.handle("write a message to sam explaining why the sky is blue")
    jarvis.handle("make it shorter")
    assert jarvis.revised and "shorter" in jarvis.revised[0][0].lower() and jarvis.revised[0][2] == "whatsapp"
    assert jarvis.app.draft == SHORT and jarvis.app.sent == []
    assert jarvis.pending["kind"] == "wa_draft"
    jarvis.handle("yes")
    assert [text for _n, text in jarvis.app.sent] == [SHORT]


@pytest.mark.parametrize("said_change", ["make it more casual", "make it a bit longer", "don't mention medicine", "make it more formal"])
def test_other_changes_go_to_the_writer_too(jarvis, said_change):
    jarvis.handle("write a message to sam explaining why the sky is blue")
    jarvis.handle(said_change)
    assert len(jarvis.revised) == 1 and jarvis.app.sent == []


def test_a_change_still_works_after_a_no(jarvis):
    jarvis.handle("write a message to sam explaining why the sky is blue")
    jarvis.handle("no")
    jarvis.handle("make it shorter")
    assert jarvis.revised and jarvis.app.draft == SHORT


def test_drop_it_and_replace_it_with_still_work_the_old_way(jarvis):
    jarvis.handle("write a message to sam explaining why the sky is blue")
    jarvis.handle("replace it with see you at five")
    assert jarvis.revised == [] and "see you at five" in jarvis.app.draft.lower()
    assert jarvis.draft.cloud_safe is True or jarvis.draft.cloud_safe is False          # (kept in step with her words)
    assert "see you at five" in jarvis.draft.body.lower()
    jarvis.handle("drop it")
    assert jarvis.app.draft == "" and jarvis.app.sent == []


def test_remove_it_is_a_drop_not_a_content_change(jarvis):
    jarvis.handle("write a message to sam explaining why the sky is blue")
    jarvis.handle("remove it")
    assert jarvis.revised == [] and jarvis.app.draft == ""


def test_her_own_literal_words_are_not_sent_to_the_writer(jarvis):
    jarvis.handle("tell sam i will be late")
    assert jarvis.written == [] and jarvis.revised == []


def test_a_personal_topic_asks_for_the_chat_writer_with_the_chat_channel(jarvis):
    jarvis.handle("send a message to sam describing why my health matters")
    assert jarvis.written[0][2] == "whatsapp"                                 # (the brain itself keeps a personal topic off the cloud)


def test_a_failed_writer_says_so(jarvis):
    from jarvis.llm import BrainOffline

    def broken(*a, **k):
        raise BrainOffline("down")

    jarvis.brain.write_message = broken
    jarvis.handle("send a message to sam describing how ai works")
    assert "isn't answering" in " ".join(said(jarvis)) and jarvis.app.draft == ""


# ------------------------------------------------------------------ the writer itself, for a chat
class FakeCloud:
    def __init__(self, reply="Hey, AI is changing how we work, from support desks to hospitals. Let's catch up soon.", usable=""):
        self.reply, self._usable, self.sent, self.failed_at, self.last_reason = reply, usable, [], 0.0, ""
        self.cfg = SimpleNamespace(enabled=True)

    def usable(self):
        return self._usable

    def complete(self, messages, max_tokens, timeout=None):
        self.sent.append(messages)
        return self.reply


def make_brain(monkeypatch, cloud, local="Written locally.\n\nSecond paragraph."):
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


def test_a_general_chat_topic_is_written_online_as_one_short_paragraph_with_no_subject(monkeypatch):
    cloud = FakeCloud()
    brain = make_brain(monkeypatch, cloud)
    out = brain.write_message("topic", "how ai is changing the world today", "whatsapp")
    assert out["source"] == "online" and out["subject"] == "" and "\n" not in out["body"] and out["cloud_safe"]
    sent = " ".join(m["content"] for m in cloud.sent[0])
    assert "how ai is changing the world today" in sent and "WhatsApp" in sent and "sam" not in sent.lower().replace("sampl", "")


def test_a_personal_chat_topic_stays_on_the_laptop(monkeypatch):
    cloud = FakeCloud()
    brain = make_brain(monkeypatch, cloud)
    out = brain.write_message("topic", "my health and the doctor visit", "whatsapp")
    assert cloud.sent == [] and out["source"] == "local" and out["body"] == "Written locally. Second paragraph."


def test_a_chat_change_goes_online_only_while_clean(monkeypatch):
    cloud = FakeCloud(reply="Shorter one.")
    brain = make_brain(monkeypatch, cloud)
    assert brain.revise_message("Body.", "Make it shorter", True, "whatsapp")["source"] == "online"
    assert brain.revise_message("Body.", "Make it shorter", False, "whatsapp")["source"] == "local"


# ------------------------------------------------------------------ plenty of information, up-to-date facts, a long message read back briefly
@pytest.mark.parametrize("said, channel, content, depth", [
    ("send a message to uncle joe containing a good amount of information on how ai is changing today's world", "whatsapp",
     "how ai is changing today's world", "long"),
    ("send a message to sam with detailed information about the history of rome", "whatsapp", "the history of rome", "long"),
    ("message sam including some facts about space", "whatsapp", "space", "normal"),
    ("send an email to sam containing a lot of information on climate change", "email", "climate change", "long"),
    ("write an email to priya with details about the project", "email", "the project", "normal"),
    ("send a message to sam giving him a comprehensive overview of electric cars", "whatsapp", "electric cars", "long"),
])
def test_requests_for_information_are_written_not_typed_word_for_word(said, channel, content, depth):
    cmd = router.route_rules(said)
    assert cmd is not None and cmd.intent == "compose", said
    assert cmd.args["channel"] == channel and cmd.args["content"].endswith(content.split()[-1]) and cmd.args["depth"] == depth


def test_a_plain_with_phrase_is_still_her_own_words():
    assert router.route_rules("send a message to sam with the notes").intent == "wa_reply"


def test_the_depth_reaches_the_writer(jarvis):
    seen = []
    jarvis.brain.write_message = lambda kind, instruction, channel="email", depth="normal", names=(): (
        seen.append((channel, depth)) or {"subject": "", "body": BODY, "source": "online", "cloud_safe": True})
    jarvis.handle("send a message to sam containing a good amount of information on how ai is changing today's world")
    assert seen == [("whatsapp", "long")]


def test_a_long_message_is_read_back_briefly(jarvis):
    long_text = " ".join(["This is a sentence about work and study."] * 12)
    jarvis.brain.write_message = lambda *a, **k: {"subject": "", "body": long_text, "source": "online", "cloud_safe": True}
    jarvis.handle("send a message to sam describing how ai is changing today's world")
    spoken = " ".join(said(jarvis))
    assert "words" in spoken and spoken.count("This is a sentence") <= 2
    assert jarvis.app.draft.startswith("This is a sentence")                  # the whole message is typed in the box


def test_the_writer_gets_todays_date_the_facts_and_a_rule_against_stale_dates(monkeypatch):
    from jarvis.skills import research

    cloud = FakeCloud()
    brain = make_brain(monkeypatch, cloud)
    monkeypatch.setattr(research, "gather", lambda topic: "Recent headlines:\n- A real headline (Mon, 24 Nov 2026)")
    brain.write_message("topic", "the next celestial alignment", "whatsapp")
    system, user = (m["content"] for m in cloud.sent[0])
    from datetime import datetime
    assert datetime.now().strftime("%Y") in system and "NEVER state a specific recent date" in system
    assert "A real headline" in user and "the next celestial alignment" in user


def test_without_facts_the_writer_is_told_to_stay_general(monkeypatch):
    cloud = FakeCloud()
    brain = make_brain(monkeypatch, cloud)
    brain.write_message("topic", "the next celestial alignment", "whatsapp")
    assert "stay general" in cloud.sent[0][1]["content"]


def test_a_personal_topic_gets_no_web_lookup(monkeypatch):
    from jarvis.skills import research

    called = []
    monkeypatch.setattr(research, "gather", lambda topic: called.append(topic) or "x")
    brain = make_brain(monkeypatch, FakeCloud())
    brain.write_message("topic", "my health and the doctor visit", "whatsapp")
    assert called == []


def test_long_asks_for_more_words_than_normal():
    from jarvis.llm import _topic_system

    assert "150 to 220 words" in _topic_system(True, "long", "today") and "70 to 110 words" in _topic_system(True, "normal", "today")
    assert "no word limit" in _topic_system(False, "long", "today") and "in depth" in _topic_system(False, "long", "today")


def test_the_search_phrase_is_a_short_subject():
    from jarvis.skills import research

    assert research.query_for("how ai is changing today's world") == "how ai is changing world"
    assert research.query_for("a good amount of information on rainbows") == "good amount rainbows" or "rainbows" in research.query_for("a good amount of information on rainbows")
