"""The online-brain gate: only plain chat with nothing personal may go out; everything else stays on the local model.
Names used here are made up."""
from types import SimpleNamespace

import pytest

from jarvis import cloud as cloud_mod
from jarvis.cloud import CloudBrain, privacy_check
from jarvis.llm import Brain
from jarvis.persona import Persona

NO_NAMES: set[str] = set()


@pytest.mark.parametrize("question", [
    "why is the sky blue",
    "explain how a rainbow forms",
    "what is the difference between a virus and a bacterium",
    "tell me a joke about cats",
    "how does compound interest work",
    "who wrote Pride and Prejudice",
])
def test_plain_questions_may_go_out(question):
    assert privacy_check(question, NO_NAMES) == ""


@pytest.mark.parametrize("question", [
    "what did my boss say in the email",
    "read my messages",
    "what is on my screen",
    "is my battery low",
    "email sam.example@gmail.com about it",
    "call 9876543210 for me",
    "open https://example.com/page and explain it",
    "what's in my downloads folder",
    "my friend is upset what should i say",
    "how much storage do i have",
    "my password is hunter two what now",
    "whatsapp priya about dinner",
    "the otp is 482913",
])
def test_personal_questions_stay_local(question):
    assert privacy_check(question, NO_NAMES) != ""


def test_a_name_from_her_private_files_keeps_a_question_local():
    assert privacy_check("is rahul a good name for a dog", {"rahul"}) != ""
    assert privacy_check("is max a good name for a dog", {"rahul"}) == ""


def test_contact_and_home_names_are_read_from_her_private_files(monkeypatch):
    files = {"local_contacts": {"rahul verma": "x@example.com", "sam": "s@example.com"}, "local_home": {"city": "Springfield"}}
    monkeypatch.setattr(cloud_mod, "load_yaml", lambda name: files.get(name, {}))
    names = cloud_mod._private_names()
    assert {"rahul", "verma", "sam", "springfield"} <= names
    assert privacy_check("tell me about springfield history", None) != ""


# ---- the Brain: which model answers
class FakeCloud(CloudBrain):
    def __init__(self, reply=("Because of light scattering. ", "It is rather lovely."), key="sk-test", enabled=True, fail=False):
        super().__init__(SimpleNamespace(enabled=enabled, model="deepseek-chat", timeout_s=1))
        self.reply, self.key, self.fail, self.calls = reply, key, fail, []

    def api_key(self):
        return self.key

    def stream(self, messages, max_tokens):
        self.calls.append(messages)
        if self.fail:
            raise OSError("no network")
        yield from self.reply


def make_brain(monkeypatch, cloud, local_reply=("Locally answered.",)):
    brain = Brain(SimpleNamespace(model="m", keep_alive="1m", max_reply_tokens=60, max_reply_sentences=2), Persona())
    brain.cloud = cloud
    brain.local_calls = []
    brain.ensure_server = lambda: True

    import sys
    import types

    fake = types.ModuleType("ollama")

    def chat(model, messages, stream=False, **kw):
        brain.local_calls.append(messages)
        return iter({"message": {"content": piece}} for piece in local_reply)

    fake.chat = chat
    monkeypatch.setitem(sys.modules, "ollama", fake)
    return brain


def test_a_plain_question_is_answered_by_the_online_brain(monkeypatch):
    cloud = FakeCloud()
    brain = make_brain(monkeypatch, cloud)
    said = list(brain.chat("why is the sky blue"))
    assert said and brain.last_source == "online" and brain.local_calls == []
    assert cloud.calls[0][-1] == {"role": "user", "content": "why is the sky blue"}


def test_a_personal_question_never_reaches_the_cloud(monkeypatch):
    cloud = FakeCloud()
    brain = make_brain(monkeypatch, cloud)
    list(brain.chat("what did my boss say in the email"))
    assert cloud.calls == [] and brain.last_source == "local" and len(brain.local_calls) == 1
    assert "privat" not in cloud.last_reason and cloud.last_reason          # a reason is recorded for the [timing] line


def test_a_time_question_goes_online_with_the_date_and_time(monkeypatch):
    """The note holds only the date and time (the battery was taken out of it), so "how are you today" need not stay local."""
    cloud = FakeCloud()
    brain = make_brain(monkeypatch, cloud)
    list(brain.chat("how are you today", now="Saturday 28 November 2026, 9 PM."))
    assert brain.last_source == "online" and cloud.calls[0][-1]["content"].startswith("[Now: Saturday 28 November 2026")


@pytest.mark.parametrize("kwargs", [{"key": ""}, {"enabled": False}])
def test_no_key_or_switched_off_means_local(monkeypatch, kwargs):
    cloud = FakeCloud(**kwargs)
    brain = make_brain(monkeypatch, cloud)
    list(brain.chat("why is the sky blue"))
    assert cloud.calls == [] and brain.last_source == "local"


def test_a_placeholder_key_counts_as_no_key(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr(cloud_mod, "load_yaml", lambda name: {"api_key": "PASTE_YOUR_KEY_HERE"})
    assert CloudBrain(SimpleNamespace(enabled=True)).api_key() == ""
    monkeypatch.setattr(cloud_mod, "load_yaml", lambda name: {"api_key": "sk-abc123"})
    assert CloudBrain(SimpleNamespace(enabled=True)).api_key() == "sk-abc123"


def test_a_failed_cloud_call_falls_back_to_the_local_model(monkeypatch):
    cloud = FakeCloud(fail=True)
    brain = make_brain(monkeypatch, cloud)
    said = list(brain.chat("why is the sky blue"))
    assert said == ["Locally answered."] and brain.last_source == "local"
    list(brain.chat("why is grass green"))                   # it is not retried for a minute
    assert len(cloud.calls) == 1


def test_private_turns_never_enter_what_the_cloud_sees_later(monkeypatch):
    cloud = FakeCloud()
    brain = make_brain(monkeypatch, cloud)
    list(brain.chat("my friend is upset what should i say"))            # local, and private
    list(brain.chat("why is the sky blue"))
    sent = " ".join(m["content"] for m in cloud.calls[0])
    assert "upset" not in sent
    list(brain.chat("and why are sunsets red"))                         # the clean earlier turn is context now
    assert any(m["content"] == "why is the sky blue" for m in cloud.calls[1])
    assert any("upset" in m["content"] for m in brain.history)          # (the local model still remembers everything)


def test_what_is_sent_has_no_name_or_time_note(monkeypatch):
    cloud = FakeCloud()
    brain = make_brain(monkeypatch, cloud)
    list(brain.chat("why is the sky blue", name="C"))
    assert all("C" != m["content"] and "[" not in m["content"][:2] for m in cloud.calls[0][1:])
