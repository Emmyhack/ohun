"""Compare what was heard with what was asked for, and time every asked-for word (section 8 quality check)."""

import difflib
import re
import unicodedata


def norm(word: str) -> str:
    w = unicodedata.normalize("NFC", word).casefold().replace("’", "'")
    return re.sub(r"[^\w']+", "", w).strip("'")


def words(text: str) -> list[str]:
    return [w for w in (norm(x) for x in text.split()) if w]


def _join_compounds(a: list[str], b: list[str]) -> list[str]:
    """Join neighbours in a whose joined form is one word in b: "voice overs" vs "voiceovers" is not an error."""
    whole = set(b)
    out, i = [], 0
    while i < len(a):
        if i + 1 < len(a) and a[i] + a[i + 1] in whole and a[i] not in whole:
            out.append(a[i] + a[i + 1])
            i += 2
        else:
            out.append(a[i])
            i += 1
    return out


def word_error_rate(reference: str, heard: str) -> float:
    ref, hyp = words(reference), words(heard)
    ref, hyp = _join_compounds(ref, hyp), _join_compounds(hyp, ref)
    if not ref:
        return 0.0 if not hyp else 1.0
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))
        prev = cur
    return prev[-1] / len(ref)


def align_times(asked: list[str], heard: list[tuple[str, int, int]], total_ms: int) -> list[dict]:
    """One {start_ms, end_ms} per asked word (text.split()). heard: (word, start_ms, end_ms) from recognition.

    Matched words take the heard times; the rest share the gaps between their neighbours evenly, so the
    highlight never jumps backwards.
    """
    a = [norm(w) for w in asked]
    h = [norm(w) for w, _, _ in heard]
    times: list[tuple[int, int] | None] = [None] * len(asked)
    for block in difflib.SequenceMatcher(a=a, b=h, autojunk=False).get_matching_blocks():
        for k in range(block.size):
            _, s, e = heard[block.b + k]
            times[block.a + k] = (s, e)
    i = 0
    while i < len(times):
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < len(times) and times[j] is None:
            j += 1
        lo = times[i - 1][1] if i > 0 else 0
        hi = times[j][0] if j < len(times) else total_ms
        hi = max(hi, lo)
        step = (hi - lo) / (j - i)
        for k in range(i, j):
            times[k] = (round(lo + (k - i) * step), round(lo + (k - i + 1) * step))
        i = j
    out, last = [], 0
    for s, e in times:  # keep it monotonic
        s = max(s, last)
        e = max(e, s)
        out.append({"start_ms": s, "end_ms": e})
        last = s
    return out


# ---------- recognition writes numbers as digits; the engine was asked for words ----------
# A small copy of the API's number reading (apps/api/app/services/text.py): workers do not import the API.

_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
         "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_BIG = [(10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand")]


def _small(n: int) -> list[str]:
    out: list[str] = []
    if n >= 100:
        out += [_ONES[n // 100], "hundred"]
        n %= 100
        if n:
            out.append("and")
    if n >= 20:
        out.append(_TENS[n // 10])
        if n % 10:
            out.append(_ONES[n % 10])
    elif n or not out:
        out.append(_ONES[n])
    return out


def cardinal(n: int) -> list[str]:
    if n < 1000:
        return _small(n)
    out: list[str] = []
    for size, name in _BIG:
        if n >= size:
            out += [*cardinal(n // size), name]
            n %= size
    if n:
        out += (["and"] if n < 100 else []) + _small(n)
    return out


def _year(n: int) -> list[str]:
    hi, lo = divmod(n, 100)
    if 2000 <= n <= 2009:
        return cardinal(n)
    return [*cardinal(hi), "hundred"] if lo == 0 else [*cardinal(hi), *(["oh"] if lo < 10 else []), *cardinal(lo)]


def _readings(token: str) -> list[list[str]]:
    bare = token.rstrip(".,!?;:").lower()
    if bare in ("am", "a.m", "pm", "p.m"):
        return [[bare[0], "m"]]
    if m := re.fullmatch(r"(\d{1,2})[:.](\d{2})(am|pm|a\.m|p\.m)?", bare):
        h, mi = int(m[1]), int(m[2])
        spoken = cardinal(h) + ([] if mi == 0 else (["oh", *cardinal(mi)] if mi < 10 else cardinal(mi)))
        return [spoken + ([m[3][0], "m"] if m[3] else []), spoken + (["o'clock"] if mi == 0 else [])]
    core = re.sub(r"^[₦$£€#]|%$|[.,!?;:]+$", "", token.replace("₦", "₦"))
    pct = token.rstrip(".,!?;:").endswith("%")
    m = re.fullmatch(r"(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(st|nd|rd|th)?", core)
    if not m:
        return []
    digits = m[1].replace(",", "")
    n = int(digits)
    frac = ["point", *(_ONES[int(d)] for d in m[2])] if m[2] else []
    out = [cardinal(n) + frac]
    if not frac and 1100 <= n <= 2099 and "," not in m[1]:
        out.append(_year(n))
    if len(digits) >= 4 and "," not in m[1]:
        out.append([_ONES[int(d)] for d in digits])
    if m[3]:
        w = cardinal(n)
        last = w[-1]
        w[-1] = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
                 "nine": "ninth", "twelve": "twelfth"}.get(last, last[:-1] + "ieth" if last.endswith("y") else last + "th")
        out = [w]
    if pct:
        out = [r + ["percent"] for r in out]
    return out


def expand_heard(heard: list[tuple[str, int, int]], asked: list[str]) -> list[tuple[str, int, int]]:
    """Spell out digits the recogniser wrote, choosing the reading that matches what was asked, if any."""
    target = " " + " ".join(norm(w) for w in asked) + " "
    joined: list[tuple[str, int, int]] = []
    for word, s, e in heard:  # recognition can split "1,200" into "1" and ",200"
        w = word.strip()
        if joined and re.fullmatch(r"[,.]\d+\S*", w) and re.search(r"\d$", joined[-1][0]):
            prev, ps, _ = joined[-1]
            joined[-1] = (prev + w, ps, e)
        else:
            joined.append((w, s, e))
    out: list[tuple[str, int, int]] = []
    for word, s, e in joined:
        options = _readings(word.strip())
        if not options:
            out.append((word, s, e))
            continue
        pick = next((r for r in options if f" {' '.join(r)} " in target), options[0])
        step = (e - s) / len(pick)
        out += [(w, round(s + k * step), round(s + (k + 1) * step)) for k, w in enumerate(pick)]
    return out
