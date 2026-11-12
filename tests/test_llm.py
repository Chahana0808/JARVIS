"""How the language model's stream of text becomes spoken sentences or a skill request.

No model is needed here: we feed the splitter the kind of pieces a model produces.
"""
import pytest

from jarvis.llm import SkillRequested, sentences_from


def pieces(text: str, size: int = 3):
    """Cut text into small chunks, the way a model streams it."""
    return [text[i:i + size] for i in range(0, len(text), size)]


def test_sentences_come_out_whole_and_capped_at_two():
    reply = "Why did the coffee file a police report? It got mugged. , C, for your amusement."
    assert list(sentences_from(pieces(reply), limit=2)) == ["Why did the coffee file a police report?", "It got mugged."]


def test_abbreviations_and_decimals_do_not_split_sentences():
    reply = "I'm J.A.R.V.I.S., not Jovis. Pi is 3.14 or so."
    assert list(sentences_from(pieces(reply, 2), limit=3)) == ["I'm J.A.R.V.I.S., not Jovis.", "Pi is 3.14 or so."]


def test_a_cut_off_sentence_is_spoken_only_if_it_is_all_there_is():
    assert list(sentences_from(pieces("First one. And then the model ran out of"), limit=3)) == ["First one."]
    assert list(sentences_from(pieces("The model ran out of"), limit=3)) == ["The model ran out of"]


@pytest.mark.parametrize("reply, skill", [
    ("[TIME]", "time"),
    ("[time]", "time"),
    (" [DATE]\n", "date"),
    ("[BATTERY]", "battery"),
    ("[BYE]", "farewell"),
    ("[TIME] It's late.", "time"),          # anything after the tag is ignored
])
def test_a_tag_asks_for_a_skill_instead_of_speaking(reply, skill):
    for size in (1, 2, 5, 50):              # however the model happens to chunk it
        with pytest.raises(SkillRequested) as request:
            list(sentences_from(pieces(reply, size)))
        assert request.value.intent == skill


@pytest.mark.parametrize("reply", [
    "Time flies when you're having fun.",
    "Bye for now. Do take care.",
    "The battery of tests went well.",
    "[sighs] Very well.",                   # brackets that are not one of our tags
])
def test_ordinary_replies_are_not_mistaken_for_tags(reply):
    assert list(sentences_from(pieces(reply))) != []
