"""The other facts in a sentence: people, amounts, contacts and shopping items."""

from __future__ import annotations

import re
from typing import Optional

from .words import MONTHS, WEEKDAYS

_PERSON_RE = re.compile(
    r"\b(?i:call|email|text|message|tell|ask|meet|meeting|pay|send|with|from|to)\s+"
    r"((?:(?:Dr|Mr|Mrs|Ms|Prof)\.?\s+)?[A-Z][a-z']+(?:\s+[A-Z][a-z']+)?)(?:\s+and\s+([A-Z][a-z']+))?"
)
_RELATION_RE = re.compile(r"\b(mom|mum|dad|boss|manager|doctor|dentist|client|team|landlord|wife|husband)\b", re.IGNORECASE)
_NOT_NAMES = {w.title() for w in (*WEEKDAYS, *MONTHS)} | {
    "Tomorrow", "Today", "Tonight", "Also", "Then", "The", "My", "Our", "His", "Her", "Their", "This", "That", "Next", "Last", "Me", "Them", "Him",
}
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]*\w\b")
_PHONE_RE = re.compile(r"(?<![\w,.])\+?\d[\d \-]{7,}\d(?![\w,])")
_MONEY_RE = re.compile(
    r"(?:(\$|€|£|\brs\.?|\bpkr|\busd)\s?(\d[\d,]*(?:\.\d+)?))|"
    r"(?:(?<![\d.])(\d[\d,]*(?:\.\d+)?)\s?(dollars?|rupees?|euros?|pounds?|usd|pkr|rs)\b)"
)
_CURRENCY = {"$": "USD", "dollar": "USD", "usd": "USD", "€": "EUR", "euro": "EUR", "£": "GBP",
             "pound": "GBP", "rs": "PKR", "rupee": "PKR", "pkr": "PKR"}
SHOPPING_RE = re.compile(
    r"\b(?:buy|(?<!\bin )(?<!\bthe )(?<!\ban )(?<!\bmy )order|shopping list(?: is)?:?)\s+(.+)$", re.IGNORECASE
)


_SIZES = {"hundred": 100, "thousand": 1000, "k": 1000, "lakh": 100_000, "million": 1_000_000,
          "crore": 10_000_000, "billion": 1_000_000_000}
_SIZE = "|".join(_SIZES)
_SIZED_RE = re.compile(rf"(\d[\d,]*(?:\.\d+)?)\s?({_SIZE})s?\b")
# "5 thousand 500", "a hundred and 5" or "2 and a half million" would need adding up.
_COMPOUND_RE = re.compile(
    rf"(?<![a-z])(?:{_SIZE})s?\s+(?:and\s+)?(?:\d|(?:{_SIZE})\b)|\dk\s+\d|\d\s+and\s+a\s+(?:half|quarter)"
)


def _multiply(match: re.Match) -> str:
    value = float(match.group(1).replace(",", "")) * _SIZES[match.group(2)]
    return f"{value:.2f}".rstrip("0").rstrip(".")


def find_amount(text: str) -> Optional[str]:
    """The money mentioned, or nothing when it cannot be read with certainty."""
    if _COMPOUND_RE.search(text):
        return None
    match = _MONEY_RE.search(_SIZED_RE.sub(_multiply, text))
    if not match:
        return None
    number = (match.group(2) or match.group(3)).replace(",", "")
    unit = (match.group(1) or match.group(4)).rstrip(".")
    return f"{number} {_CURRENCY.get(unit) or _CURRENCY.get(unit.rstrip('s'), unit.upper())}"


def find_people(segment: str) -> list[str]:
    found = [n.removesuffix("'s") for pair in _PERSON_RE.findall(segment) for n in pair if n]
    names = [n for n in found if n.split()[0] not in _NOT_NAMES]
    names += [r.lower() for r in _RELATION_RE.findall(segment)]
    return list(dict.fromkeys(names))


def shopping_list(segment: str) -> list[str]:
    match = SHOPPING_RE.search(segment)
    if not match:
        return []
    rest = re.split(
        r"\b(?:tomorrow|today|tonight|on|at|for|from|before|after|by|next|this)\b", match.group(1), flags=re.I
    )[0]
    parts = re.split(r",|\band\b", rest)
    return [p for p in (re.sub(r"^\s*(?:some|a|an|the)\s+", "", part).strip(" .!?") for part in parts) if p]


def find_contact(segment: str) -> Optional[str]:
    """An email address or phone number, exactly as said."""
    email = _EMAIL_RE.search(segment)
    if email:
        return email.group(0)
    phone = _PHONE_RE.search(re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", segment))
    if phone and sum(c.isdigit() for c in phone.group(0)) >= 9:
        return phone.group(0)
    return None
