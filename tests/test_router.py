"""The fast router: does each sentence become the right command?"""
import pytest

from jarvis.router import clean, is_noise, looks_actionable, route_rules, split_app_names, strip_wake_words


@pytest.mark.parametrize("said, apps", [
    ("Open WhatsApp, LinkedIn and Spotify", ["whatsapp", "linkedin", "spotify"]),
    ("Open LinkedIn, Spotify and Whatsapp.", ["linkedin", "spotify", "whatsapp"]),
    ("Hey Jarvis, open WhatsApp and Spotify", ["whatsapp", "spotify"]),
    ("Hey Jairus. Open Chrome.", ["chrome"]),
    ("hey can you open Word for me", ["word"]),
    ("launch telegram and zoom", ["telegram", "zoom"]),
    ("open whatsapp and open spotify", ["whatsapp", "spotify"]),
    ("Please open the calculator app", ["calculator"]),
    ("Open up YouTube", ["youtube"]),
])
def test_open_apps(said, apps):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == "open_apps"
    assert cmd.args["names"] == apps
    assert cmd.tier == 1


@pytest.mark.parametrize("said, feature", [
    ("Search how to make a birthday card on YouTube", "Web search"),
    ("Open LinkedIn and search Satya Nadella", "Web search"),
    ("Give me the latest news on technology", "Briefings"),
    ("What are the updates on the stock market", "Briefings"),
    ("What's the weather for the next 5 days? Can I plan a trip?", "Briefings"),
    ("Will it rain in Goa this weekend", "Briefings"),
    ("Turn off Bluetooth", "System control"),
    ("Turn off all the open apps and end all tasks", "System control"),
    ("Turn up all the open apps and end all tasks.", "System control"),   # a real mishearing
    ("close Spotify", "System control"),
    ("what's my attendance", "The college portal"),
])
def test_later_phase_features_are_recognised(said, feature):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == "not_yet"
    assert cmd.args["feature"] == feature


@pytest.mark.parametrize("said, intent", [
    ("what time is it", "time"),
    ("What's the time?", "time"),
    ("what's the date today", "date"),
    ("what day is it", "date"),
    ("What's the battery percentage on my laptop", "battery"),
    ("how much charge is left", "battery"),
    ("goodbye Jarvis", "quit"),
    ("shut down jarvis", "quit"),
    ("go to sleep", "sleep"),
    ("never mind", "cancel"),
])
def test_built_ins(said, intent):
    cmd = route_rules(said)
    assert cmd is not None and cmd.intent == intent


def test_shutting_down_the_laptop_is_not_quitting_jarvis():
    assert route_rules("shut down the laptop").intent == "not_yet"


def test_guest_mode():
    assert route_rules("guest mode on").args == {"on": True}
    assert route_rules("turn off guest mode").args == {"on": False}


@pytest.mark.parametrize("said", [
    "Good morning Jarvis, how does my day look",
    "tell me a joke",
    "what is the capital of France",
    "",
    "Hey Jarvis.",
])
def test_conversation_is_left_for_the_language_model(said):
    assert route_rules(said) is None


def test_wake_word_and_j_prefix():
    assert strip_wake_words("Hey Jarvis, open Spotify") == "open Spotify"
    assert strip_wake_words("Jarvis open Spotify") == "open Spotify"
    assert strip_wake_words("J, what time is it", follow_up=True) == "what time is it"
    assert strip_wake_words("Hey G. open Spotify", follow_up=True) == "open Spotify"
    # Outside the follow-up window a leading "J" is left alone.
    assert strip_wake_words("J what time is it") == "J what time is it"
    assert route_rules("Jay, open spotify", follow_up=True).intent == "open_apps"


@pytest.mark.parametrize("heard, rest", [
    ("Jovis", ""),                                   # real mishearings of "Jarvis" from the tests
    ("Hey Jairus.", ""),
    ("Hey Jarvis, open WhatsApp and Spotify.", "open WhatsApp and Spotify."),
    ("Jervis what time is it", "what time is it"),
    ("Open Spotify", "Open Spotify"),                # nothing to strip
])
def test_wake_word_is_removed_however_it_was_spelled(heard, rest):
    from jarvis.router import strip_heard_wake

    assert strip_heard_wake(heard) == rest


# ---- things found in C's first live voice tests (2026-11-12) ----

def test_open_then_a_second_command():
    cmd = route_rules("Could you open Calculator and calculate 5 x 5 for me?")
    assert cmd.intent == "open_apps"
    assert cmd.args == {"names": ["calculator"], "then": "calculate 5 x 5"}
    assert route_rules(cmd.args["then"]).intent == "maths"
    # Ordinary lists are unaffected.
    assert "then" not in route_rules("open whatsapp and spotify").args


def test_a_comma_after_open_is_fine():
    assert route_rules("Hey Jarvis, open, Photoshop.").args["names"] == ["photoshop"]


def test_what_can_you_do_gets_the_fixed_true_answer():
    assert route_rules("What can you do for me?").intent == "capabilities"
    assert route_rules("help").intent == "capabilities"


@pytest.mark.parametrize("heard, wake_like", [
    ("Hey, Joe is", True),              # "Hey Jarvis" as Whisper heard it in the follow-up window
    ("Hey Jarvis.", True),
    ("Jovis", True),
    ("Hello", True),
    ("What's my battery?", False),      # a real command
    ("Hey what time", False),           # short, but a real command
    ("How are you", False),
    ("Tell me a joke about cats", False),
])
def test_calling_jarvis_again_in_the_follow_up_window(heard, wake_like):
    from jarvis.router import is_wake_like

    assert is_wake_like(heard) is wake_like


def test_misheard_wake_word_is_removed_in_the_follow_up_window():
    assert strip_wake_words("Hey, Travis, tell me a joke.", follow_up=True) == "tell me a joke."
    # Without a greeting first, a name is left alone.
    assert strip_wake_words("Travis called me today", follow_up=True) == "Travis called me today"
    # And outside the follow-up window nothing fuzzy happens at all.
    assert strip_wake_words("Hey, Travis, tell me a joke.") == "Hey, Travis, tell me a joke."


def test_microphone_boost():
    import numpy as np

    from jarvis.listen import gain_for

    loud = np.full(16000, 0.6, np.float32)           # laptop mic level
    quiet = np.full(16000, 0.05, np.float32)         # headset level
    assert gain_for(loud) == pytest.approx(1.17, abs=0.05)
    assert gain_for(quiet) == pytest.approx(14.0, abs=0.5)
    assert gain_for(np.zeros(16000, np.float32)) == 1.0
    assert gain_for((quiet * 32768).astype(np.int16)) == pytest.approx(14.0, abs=0.5)


def test_helpers():
    assert clean("Hey, so, could you open Word, please?") == "open word"
    assert split_app_names("the whatsapp app, linkedin and also spotify") == ["whatsapp", "linkedin", "spotify"]
    assert is_noise("Thank you.") and is_noise("") and not is_noise("open spotify")
    assert looks_actionable("could you turn the thing on") and not looks_actionable("how are you today")
