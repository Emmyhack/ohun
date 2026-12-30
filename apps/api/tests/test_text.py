"""Section 13: money, numbers, abbreviations, tone marks, pronunciation order."""

import unicodedata

import pytest

from app.services.text import LineTooLong, prepare_line, split_script


def say(line: str, prons: dict[str, str] | None = None) -> str:
    return prepare_line(line, prons).text


@pytest.mark.parametrize("written, spoken", [
    ("₦2,500", "two thousand five hundred naira"),
    ("₦1", "one naira"),
    ("₦2,500.50", "two thousand five hundred naira fifty kobo"),
    ("NGN 300", "NGN three hundred"),  # a code with a space is left for the engine
    ("₦2.5 million", "two point five million naira"),
    ("₦5bn", "five billion naira"),
    ("$3.99", "three dollars ninety nine cents"),
    ("£20", "twenty pounds"),
])
def test_money(written, spoken):
    assert say(written) == spoken


@pytest.mark.parametrize("written, spoken", [
    ("125", "one hundred and twenty five"),
    ("1,000,000", "one million"),
    ("2,005", "two thousand and five"),
    ("3.05", "three point zero five"),
    ("-4", "minus four"),
    ("15%", "fifteen percent"),
    ("2.5%", "two point five percent"),
    ("21st", "twenty first"),
    ("3rd", "third"),
    ("40th", "fortieth"),
    ("5-10", "five to ten"),
    ("10k", "ten thousand"),
    ("#1", "number one"),
    ("08031234567", "zero eight zero three one two three four five six seven"),
    ("+2348031234567", "plus two three four eight zero three one two three four five six seven"),
    ("COVID-19", "COVID nineteen"),
])
def test_numbers(written, spoken):
    assert say(written) == spoken


@pytest.mark.parametrize("written, spoken", [
    ("1999", "nineteen ninety nine"),
    ("2026", "twenty twenty six"),
    ("2005", "two thousand and five"),
    ("1900", "nineteen hundred"),
    ("the 1990s", "the nineteen nineties"),
    ("12/05/2026", "twelfth of May twenty twenty six"),
    ("On 1 March 2026, we start.", "On the first of March twenty twenty six, we start."),
    ("March 1, 2026", "March first, twenty twenty six"),
    ("10:30am", "ten thirty a m"),
    ("7:05", "seven oh five"),
])
def test_dates_and_times(written, spoken):
    assert say(written) == spoken


def test_abbreviations_are_spoken_and_never_end_a_sentence():
    assert say("Dr. Ade and Mrs. Bello, e.g. today.") == "Doctor Ade and Missus Bello, for example today."
    assert split_script("Ask Dr. Ade. He knows. Prof. J. K. Bello agrees.") == [
        "Ask Dr. Ade.", "He knows.", "Prof. J. K. Bello agrees."]


def test_never_split_inside_a_number():
    assert split_script("It costs ₦2,500.50 today. Pay now!") == ["It costs ₦2,500.50 today.", "Pay now!"]


def test_long_sentences_split_at_the_comma_nearest_the_middle():
    part = "word " * 40  # 200 characters
    lines = split_script(f"{part.strip()}, {part.strip()}, {part.strip()}.")
    assert len(lines) >= 2 and all(len(x) <= 300 for x in lines)
    with pytest.raises(LineTooLong):
        split_script("word " * 80)  # 400 characters and no comma


def test_each_line_of_the_script_stays_separate():
    assert split_script("Good morning Lagos\nToday is new.  It is.\n\n") == ["Good morning Lagos", "Today is new.", "It is."]


def test_tone_marks_and_dotted_letters_are_kept():
    decomposed = unicodedata.normalize("NFD", "Ọ̀ṣun àti Ẹ̀gbá")
    out = say(decomposed)
    assert out == unicodedata.normalize("NFC", "Ọ̀ṣun àti Ẹ̀gbá")
    assert unicodedata.is_normalized("NFC", out)


def test_pronunciation_longest_term_first_whole_words_ignoring_case():
    prons = {"Ohun": "oh hoon", "Ohun Labs": "oh hoon labs", "GT": "gee tee"}
    assert say("OHUN LABS made Ohun's app at GTBank", prons) == "oh hoon labs made oh hoon's app at GTBank"


def test_pronunciation_is_not_matched_inside_a_word_with_tone_marks():
    assert say("Ọ̀ṣun and Ọ", {"Ọ": "aw"}) == "Ọ̀ṣun and aw"


def test_pronunciation_happens_before_numbers_are_expanded():
    assert say("Call 911 now", {"911": "nine one one"}) == "Call nine one one now"


def test_every_spoken_word_points_at_the_users_word():
    p = prepare_line("Pay ₦2,500 on 1 March 2026.")
    assert p.words == "Pay two thousand five hundred naira on the first of March twenty twenty six.".split()
    assert p.source == [0, 1, 1, 1, 1, 1, 2, 3, 3, 3, 4, 5, 5, 5]
