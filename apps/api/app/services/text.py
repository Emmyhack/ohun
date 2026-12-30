"""Script preparation (section 8), in this order:

1. Normalise to Unicode NFC. Keep every tone mark and dotted letter.
2. Split into sentences, then split any sentence over 300 characters at the nearest comma.
   Never split inside a number or an abbreviation.
3. Apply the pronunciation list: longest term first, whole words only, ignoring case.
4. Expand numbers, dates, percentages and money. "₦2,500" becomes "two thousand five hundred naira".

Every spoken word remembers which word of the user's line it came from (`source`), so word timings from the
audio can highlight the user's own text, which is always what the screen shows.
"""

import re
import unicodedata
from dataclasses import dataclass

MAX_LINE = 300

# Combining marks count as part of a word, so "Ọ" never matches inside "Ọ̀ṣun".
_W = r"[\w\u0300-\u036f]"

ABBREVIATIONS = {  # spoken form; also never ends a sentence
    "Mr.": "Mister", "Mrs.": "Missus", "Ms.": "Miz", "Dr.": "Doctor", "Prof.": "Professor", "Engr.": "Engineer",
    "Rev.": "Reverend", "Hon.": "Honourable", "Sen.": "Senator", "Gen.": "General", "Col.": "Colonel",
    "Capt.": "Captain", "Sgt.": "Sergeant", "Jr.": "Junior", "Sr.": "Senior", "St.": "Saint", "Ave.": "Avenue",
    "Rd.": "Road", "Ltd.": "Limited", "Co.": "Company", "Inc.": "Incorporated", "vs.": "versus", "etc.": "et cetera",
    "e.g.": "for example", "i.e.": "that is", "approx.": "approximately", "No.": "number", "no.": "number",
    "Jan.": "January", "Feb.": "February", "Mar.": "March", "Apr.": "April", "Jun.": "June", "Jul.": "July",
    "Aug.": "August", "Sep.": "September", "Sept.": "September", "Oct.": "October", "Nov.": "November",
    "Dec.": "December",
}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
_MONTH_INDEX = {m.lower(): i for i, m in enumerate(MONTHS)} | {m[:3].lower(): i for i, m in enumerate(MONTHS)}
CURRENCIES = {"₦": ("naira", "naira", "kobo", "kobo"), "NGN": ("naira", "naira", "kobo", "kobo"),
              "$": ("dollar", "dollars", "cent", "cents"), "£": ("pound", "pounds", "penny", "pence"),
              "€": ("euro", "euros", "cent", "cents")}
SCALES = {"k": "thousand", "m": "million", "mn": "million", "b": "billion", "bn": "billion", "t": "trillion",
          "thousand": "thousand", "million": "million", "billion": "billion", "trillion": "trillion"}

_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
         "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_BIG = [(10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand")]
_ORDINAL = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth",
            "twelve": "twelfth"}


class LineTooLong(ValueError):
    """A sentence over 300 characters with no comma to split it at."""


# ---------- numbers ----------

def _under_thousand(n: int) -> list[str]:
    out: list[str] = []
    if n >= 100:
        out += [_ONES[n // 100], "hundred"]
        n %= 100
        if n:
            out.append("and")  # Nigerian and British usage: "one hundred and five"
    if n >= 20:
        out.append(_TENS[n // 10])
        if n % 10:
            out.append(_ONES[n % 10])
    elif n or not out:
        out.append(_ONES[n])
    return out


def number_words(n: int) -> list[str]:
    if n < 0:
        return ["minus", *number_words(-n)]
    if n < 1000:
        return _under_thousand(n)
    out: list[str] = []
    for size, name in _BIG:
        if n >= size:
            out += [*number_words(n // size), name]
            n %= size
    if n:
        if n < 100:
            out.append("and")
        out += _under_thousand(n)
    return out


def ordinal_words(n: int) -> list[str]:
    words = number_words(n)
    last = words[-1]
    if last in _ORDINAL:
        words[-1] = _ORDINAL[last]
    elif last.endswith("y"):
        words[-1] = last[:-1] + "ieth"
    else:
        words[-1] = last + "th"
    return words


def year_words(n: int) -> list[str]:
    if 2000 <= n <= 2009:
        return number_words(n)  # "two thousand and five"
    hi, lo = divmod(n, 100)
    if lo == 0:
        return [*number_words(hi), "hundred"]
    return [*number_words(hi), *(["oh"] if lo < 10 else []), *number_words(lo)]


def decimal_words(s: str) -> list[str]:
    """'2,500' -> two thousand five hundred; '3.05' -> three point zero five."""
    whole, _, frac = s.replace(",", "").partition(".")
    neg = whole.startswith("-")
    words = number_words(int(whole.lstrip("-") or "0"))
    if neg:
        words = ["minus", *words]
    if frac:
        words += ["point", *(_ONES[int(d)] for d in frac)]
    return words


def digit_words(s: str) -> list[str]:
    return [("plus" if c == "+" else _ONES[int(c)]) for c in s if c.isdigit() or c == "+"]


# ---------- splitting ----------

def normalise(text: str) -> str:
    return unicodedata.normalize("NFC", text)


_SENTENCE_END = re.compile(r"([.!?…]+[\"'”’)\]]*)\s+")


def _ends_with_abbreviation(chunk: str) -> bool:
    last = chunk.split()[-1] if chunk.split() else ""
    return last in ABBREVIATIONS or bool(re.fullmatch(r"(?:[A-Z]\.)+", last))  # initials: "J. K."


def split_sentences(paragraph: str) -> list[str]:
    out, start = [], 0
    for m in _SENTENCE_END.finditer(paragraph):
        chunk = paragraph[start:m.end(1)]
        if _ends_with_abbreviation(chunk):
            continue
        out.append(chunk.strip())
        start = m.end()
    tail = paragraph[start:].strip()
    if tail:
        out.append(tail)
    return [s for s in out if s]


def split_long(sentence: str) -> list[str]:
    """Split at the comma nearest the middle (a comma followed by a space: never inside '2,500')."""
    if len(sentence) <= MAX_LINE:
        return [sentence]
    commas = [m.end() for m in re.finditer(r",\s", sentence)]
    ok = [c for c in commas if len(sentence[:c].strip()) <= MAX_LINE or len(sentence[c:].strip()) <= MAX_LINE]
    if not ok:
        raise LineTooLong(sentence[:60])
    cut = min(ok, key=lambda c: abs(c - len(sentence) / 2))
    return split_long(sentence[:cut].strip()) + split_long(sentence[cut:].strip())


def split_script(text: str) -> list[str]:
    """Full script in, lines out. Each line of the script is at least one line; long ones become several."""
    lines: list[str] = []
    for paragraph in normalise(text).splitlines():
        paragraph = " ".join(paragraph.split())
        for sentence in split_sentences(paragraph):
            lines += split_long(sentence)
    return lines


# ---------- one line, prepared for the engine ----------

@dataclass
class PreparedLine:
    text: str            # what the engine reads
    words: list[str]     # text.split()
    source: list[int]    # for each word, the index of the user's word (line.split()) it came from


_TOKEN = re.compile(r"^(?P<lead>[\"'“‘(\[]*)(?P<core>.*?)(?P<trail>[\"'”’)\]]*[.,;:!?…]*[\"'”’)\]]*)$")
_NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_MONEY = re.compile(rf"^(?P<cur>₦|NGN|\$|£|€)(?P<num>{_NUM})(?P<scale>k|m|mn|b|bn|t)?$", re.IGNORECASE)
_PLAIN = re.compile(rf"^-?(?:{_NUM})$")


def _money(cur: str, num: str, scale: str | None) -> list[str]:
    one, many, sub_one, sub_many = CURRENCIES[cur.upper() if cur.isalpha() else cur]
    if scale:
        return [*decimal_words(num), SCALES[scale.lower()], many]
    whole, _, frac = num.replace(",", "").partition(".")
    n = int(whole)
    words = [*number_words(n), one if n == 1 else many]
    if frac and int(frac.ljust(2, "0")[:2]):
        k = int(frac.ljust(2, "0")[:2])
        words += [*number_words(k), sub_one if k == 1 else sub_many]
    return words


def _single(core: str) -> list[str] | None:
    """Spoken words for one token, or None to leave it as written."""
    if core in ABBREVIATIONS:
        return ABBREVIATIONS[core].split()
    if core == "&":
        return ["and"]
    if m := _MONEY.match(core):
        return _money(m["cur"], m["num"], m["scale"])
    if m := re.fullmatch(rf"(-?(?:{_NUM}))%", core):
        return [*decimal_words(m[1]), "percent"]
    if m := re.fullmatch(r"(\d+)(st|nd|rd|th)", core, re.IGNORECASE):
        return ordinal_words(int(m[1]))
    if m := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", core):  # day/month/year, as written in Nigeria
        d, mo, y = int(m[1]), int(m[2]), int(m[3])
        if 1 <= d <= 31 and 1 <= mo <= 12:
            return [*ordinal_words(d), "of", MONTHS[mo - 1], *year_words(y)]
    if m := re.fullmatch(r"(\d{1,2}):(\d{2})(am|pm|a\.m\.|p\.m\.)?", core, re.IGNORECASE):
        h, mi = int(m[1]), int(m[2])
        words = number_words(h) + ([] if mi == 0 and m[3] else ["o'clock"] if mi == 0
                                    else ["oh", *number_words(mi)] if mi < 10 else number_words(mi))
        return words + ([m[3][0].lower(), "m"] if m[3] else [])
    if m := re.fullmatch(r"(\d+)[-–](\d+)", core):
        return [*number_words(int(m[1])), "to", *number_words(int(m[2]))]
    if m := re.fullmatch(r"(1[1-9]\d\d|20\d\d)s", core):
        words = year_words(int(m[1]))
        words[-1] = words[-1][:-1] + "ies" if words[-1].endswith("y") else words[-1] + "s"
        return words
    if re.fullmatch(r"1[1-9]\d\d|20\d\d", core):
        return year_words(int(core))
    if re.fullmatch(r"\+?\d{7,}", core):  # phone numbers and codes: digit by digit
        return digit_words(core)
    if m := re.fullmatch(r"#(\d+)", core):
        return ["number", *number_words(int(m[1]))]
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)k", core, re.IGNORECASE):
        return [*decimal_words(m[1]), "thousand"]
    if _PLAIN.match(core):
        return decimal_words(core)
    if re.search(r"\d", core) and re.search(r"[^\W\d_]", core):  # "COVID-19", "A4"
        out: list[str] = []
        for part in re.split(r"(\d+)", core):
            if part.isdigit():
                out += number_words(int(part))
            elif part.strip("-"):
                out.append(part.strip("-"))
        return out
    return None


def _day(core: str) -> int | None:
    m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?", core, re.IGNORECASE)
    return int(m[1]) if m and 1 <= int(m[1]) <= 31 else None


def _month(core: str) -> int | None:
    return _MONTH_INDEX.get(core.rstrip(".").lower()) if core.rstrip(".").isalpha() else None


def _expand(tokens: list[tuple[str, str, str, int]]) -> list[tuple[str, int]]:
    """tokens: (lead, core, trail, user word index). Returns spoken words with their user word index."""
    out: list[tuple[str, int]] = []

    def emit(words: list[str], idx: int, lead: str = "", trail: str = "") -> None:
        words = [w for w in words if w] or [""]
        words[0] = lead + words[0]
        words[-1] = words[-1] + trail
        out.extend((w, idx) for w in words if w)

    i = 0
    while i < len(tokens):
        lead, core, trail, idx = tokens[i]
        if trail.startswith(".") and core + "." in ABBREVIATIONS:  # the full stop belongs to "Dr."
            core, trail = core + ".", trail[1:]
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        nxt2 = tokens[i + 2] if i + 2 < len(tokens) else None
        # "1 March 2026" / "1st March"
        if nxt and not trail and _day(core) and _month(nxt[1]) is not None and not core.startswith("0"):
            emit(["the", *ordinal_words(_day(core)), "of"], idx, lead)
            month_trail = nxt[2]
            if nxt2 and not month_trail and re.fullmatch(r"\d{4}", nxt2[1]):
                emit([MONTHS[_month(nxt[1])]], nxt[3])
                emit(year_words(int(nxt2[1])), nxt2[3], "", nxt2[2])
                i += 3
            else:
                emit([MONTHS[_month(nxt[1])]], nxt[3], "", month_trail)
                i += 2
            continue
        # "March 1, 2026" / "March 1st"
        if nxt and _month(core) is not None and len(core) > 2 and not trail and _day(nxt[1]) and \
                (core[0].isupper()) and not nxt[1].startswith("0"):
            emit([MONTHS[_month(core)]], idx, lead)
            day_trail = nxt[2]
            if nxt2 and day_trail.startswith(",") and re.fullmatch(r"\d{4}", nxt2[1]):
                emit(ordinal_words(_day(nxt[1])), nxt[3], "", ",")
                emit(year_words(int(nxt2[1])), nxt2[3], "", nxt2[2])
                i += 3
            else:
                emit(ordinal_words(_day(nxt[1])), nxt[3], "", day_trail)
                i += 2
            continue
        # "₦2.5 million", "$3 billion": the currency is said after the scale
        if nxt and not trail and (m := re.fullmatch(rf"(₦|NGN|\$|£|€)({_NUM})", core, re.IGNORECASE)) and \
                nxt[1].lower() in SCALES and len(nxt[1]) > 1:
            cur = m[1].upper() if m[1].isalpha() else m[1]
            emit(decimal_words(m[2]), idx, lead)
            emit([SCALES[nxt[1].lower()], CURRENCIES[cur][1]], nxt[3], "", nxt[2])
            i += 2
            continue
        words = _single(core)
        if words is None:
            out.append((lead + core + trail, idx))
        else:
            emit(words, idx, lead, trail)
        i += 1
    return out


def _tokens(text: str, first_index: int, line_tokens: list[tuple[int, int]]) -> list[tuple[str, str, str, int]]:
    out = []
    for m in re.finditer(r"\S+", text):
        pos = first_index + m.start()
        idx = next(i for i, (a, b) in enumerate(line_tokens) if a <= pos < b)
        t = _TOKEN.match(m.group())
        out.append((t["lead"], t["core"], t["trail"], idx))
    return out


def prepare_line(line: str, pronunciations: dict[str, str] | None = None) -> PreparedLine:
    line = normalise(line)
    line_tokens = [(m.start(), m.end()) for m in re.finditer(r"\S+", line)]
    pieces: list[tuple[str, int, bool]] = []  # (text, start, is_pronunciation)
    pos = 0
    terms = sorted((pronunciations or {}).items(), key=lambda kv: -len(kv[0]))
    if terms:
        rx = re.compile("|".join(rf"(?<!{_W}){re.escape(normalise(t))}(?!{_W})" for t, _ in terms), re.IGNORECASE)
        say = {normalise(t).casefold(): normalise(s) for t, s in terms}
        for m in rx.finditer(line):
            pieces.append((line[pos:m.start()], pos, False))
            pieces.append((say[m.group().casefold()], m.start(), True))
            pos = m.end()
    pieces.append((line[pos:], pos, False))

    spoken: list[tuple[str, int]] = []
    for text, start, is_term in pieces:
        if not text:
            continue
        if is_term:
            idx = next(i for i, (a, b) in enumerate(line_tokens) if a <= start < b)
            spoken += [(w, idx) for w in text.split()]
            continue
        glue = spoken and not text[0].isspace()  # "Ohun's": the "'s" joins the replaced word
        words = _expand(_tokens(text, start, line_tokens))
        if glue and words:
            w, _ = spoken[-1]
            spoken[-1] = (w + words[0][0], spoken[-1][1])
            words = words[1:]
        spoken += words
    return PreparedLine(text=" ".join(w for w, _ in spoken), words=[w for w, _ in spoken],
                        source=[i for _, i in spoken])
