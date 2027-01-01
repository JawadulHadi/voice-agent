"""Dates and times. A value that could mean two things is reported, not chosen."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional

from .words import MONTHS, WEEKDAYS

_TIME_RE = re.compile(
    r"\b(?:at|by|around|before|after) (\d{1,2})(?!\d)(?:[:.](\d\d)(?!\d))?(?![\d,.]\d)\s*(am\b|pm\b)?"
    r"(?!\s*(?:dollars?|rupees?|euros?|pounds?|days?|weeks?|months?|people|percent|%|hours?|st\b|nd\b|rd\b|th\b))|"
    r"(?<![\d:])(\d{1,2})(?::(\d\d))?\s*(am|pm)\b"
)


# A year said with a date: "January 5th, 2028". Not "March 5, 2000 rupees".
_YEAR = (
    r"(?:(?:\s*,)?(?:\s+of)?\s+((?:19|20)\d\d)\b(?!\s*(?:dollars?|rupees?|euros?|pounds?|usd|pkr|rs)\b))?"
)
# Ways of giving a time that this does not work out. Reading part of one would be wrong.
_PARTIAL_TIME_RE = re.compile(
    r"\b(?:half|quarter) (?:past|to|after|before|till|of) (?:\d{1,2}(?![\d,])|noon\b|midnight\b)|"
    r"\b\d{1,2} minutes? (?:past|to|after|before|till) (?:\d{1,2}\b|noon\b|midnight\b)|"
    r"\b(?:at|by|around) \d{1,2} (?:past|to|till) \d{1,2}\b|"
    r"\b\d{1,2} (?:past|to|till) \d{1,2}\s*(?:am|pm)\b|"
    r"\bhalf \d{1,2}\s*(?:am|pm)\b|\b(?:at|by|around) half \d{1,2}\b|"
    r"\b\d{1,2} (?:oh|o) \d\b"
)


def _next_weekday(today: date, weekday: int) -> date:
    return today + timedelta(days=(weekday - today.weekday()) % 7 or 7)


def date_or_none(year: int, month: int, day: int) -> Optional[date]:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _day_in_month(today: date, months_ahead: int, day: int) -> Optional[date]:
    year, month = divmod(today.month - 1 + months_ahead, 12)
    return date_or_none(today.year + year, month + 1, day)


def _first_from(today: date, candidates) -> Optional[date]:
    """The first real date that is not in the past."""
    return next((c for c in candidates if c and c >= today), None)


def find_when(text: str, today: date) -> tuple[Optional[str], list[str]]:
    """A date for something being planned: plain weekdays look forward.

    Every way of naming a day is read. If they point at different days, none is chosen.
    """
    rest = text

    def take(pattern: str) -> list[re.Match]:
        # What has been read is blanked, so "day after tomorrow" is not also "tomorrow".
        nonlocal rest
        matches = list(re.finditer(pattern, rest))
        for m in matches:
            rest = rest[: m.start()] + " " * (m.end() - m.start()) + rest[m.end():]
        return matches

    months = "|".join(MONTHS)
    written = [(m[1], m[2], m[3]) for m in take(rf"\b({months}) (?:the )?(\d{{1,2}})(?:st|nd|rd|th)?\b{_YEAR}")]
    written += [(m[2], m[1], m[3]) for m in take(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?({months})\b{_YEAR}")]
    found: list[Optional[date]] = []
    for name, day, year in written:
        month = MONTHS.index(name) + 1
        if year:  # a year that was said is kept, even if it has passed
            found.append(date_or_none(int(year), month, int(day)))
        else:
            found.append(_first_from(today, (date_or_none(today.year + n, month, int(day)) for n in range(9))))
    # "the 2nd floor" and "the 1st draft" are not days.
    for m in take(r"\bthe (\d{1,2})(?:st|nd|rd|th)\b(?!\s+(?:floor|draft|time|version|one|item|half|quarter|round|place)\b)"):
        found.append(_first_from(today, (_day_in_month(today, n, int(m[1])) for n in range(12))))
    if None in found:
        return None, ["that date does not exist"]

    for phrase, offset in (("day after tomorrow", 2), ("tomorrow", 1), ("tonight", 0),
                           ("today", 0), ("yesterday", -1)):
        if take(rf"\b{phrase}\b"):
            found.append(today + timedelta(days=offset))
    for m in take(r"\bin (\d{1,3}) (day|week)s?\b"):
        found.append(today + timedelta(days=int(m[1]) * (7 if m[2] == "week" else 1)))

    days = set(found)
    unsure: list[str] = []
    for m in take(rf"\b(?:(last|next) )?({'|'.join(WEEKDAYS)})\b"):
        qualifier, name = m.groups()
        index = WEEKDAYS.index(name)
        if any(d.weekday() == index for d in found):
            continue  # "Friday January 8th" says one day twice
        if qualifier == "last":
            days.add(today - timedelta(days=(today.weekday() - index) % 7 or 7))
            continue
        coming = _next_weekday(today, index)
        if qualifier == "next" and (coming - today).days < 7:
            unsure.append(f"'next {name.title()}' could also mean a week later")
        elif index == today.weekday():
            unsure.append(f"today is {name.title()}; I took next week")
        days.add(coming)

    if len(days) > 1:
        return None, ["more than one day is mentioned"]  # picking one would be a guess
    if days:
        return days.pop().isoformat(), unsure

    vague = re.search(r"\b(next week|next month|this week|soon|later|end of the (?:week|month))\b", text)
    return None, [f"no exact day for '{vague.group(1)}'"] if vague else []


def find_time(text: str) -> tuple[Optional[str], list[str]]:
    if _PARTIAL_TIME_RE.search(text):
        return None, ["the time could not be read exactly"]
    # "5 o'clock" is "at 5", and "5 30 pm" is "5:30 pm".
    text = re.sub(r"\b(\d{1,2}) o'?clock\b", r"at \1", text)
    text = re.sub(r"\b(\d{1,2}) ([0-5]\d)(?=\s*(?:am|pm)\b)", r"\1:\2", text)
    text = re.sub(
        r"\b(at|by|around) (\d{1,2}) ([0-5]\d)\b(?!\s*(?:dollars?|rupees?|rs|euros?|pounds?|usd|pkr|days?|weeks?|months?|people|percent|%|hours?|minutes?))",
        r"\1 \2:\3",
        text,
    )
    if re.search(r"\bnoon\b", text):
        return "12:00", []
    if re.search(r"\bmidnight\b", text):
        return "00:00", []
    match = _TIME_RE.search(text)
    if not match:
        return None, []
    hour = int(match.group(1) or match.group(4))
    minute = match.group(2) or match.group(5) or "00"
    half = match.group(3) or match.group(6) or ""
    if hour > 23 or int(minute) > 59:
        return None, []
    if half not in ("am", "pm"):
        if re.search(r"\b(?:morning)\b", text):
            half = "am"
        elif re.search(r"\b(?:afternoon|evening|tonight|night)\b", text):
            half = "pm"
    if half == "pm" and hour < 12:
        hour += 12
    elif half == "am" and hour == 12:
        hour = 0
    elif not half and 1 <= hour <= 12:
        return f"{hour}:{minute}", [f"is {hour}:{minute} in the morning or the afternoon?"]
    return f"{hour:02d}:{minute}", []
