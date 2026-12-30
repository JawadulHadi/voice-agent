"""Dates and times. A value that could mean two things is reported, not chosen."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional

from .words import MONTHS, WEEKDAYS

_TIME_RE = re.compile(
    r"\b(?:at|by|around|before|after) (\d{1,2})(?!\d)(?:[:.](\d\d)(?!\d))?(?![\d,.]\d)\s*(am\b|pm\b|o'?clock\b)?"
    r"(?!\s*(?:dollars?|rupees?|euros?|pounds?|days?|weeks?|months?|people|percent|%|hours?|st\b|nd\b|rd\b|th\b))|"
    r"(?<![\d:])(\d{1,2})(?::(\d\d))?\s*(am|pm)\b"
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
    """A date for something being planned: plain weekdays look forward."""
    unsure: list[str] = []
    named = set(re.findall(rf"\b(?:tomorrow|today|tonight|yesterday|{'|'.join(WEEKDAYS)})\b", text))
    if len(named - {"tonight"}) > 1:
        return None, ["more than one day is mentioned"]  # picking one would be a guess
    for phrase, offset in (("day after tomorrow", 2), ("tomorrow", 1), ("tonight", 0),
                           ("today", 0), ("yesterday", -1)):
        if re.search(rf"\b{phrase}\b", text):
            return (today + timedelta(days=offset)).isoformat(), unsure
    span = re.search(r"\bin (\d{1,3}) (day|week)s?\b", text)
    if span:
        days = int(span.group(1)) * (7 if span.group(2) == "week" else 1)
        return (today + timedelta(days=days)).isoformat(), unsure

    months = "|".join(MONTHS)
    match = re.search(rf"\b({months}) (?:the )?(\d{{1,2}})(?:st|nd|rd|th)?\b", text)
    month_day = (match.group(1), match.group(2)) if match else None
    if not month_day:
        match = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?({months})\b", text)
        month_day = (match.group(2), match.group(1)) if match else None
    ordinal = re.search(r"\bthe (\d{1,2})(?:st|nd|rd|th)\b", text)
    if month_day or ordinal:
        if month_day:
            day = int(month_day[1])
            month = MONTHS.index(month_day[0]) + 1
            found = _first_from(today, (date_or_none(today.year + n, month, day) for n in range(9)))
        else:
            day = int(ordinal.group(1))
            found = _first_from(today, (_day_in_month(today, n, day) for n in range(12)))
        if found:
            return found.isoformat(), unsure
        return None, ["that date does not exist"]

    weekday = re.search(rf"\b(?:(last|next) )?({'|'.join(WEEKDAYS)})\b", text)
    if weekday:
        qualifier, name = weekday.groups()
        index = WEEKDAYS.index(name)
        if qualifier == "last":
            return (today - timedelta(days=(today.weekday() - index) % 7 or 7)).isoformat(), unsure
        found = _next_weekday(today, index)
        if qualifier == "next" and (found - today).days < 7:
            unsure.append(f"'next {name.title()}' could also mean a week later")
        elif index == today.weekday():
            unsure.append(f"today is {name.title()}; I took next week")
        return found.isoformat(), unsure

    vague = re.search(r"\b(next week|next month|this week|soon|later|end of the (?:week|month))\b", text)
    if vague:
        unsure.append(f"no exact day for '{vague.group(1)}'")
    return None, unsure


def find_time(text: str) -> tuple[Optional[str], list[str]]:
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
