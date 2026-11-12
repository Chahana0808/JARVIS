"""Names, ready-made lines and text clean-up."""
import random
from datetime import datetime

from jarvis.persona import Persona, clean_for_speech, join_names
from jarvis.skills.basics import spoken_date, spoken_time
from jarvis.speak import split_sentences

DATA = {
    "user_name": "C",
    "pet_names": ["Girl", "Beautiful", "Pretty Lady"],
    "pet_name_chance": 0.25,
    "lines": {"wake_ack": ["Yes, {name}?"], "opened_one": ["{app} is open, {name}."]},
}


def test_pet_names_appear_about_a_quarter_of_the_time():
    persona = Persona(DATA, rng=random.Random(1))
    names = [persona.name() for _ in range(2000)]
    share = sum(n != "C" for n in names) / len(names)
    assert 0.20 < share < 0.30
    assert set(names) <= {"C", "Girl", "Beautiful", "Pretty Lady"}


def test_guest_mode_and_plain_use_only_c():
    persona = Persona(DATA, rng=random.Random(1))
    assert all(persona.name(plain=True) == "C" for _ in range(200))
    persona.guest_mode = True
    assert all(persona.name() == "C" for _ in range(200))
    assert persona.all_variants("wake_ack") == ["Yes, C?"]


def test_lines_fill_in_the_blanks():
    persona = Persona({**DATA, "pet_name_chance": 0})
    assert persona.line("opened_one", app="Spotify") == "Spotify is open, C."
    assert len(persona.all_variants("wake_ack")) == 4       # C + three pet names


def test_clean_for_speech():
    assert clean_for_speech("Good morning! ☀️\U0001F604") == "Good morning!"
    assert clean_for_speech("**Paris** is the capital. See https://example.com now") == "Paris is the capital. See now"
    assert clean_for_speech("Wit—dry, naturally.") == "Wit, dry, naturally."


def test_small_helpers():
    assert join_names(["WhatsApp", "LinkedIn", "Spotify"]) == "WhatsApp, LinkedIn and Spotify"
    assert join_names(["Spotify"]) == "Spotify"
    assert split_sentences("One. Two! Three?") == ["One.", "Two!", "Three?"]
    assert spoken_time(datetime(2026, 11, 12, 16, 5)) == "4:05 PM"
    assert spoken_date(datetime(2026, 11, 12)) == "Thursday, the 12th of November"
    assert spoken_date(datetime(2026, 11, 3)).startswith("Tuesday, the 3rd")
