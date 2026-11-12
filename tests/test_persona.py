"""Names, ready-made lines, variety and text clean-up."""
import random
from datetime import datetime

from jarvis.persona import Persona, add_address, clean_for_speech, join_names
from jarvis.skills.basics import date_values, spoken_date, spoken_time, time_in_words, time_values
from jarvis.speak import split_sentences

NICKNAMES = ["Girl", "Beautiful", "Pretty Lady", "Boss"]
DATA = {
    "user_name": "C",
    "nicknames": NICKNAMES,
    "address_chance": 0.3,
    "nickname_share": 0.4,
    "lines": {
        "time": ["It's {time}.", "{time}.", "It's {time_words}."],
        "opened_one": ["{app} is open."],
        "wake_ack": ["Yes?", "At your service.", "What's up?", "Go ahead.", "How are you, {name}?"],
        "many": ["Done. {apps}."],
    },
}


def has_name(text: str) -> bool:
    return any(f", {n}" in text or text.startswith(f"{n}, ") for n in ["C"] + NICKNAMES)


def test_most_replies_carry_no_name():
    persona = Persona(DATA, rng=random.Random(7))
    replies = [persona.line("time", time="10:24 PM", time_words="24 minutes past ten") for _ in range(3000)]
    share = sum(has_name(r) for r in replies) / len(replies)
    assert 0.25 < share < 0.35                      # address_chance is 0.3
    assert "It's 10:24 PM." in replies              # the bare form is the common one


def test_when_a_name_is_used_it_is_sometimes_a_nickname_and_sits_at_either_end():
    persona = Persona(DATA, rng=random.Random(7))
    named = [r for r in (persona.line("time", time="10:24 PM", time_words="x") for _ in range(3000)) if has_name(r)]
    nick = sum(any(n in r for n in NICKNAMES) for r in named) / len(named)
    assert 0.3 < nick < 0.5                         # nickname_share is 0.4
    assert any(r.startswith("C, ") for r in named) and any(r.endswith(", C.") for r in named)


def test_names_never_come_in_consecutive_replies_when_a_gap_is_set():
    persona = Persona({**DATA, "address_chance": 0.9, "name_gap": 2}, rng=random.Random(4))
    used = [has_name(persona.line("time", time="1 PM", time_words="x")) for _ in range(600)]
    for i, named in enumerate(used):
        if named:
            assert not any(used[i + 1:i + 3])       # the next two replies carry no name
    assert 0.25 < sum(used) / len(used) < 0.36      # even at 90% chance: at most 1 in 3


def test_a_name_never_sits_in_front_of_a_list_of_apps():
    data = {**DATA, "lines": {"a": ["{apps} are open."], "b": ["{apps}. All present and correct."]}}
    persona = Persona(data, rng=random.Random(9))
    apps = "WhatsApp, LinkedIn and Spotify"
    a = {persona.line("a", apps=apps, address=True) for _ in range(60)}
    assert all(line.startswith("WhatsApp") and line.endswith(".") and has_name(line) for line in a)
    b = {persona.line("b", apps=apps, address=True) for _ in range(60)}
    assert b == {"WhatsApp, LinkedIn and Spotify. All present and correct."}


def test_the_same_line_never_comes_twice_in_a_row():
    persona = Persona(DATA, rng=random.Random(3))
    acks = [persona.line("wake_ack", address=False) for _ in range(200)]
    assert all(a != b for a, b in zip(acks, acks[1:]))
    assert len(set(acks[:5])) == 5                  # all five are used before any repeats


def test_guest_mode_and_plain_never_use_nicknames():
    persona = Persona(DATA, rng=random.Random(1))
    assert all(persona.name(plain=True) == "C" for _ in range(200))
    persona.guest_mode = True
    lines = [persona.line("time", time="1 PM", time_words="x", address=True) for _ in range(200)]
    assert all(not any(n in line for n in NICKNAMES) for line in lines)


def test_address_can_be_forced_on_or_off():
    persona = Persona(DATA, rng=random.Random(5))
    assert all(not has_name(persona.line("opened_one", app="Spotify", address=False)) for _ in range(50))
    assert all(has_name(persona.line("opened_one", app="Spotify", address=True)) for _ in range(50))


def test_a_line_with_a_name_blank_uses_the_name_exactly_there():
    persona = Persona({**DATA, "lines": {"hi": ["How are you, {name}?"]}, "nickname_share": 0})
    assert persona.line("hi") == "How are you, C?"


def test_a_name_typed_into_a_line_is_never_doubled():
    # C wrote "At your service, C." herself. No second name may be added to it.
    data = {**DATA, "lines": {"ack": ["At your service, C."], "nick": ["Yes boss, right away."]}}
    persona = Persona(data, rng=random.Random(8))
    assert {persona.line("ack", address=True) for _ in range(40)} == {"At your service, C."}
    assert {persona.line("nick", address=True) for _ in range(40)} == {"Yes boss, right away."}


def test_a_line_written_twice_counts_once():
    data = {**DATA, "lines": {"ack": ["What's up?", "Yes?", "What's up?", "Go ahead."]}}
    persona = Persona(data, rng=random.Random(8))
    assert persona.lines["ack"] == ["What's up?", "Yes?", "Go ahead."]
    acks = [persona.line("ack", address=False) for _ in range(100)]
    assert all(a != b for a, b in zip(acks, acks[1:]))


def test_where_the_name_goes():
    assert add_address("It's 10:24 PM.", "C", at_start=True) == "C, it's 10:24 PM."
    assert add_address("It's 10:24 PM.", "C", at_start=False) == "It's 10:24 PM, C."
    assert add_address("What's up?", "Girl", at_start=False) == "What's up, Girl?"
    assert add_address("Done. WhatsApp and Spotify.", "C", at_start=False) == "Done, C. WhatsApp and Spotify."
    assert add_address("I couldn't find it.", "C", at_start=True) == "C, I couldn't find it."
    # App names keep their capital letter when the name goes in front.
    assert add_address("WhatsApp is open.", "C", at_start=True, keep_capital=True) == "C, WhatsApp is open."


def test_app_names_keep_their_capitals_through_line():
    persona = Persona(DATA, rng=random.Random(2))
    lines = {persona.line("opened_one", app="WhatsApp", address=True) for _ in range(100)}
    assert all("WhatsApp" in line for line in lines)


def test_ready_lines_are_the_ones_without_blanks():
    assert Persona(DATA).ready_lines("wake_ack") == ["At your service.", "Go ahead.", "What's up?", "Yes?"]


def test_clean_for_speech():
    assert clean_for_speech("Good morning! ☀️\U0001F604") == "Good morning!"
    assert clean_for_speech("**Paris** is the capital. See https://example.com now") == "Paris is the capital. See now"
    assert clean_for_speech("Wit—dry, naturally.") == "Wit, dry, naturally."
    assert clean_for_speech("I'd be the Earl Grey — more flavour.") == "I'd be the Earl Grey, more flavour."
    assert clean_for_speech(", C, for your amusement.") == "C, for your amusement."     # seen in a live test


def test_time_in_words():
    def at(hour, minute):
        return time_in_words(datetime(2026, 11, 12, hour, minute))

    assert at(22, 0) == "ten o'clock"
    assert at(22, 1) == "just gone ten"
    assert at(22, 15) == "quarter past ten"
    assert at(22, 20) == "twenty past ten"
    assert at(22, 24) == "24 minutes past ten"
    assert at(22, 30) == "half past ten"
    assert at(22, 40) == "twenty to eleven"
    assert at(22, 45) == "quarter to eleven"
    assert at(22, 47) == "13 minutes to eleven"
    assert at(22, 59) == "almost eleven"
    assert at(12, 35) == "twenty-five to one"
    # Midnight and noon are called by name, never "twelve".
    assert at(23, 46) == "14 minutes to midnight"
    assert at(23, 50) == "ten to midnight"
    assert at(0, 0) == "midnight"
    assert at(0, 5) == "five past midnight"
    assert at(11, 58) == "almost noon"
    assert at(12, 0) == "noon"


def test_time_in_words_with_am_pm():
    from jarvis.skills.basics import time_in_words_ampm

    def at(hour, minute):
        return time_in_words_ampm(datetime(2026, 11, 12, hour, minute))

    assert at(22, 20) == "twenty past ten PM"
    assert at(9, 40) == "twenty to ten AM"
    assert at(11, 40) == "twenty to noon"          # no "PM" after noon or midnight
    assert at(23, 46) == "14 minutes to midnight"
    assert at(12, 40) == "twenty to one PM"


def test_time_and_date_values():
    values = time_values(datetime(2026, 11, 12, 22, 24))
    assert values == {"time": "10:24 PM", "time_words": "24 minutes past ten",
                      "time_words_ampm": "24 minutes past ten PM", "ampm": "PM",
                      "part_of_day": "at night", "late": False}
    assert time_values(datetime(2026, 11, 12, 2, 0))["late"] is True
    assert time_values(datetime(2026, 11, 12, 9, 0))["part_of_day"] == "in the morning"
    assert date_values(datetime(2026, 11, 12)) == {"weekday": "Thursday", "day": "12th", "month": "November",
                                                   "date": "Thursday, the 12th of November"}


def test_small_helpers():
    assert join_names(["WhatsApp", "LinkedIn", "Spotify"]) == "WhatsApp, LinkedIn and Spotify"
    assert join_names(["Spotify"]) == "Spotify"
    assert split_sentences("One. Two! Three?") == ["One.", "Two!", "Three?"]
    assert spoken_time(datetime(2026, 11, 12, 16, 5)) == "4:05 PM"
    assert spoken_date(datetime(2026, 11, 12)) == "Thursday, the 12th of November"
    assert spoken_date(datetime(2026, 11, 3)).startswith("Tuesday, the 3rd")


def test_the_real_config_file_loads_and_every_line_fills_in():
    """Guards against a typo in config/persona.yaml breaking JARVIS at start-up."""
    persona = Persona(rng=random.Random(0))
    assert len(persona.nicknames) >= 3 and 0 <= persona.address_chance <= 1
    values = dict(app="Spotify", apps="A and B", count_phrase="Both", missing="X", feature="Web search",
                  phase=2, percent=50, question="5 times 5", answer="25",
                  **time_values(datetime(2026, 11, 12, 22, 24)), **date_values(datetime(2026, 11, 12)))
    for key, options in persona.lines.items():
        assert options, key
        for _ in range(len(options) * 3):
            line = persona.line(key, **values)
            assert line and "{" not in line and "}" not in line, (key, line)
    assert "{address_rule}" in persona.system_prompt
    assert all("{name}" not in e["jarvis"] for e in persona.examples)
