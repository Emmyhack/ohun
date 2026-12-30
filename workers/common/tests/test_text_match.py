from ohun_worker.text_match import align_times, word_error_rate


def test_wer_ignores_case_and_punctuation():
    assert word_error_rate("It costs two thousand naira.", "it costs two thousand naira") == 0
    assert word_error_rate("one two three four", "one two four") == 0.25


def test_align_uses_heard_times_and_fills_gaps():
    asked = "It costs two thousand naira.".split()
    heard = [("it", 0, 200), ("costs", 200, 500), ("naira", 1400, 1800)]
    t = align_times(asked, heard, 2000)
    assert t[0] == {"start_ms": 0, "end_ms": 200} and t[4] == {"start_ms": 1400, "end_ms": 1800}
    assert t[2]["start_ms"] == 500 and t[3]["end_ms"] == 1400
    starts = [x["start_ms"] for x in t]
    assert starts == sorted(starts)


def test_align_with_nothing_heard_spreads_evenly():
    t = align_times(["a", "b"], [], 1000)
    assert t == [{"start_ms": 0, "end_ms": 500}, {"start_ms": 500, "end_ms": 1000}]


def test_digits_from_recognition_are_read_as_asked():
    from ohun_worker.text_match import expand_heard
    asked = "It costs two thousand five hundred naira in nineteen ninety nine, fifteen percent off.".split()
    heard = [("It", 0, 100), ("costs", 100, 300), ("2,500", 300, 1100), ("naira", 1100, 1400), ("in", 1400, 1500),
             ("1999,", 1500, 2100), ("15%", 2100, 2500), ("off.", 2500, 2700)]
    x = expand_heard(heard, asked)
    assert word_error_rate(" ".join(asked), " ".join(w for w, _, _ in x)) == 0
    assert x[2] == ("two", 300, 500) and x[5] == ("hundred", 900, 1100)
    call = "call zero eight zero three one two three four five six seven".split()
    assert [w for w, _, _ in expand_heard([("call", 0, 1), ("08031234567", 1, 2)], call)] == call


def test_split_or_joined_words_are_not_errors():
    assert word_error_rate("they made more voiceovers", "they made more voice overs") == 0
    assert word_error_rate("shoe yam", "shoeyam") == 0
    assert word_error_rate("they made more voiceovers", "they made no voice") > 0


def test_times_from_recognition():
    from ohun_worker.text_match import expand_heard
    asked = "at seven thirty a m".split()
    for heard in (["at", "7:30am"], ["at", "7.30", "a.m."], ["at", "7:30", "AM."]):
        x = expand_heard([(w, i, i + 1) for i, w in enumerate(heard)], asked)
        assert word_error_rate(" ".join(asked), " ".join(w for w, _, _ in x)) == 0, heard


def test_numbers_split_by_recognition_are_rejoined():
    from ohun_worker.text_match import expand_heard
    asked = "more than one thousand two hundred voiceovers.".split()
    x = expand_heard([("more", 0, 1), ("than", 1, 2), ("1", 2, 3), (",200", 3, 5), ("voiceovers.", 5, 6)], asked)
    assert word_error_rate(" ".join(asked), " ".join(w for w, _, _ in x)) == 0
    assert x[2][1] == 2 and x[5][2] == 5
