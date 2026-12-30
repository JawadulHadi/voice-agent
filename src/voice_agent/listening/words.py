"""Plain-text helpers: calendar words, numbers said as words, and redaction."""

from __future__ import annotations

import re

WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
MONTHS = (
    "january february march april may june july august september october november december"
).split()

_UNITS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_NUMBERS = {word: i for i, word in enumerate(_UNITS)}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
         "eighty": 80, "ninety": 90}
_ORDINALS = {
    word: i + 1
    for i, word in enumerate(
        (
            "first second third fourth fifth sixth seventh eighth ninth tenth eleventh "
            "twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth "
            "nineteenth twentieth"
        ).split()
    )
}
_ORDINALS["thirtieth"] = 30
# "one" is often a pronoun ("the blue one"), so it needs a numeric neighbour.
_AFTER_ONE = {"hour", "hours", "hr", "hrs", "and", "minutes", "oclock", "to"}

_SENSITIVE_RE = re.compile(r"\b\d{3}[- ]\d{2}[- ]\d{4}\b|\b(?:\d[ \-]?){13,19}\b")


def words_to_numbers(text: str) -> str:
    """Write "twenty five" as "25" and "fifth" as "5th"."""
    words = text.split()
    out: list[str] = []
    i = 0
    while i < len(words):
        word = words[i]
        following = words[i + 1] if i + 1 < len(words) else ""
        if word in _TENS:
            value = _TENS[word]
            if following in _NUMBERS and 0 < _NUMBERS[following] < 10:
                out.append(str(value + _NUMBERS[following]))
                i += 2
                continue
            if following in _ORDINALS and _ORDINALS[following] < 10:
                out.append(f"{value + _ORDINALS[following]}th")
                i += 2
                continue
            out.append(str(value))
        elif word == "one":
            numeric = following in _AFTER_ONE or bool(out and out[-1].isdigit())
            out.append("1" if numeric else word)
        elif word in _NUMBERS:
            out.append(str(_NUMBERS[word]))
        elif word in _ORDINALS:
            out.append(f"{_ORDINALS[word]}th")
        else:
            out.append(word)
        i += 1
    return " ".join(out)


def redact(text: str) -> str:
    return _SENSITIVE_RE.sub("[redacted]", text)


def detail_text(segment: str) -> str:
    """Lowercase with number words as digits, commas inside numbers kept."""
    t = segment.lower().replace("\u2019", "'")
    t = re.sub(r"\b([ap])\.\s?m\.?", r"\1m", t)
    t = re.sub(r"\brs\.\s*(?=\d)", "rs ", t)
    t = re.sub(r"(?<!\d),|,(?!\d)|[?!;]|\.(?!\d)", " , ", t)
    return words_to_numbers(t)
