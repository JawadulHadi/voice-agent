"""Turn what a caller said into timesheet values.

Plain rules, no model: free, offline and reproducible. It only reads; it has no
access to the write path. When it is unsure it leaves a value empty so that the
conversation asks, instead of guessing.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Iterable, Optional

from .domain import Job

_UNITS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_NUMBERS = {word: i for i, word in enumerate(_UNITS)}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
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
_SPANISH = {
    word: i + 1
    for i, word in enumerate(
        (
            "uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece "
            "catorce quince dieciseis"
        ).split()
    )
}
# "one" is often a pronoun ("the warehouse one"), so it needs a numeric neighbour.
_AFTER_ONE = {"hour", "hours", "hr", "hrs", "and", "minutes", "oclock", "to"}

WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
_MONTHS = (
    "january february march april may june july august september october november december"
).split()

_HOURS_RE = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)[ -]?(?:hours?|hrs?|horas?)\b")
_NUMBER_RE = re.compile(
    r"(?<![\d.:\-a-z])(\d+(?:\.\d+)?)(?![\d:\-]|\.\d|st\b|nd\b|rd\b|th\b| ?(?:hours?|hrs?|horas?)\b)"
)
_ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_CORRECTION_RE = re.compile(
    r"\b(?:no wait|wait|actually|sorry|i mean|make that|make it|scratch that|"
    r"change that to|change it to|correct that to|correct it to|rather|no)\b"
)
_CLAUSE_RE = re.compile(r" \. |\band\b|\bthen\b|\bplus\b|\by\b")
_CLOCK_RE = re.compile(
    r"\b(\d{1,2})(?::(\d\d))? ?(?:am|pm|a m|p m|oclock)? ?(?:to|until|till|-) ?"
    r"(\d{1,2})(?::(\d\d))?(?![\d\-]| ?hours?\b)"
)
_STARTED_RE = re.compile(
    r"\b(?:started|start|began|clocked in)(?: at)? (\d{1,2})(?::(\d\d))?\b.*?"
    r"\b(?:left|finished|ended|clocked out|till|until)(?: at)? (\d{1,2})(?::(\d\d))?\b"
)
_BREAK_RES = (
    re.compile(
        r"(?:\b(?:with|and|i had|had|took|minus) )*(?:\b(?:a|an) )?(\d+(?:\.\d+)?) hours? "
        r"(?:unpaid )?(?:for )?(?:lunch|break)\b"
    ),
    re.compile(r"\b(?:lunch|break) (?:was |of )?(\d+(?:\.\d+)?) hours?\b"),
)
_NO_BREAK_RE = re.compile(r"\b(?:no lunch|no break|worked through(?: lunch)?)\b")
_OVERTIME_PART_RE = re.compile(
    r"(?:\b(?:and|with|including) )?(?<![\d.])\d+(?:\.\d+)? hours? (?:of )?(?:that |it )?"
    r"(?:was |is |were )?(?:approved )?over ?time\b"
)


@dataclass
class Row:
    """One timesheet line as understood so far. Empty values are still unknown."""

    work_date: Optional[str] = None
    hours: Optional[float] = None
    job_code: Optional[str] = None

    def is_empty(self) -> bool:
        return self.work_date is None and self.hours is None and self.job_code is None


@dataclass
class Parsed:
    rows: list[Row] = field(default_factory=list)
    unknown_job: bool = False
    unclear: bool = False
    clock_hours: Optional[float] = None  # start-to-end span, break unknown


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def _words_to_numbers(text: str) -> str:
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
            numeric = following in _AFTER_ONE or (out and (out[-1] == "emp" or out[-1].isdigit()))
            out.append("1" if numeric else word)
        elif word in _NUMBERS:
            out.append(str(_NUMBERS[word]))
        elif word in _ORDINALS:
            out.append(f"{_ORDINALS[word]}th")
        elif word in _SPANISH and following in ("hora", "horas"):
            out.append(str(_SPANISH[word]))
        else:
            out.append(word)
        i += 1
    return " ".join(out)


def prepare(text: str) -> str:
    """Lowercase, strip accents and punctuation noise, write numbers as digits."""
    t = _plain(text).replace("\u2019", "'").replace("'", "")
    t = re.sub(r"\.{2,}|\u2026|\u2014|\u2013|[!?;]", " . ", t)
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " . ", t)
    t = t.replace(",", " , ")
    t = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", t)
    t = " ".join(t.split())

    t = re.sub(r"\b(?:the )?day before yesterday\b|\banteayer\b", "daybeforeyesterday", t)
    t = re.sub(r"\bayer\b", "yesterday", t)
    t = re.sub(r"\bhoy\b", "today", t)
    t = re.sub(r"\bate (?=hours?\b)", "8 ", t)
    t = _words_to_numbers(t)

    t = re.sub(r"\ban hour and a half\b", "1.5 hours", t)
    t = re.sub(r"\bhalf an hour\b|\ba half hour\b", "0.5 hours", t)
    t = re.sub(r"\b(?:a )?quarter (?:of an )?hour\b", "0.25 hours", t)
    t = re.sub(r"\ban hour\b", "1 hours", t)
    for phrase, fraction in (("a half", 0.5), ("a quarter", 0.25), ("3 quarters", 0.75)):
        t = re.sub(
            rf"\b(\d+) (hours? )?and {phrase}\b( hours?)?",
            lambda m: f"{int(m.group(1)) + fraction:g}{' hours' if m.group(2) else m.group(3) or ''}",
            t,
        )
    t = re.sub(r"\b(\d+) horas y media\b", lambda m: f"{int(m.group(1)) + 0.5:g} horas", t)
    t = re.sub(r"\b(\d+) minutes?\b", lambda m: f"{round(int(m.group(1)) / 60, 2):g} hours", t)
    # "8 hours and 30 minutes" is one shift, not two rows.
    t = re.sub(
        r"\b(\d+) hours? (?:and )?(0\.\d+) hours?\b",
        lambda m: f"{int(m.group(1)) + float(m.group(2)):g} hours",
        t,
    )
    return " ".join(t.split())


def strip_negated_jobs(text: str, jobs: Iterable[Job]) -> str:
    """Drop "not driving" so a rejected job is not read back as the new one."""
    for alias, _ in _job_aliases(jobs):
        text = re.sub(rf"\b(?:not|instead of) (?:the |on )?{re.escape(alias)}\b", " ", text)
    return " ".join(text.split())


def _job_aliases(jobs: Iterable[Job]) -> list[tuple[str, str]]:
    pairs = [(prepare(name), job.job_code) for job in jobs for name in job.names]
    return sorted(pairs, key=lambda p: -len(p[0]))


def find_jobs(text: str, jobs: Iterable[Job]) -> list[str]:
    found: list[str] = []
    for alias, code in _job_aliases(jobs):
        pattern = rf"\b{re.escape(alias)}\b"
        if re.search(pattern, text):
            text = re.sub(pattern, " ", text)
            if code not in found:
                found.append(code)
    return found


def find_hours(text: str) -> list[float]:
    return [float(m) for m in _HOURS_RE.findall(text)]


def find_numbers(text: str) -> list[float]:
    """Numbers said without a unit, ignoring IDs, dates and clock times."""
    text = re.sub(r"\bemp(?: ?\d)+", " ", _ISO_RE.sub(" ", text))
    return [float(m) for m in _NUMBER_RE.findall(text)]


def _safe_date(year: int, month: int, day: int) -> Optional[date]:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def find_dates(text: str, today: date) -> tuple[list[date], bool]:
    """Return the dates mentioned, and whether a weekday contradicts its number."""
    explicit: list[date] = []
    relative: list[date] = []
    offsets = {"daybeforeyesterday": -2, "yesterday": -1, "today": 0, "tomorrow": 1}
    for word in re.findall(r"\b(daybeforeyesterday|yesterday|today|tomorrow)\b", text):
        relative.append(today + timedelta(days=offsets[word]))

    for year, month, day in _ISO_RE.findall(text):
        found = _safe_date(int(year), int(month), int(day))
        if found:
            explicit.append(found)

    month_re = rf"\b({'|'.join(_MONTHS)}) (?:the )?(\d{{1,2}})(?:st|nd|rd|th)?\b(?! ?hours?)"
    for month, day in re.findall(month_re, text):
        found = _safe_date(today.year, _MONTHS.index(month) + 1, int(day))
        if found:
            explicit.append(found)

    if not explicit:
        for day in re.findall(r"\bthe (\d{1,2})(?:st|nd|rd|th)\b(?! (?:one|time|job|shift|floor|row|half))", text):
            month_of = today if int(day) <= today.day else today.replace(day=1) - timedelta(days=1)
            found = _safe_date(month_of.year, month_of.month, int(day))
            if found:
                explicit.append(found)

    named: list[int] = []
    for qualifier, name in re.findall(rf"\b(?:(last|next) )?({'|'.join(WEEKDAYS)})\b", text):
        weekday = WEEKDAYS.index(name)
        named.append(weekday)
        if qualifier == "next":
            relative.append(today + timedelta(days=(weekday - today.weekday()) % 7 or 7))
            continue
        back = (today.weekday() - weekday) % 7
        if qualifier == "last" and back == 0:
            back = 7
        relative.append(today - timedelta(days=back))

    if explicit:
        conflict = bool(named) and explicit[0].weekday() not in named
        return list(dict.fromkeys(explicit)), conflict
    return list(dict.fromkeys(relative)), False


def clock_span(text: str) -> Optional[float]:
    """Hours between a stated start and end time, before any break."""
    text = _ISO_RE.sub(" ", text)
    match = _STARTED_RE.search(text) or _CLOCK_RE.search(text)
    if not match:
        return None
    start_h, start_m, end_h, end_m = match.groups()
    if int(start_h) > 24 or int(end_h) > 24:
        return None
    start = int(start_h) + int(start_m or 0) / 60
    end = int(end_h) + int(end_m or 0) / 60
    return round((end - start) % 12 or 12.0, 2)


def _rows_from(segment: str, today: date, jobs: list[Job], loose: bool, parsed: Parsed) -> list[Row]:
    rows: list[Row] = []
    current = Row()
    dated = False  # did the current row get its date from its own words?
    for clause in _CLAUSE_RE.split(f" {segment} "):
        hours_said = find_hours(clause)
        codes = find_jobs(clause, jobs)
        dates, conflict = find_dates(clause, today)
        if len(hours_said) > 1 or len(dates) > 1 or conflict:
            parsed.unclear = True
            continue
        hours = hours_said[0] if hours_said else None
        numbers = find_numbers(clause)
        if hours is None and numbers and (loose or (codes and current.job_code and current.hours)):
            hours = numbers[-1]

        if hours is not None and current.hours is not None:
            rows.append(current)
            current = Row(work_date=current.work_date)
            dated = False

        if dates and dated and current.work_date != dates[0].isoformat():
            parsed.unclear = True  # two days for one set of hours
            continue

        if len(codes) == 1:
            if current.job_code and current.job_code != codes[0] and hours is None:
                current.job_code = None  # two jobs and no way to split the hours
            else:
                current.job_code = codes[0]
        elif len(codes) > 1:
            current.job_code = None
        if dates:
            current.work_date = dates[0].isoformat()
            dated = True
        if hours is not None:
            current.hours = hours

    if not current.is_empty():
        rows.append(current)

    distinct = {r.work_date for r in rows if r.work_date}
    if len(distinct) == 1:
        only = distinct.pop()
        for row in rows:
            row.work_date = row.work_date or only
    return rows


def parse(text: str, today: str, jobs: Iterable[Job], *, loose: bool = False) -> Parsed:
    """Read rows out of one utterance. `loose` accepts a number with no unit."""
    jobs = list(jobs)
    day = date.fromisoformat(today)
    prepared = strip_negated_jobs(prepare(text), jobs)
    parsed = Parsed()

    codes = {job.job_code.lower() for job in jobs}
    for said in re.findall(r"\bjob (?:code )?((?:j ?)?\d(?: ?\d)*)\b", prepared):
        if "j" + said.replace("j", "").replace(" ", "") not in codes:
            parsed.unknown_job = True
    for code in codes:
        prepared = re.sub(rf"\bjob (?:code )?{code[0]} ?{code[1:]}\b", _name_for(code, jobs), prepared)

    breaks: list[float] = []
    for pattern in _BREAK_RES:
        breaks += [float(n) for n in pattern.findall(prepared)]
        prepared = pattern.sub(" ", prepared)
    if _NO_BREAK_RE.search(prepared):
        breaks.append(0.0)
        prepared = _NO_BREAK_RE.sub(" ", prepared)

    # "10 hours, 2 of them overtime" is one shift. Alone, the figure is the shift.
    if len(find_hours(prepared)) > 1:
        prepared = _OVERTIME_PART_RE.sub(" ", prepared)

    parsed.clock_hours = clock_span(prepared)
    worked_from_clock = None
    if parsed.clock_hours is not None:
        prepared = _STARTED_RE.sub(" ", _CLOCK_RE.sub(" ", prepared))
        if breaks:
            worked_from_clock = round(parsed.clock_hours - sum(breaks), 2)
            parsed.clock_hours = None

    segments = _CORRECTION_RE.split(prepared)
    rows = _rows_from(segments[0], day, jobs, loose, parsed)
    for segment in segments[1:]:
        fix = _rows_from(segment, day, jobs, True, parsed)
        if not fix:
            continue
        if not rows or (len(rows) == 1 and len(fix) > 1):
            rows = fix
        elif len(rows) == 1:
            merge(rows[0], fix[0])
        else:
            parsed.unclear = True  # which of several rows was meant?
    if worked_from_clock is not None:
        if len(rows) > 1:
            parsed.unclear = True
        else:
            rows = rows or [Row()]
            rows[0].hours = worked_from_clock
    parsed.rows = rows
    return parsed


def merge(target: Row, update: Row) -> None:
    """Overwrite with whatever the newer mention actually said."""
    target.work_date = update.work_date or target.work_date
    target.hours = update.hours if update.hours is not None else target.hours
    target.job_code = update.job_code or target.job_code


def _name_for(code: str, jobs: list[Job]) -> str:
    return next(prepare(j.name) for j in jobs if j.job_code.lower() == code)
