"""Arithmetic is done by code, never by the language model."""
import pytest

from jarvis.router import route_rules
from jarvis.skills.maths import solve


@pytest.mark.parametrize("said, question, answer", [
    ("5 x 5", "5 times 5", "25"),
    ("calculate 5 x 5 for me", "5 times 5", "25"),
    ("what's five times five", "5 times 5", "25"),
    ("what is 12 plus 30", "12 plus 30", "42"),
    ("100 divided by 4", "100 divided by 4", "25"),
    ("5 into 5", "5 times 5", "25"),                          # Indian English for "times"
    ("10 - 3", "10 minus 3", "7"),
    ("twenty-five minus five", "25 minus 5", "20"),
    ("20 percent of 150", "20 percent of 150", "30"),
    ("9 squared", "9 to the power of 2", "81"),
    ("2 to the power of 8", "2 to the power of 8", "256"),
    ("square root of 144", "the square root of 144", "12"),
    ("2.5 times 4", "2.5 times 4", "10"),
    ("10 divided by 3", "10 divided by 3", "3.3333"),
    ("1000 times 1000", "1000 times 1000", "1,000,000"),
])
def test_sums(said, question, answer):
    assert solve(said) == {"question": question, "answer": answer}


def test_dividing_by_zero_is_caught():
    assert solve("5 divided by 0") == {"error": "zero"}


@pytest.mark.parametrize("said", [
    "what is the time", "open calculator", "tell me a joke", "what is 5", "how are you",
    "what's the capital of France", "call me at 5", "",
])
def test_things_that_are_not_sums(said):
    assert solve(said) is None


def test_nothing_dangerous_can_be_run():
    for attack in ["__import__('os').system('dir')", "2 ** 9999999", "open('x')", "9**9**9"]:
        result = solve(attack)
        assert result is None or "error" in result


def test_router_sends_sums_to_maths():
    cmd = route_rules("Hey Jarvis, what's 20 percent of 150?")
    assert cmd.intent == "maths" and cmd.args["answer"] == "30"
    assert route_rules("what time is it").intent == "time"            # still the clock, not a sum
    assert route_rules("2.5 times 4").args["answer"] == "10"          # the decimal point survives clean-up
