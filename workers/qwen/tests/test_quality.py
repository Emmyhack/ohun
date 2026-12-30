from ohun_qwen.quality import Check, length_ok


def test_length_check():
    assert length_ok(10, 4000)
    assert not length_ok(10, 500)     # far too short: words were dropped
    assert not length_ok(10, 20000)   # far too long: babbling or a long silence


def test_better_take_is_kept():
    good, bad = Check(0.05, True), Check(0.4, True)
    assert good.passed and not bad.passed
    assert good.better_than(bad) and not bad.better_than(good)
    assert Check(0.3, True).better_than(Check(0.1, False))  # the right length beats fewer word errors
