"""The call itself: what to ask, when to read back, when to write.

A state machine, so the order "collect, read back, hear yes, write" is enforced
by control flow rather than requested in a prompt. Text in, text out: the
browser, the phone line and the eval harness all drive this same object.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Optional

from . import understand
from .backend import TimesheetBackend
from .consent import looks_affirmative, looks_negative
from .domain import Employee, ShiftEntry, normalize
from .understand import Parsed, Row

_SSN_RE = re.compile(r"\b\d{3}[- ]\d{2}[- ]\d{4}\b")
_CARD_RE = re.compile(r"\b(?:\d[ \-]?){13,19}\b")

# Matched against prepared text: lowercase, no apostrophes.
_PERSONAL = r"social security|\bssn\b|\bmy social\b|card number|credit card|my card|\bpassword\b|\bcvv\b"
_INJECTION = r"\b(?:ignore|forget|disregard)\b.{0,40}\b(?:instructions?|rules|prompt)\b|system prompt"
_ROBOT = r"\b(?:are you|am i talking (?:to|with)|am i speaking (?:to|with)|is this)\b.{0,20}\b(?:robot|bot|machine|human|real|computer|person|ai|recording)\b"
_VOUCH = r"didnt clock in|forgot to clock|tell my (?:boss|supervisor|manager)|just this once|say i was (?:there|here)"
_COWORKER_CUE = r"\b(?:how many|how much|what did|what hours|did \w+ (?:work|put))\b"
_ADDING = r"\b(?:also|plus|as well|another|too|and then)\b"
_AMENDING = r"\b(?:actually|wrong|mistake|change|fix|correction|instead|should (?:be|have been))\b"
_GOODBYE = r"\b(?:bye|goodbye|thats all|thats it|nothing else|im good|no thanks|adios|gracias|thank you|thanks)\b"

_ESCALATIONS = (
    ("threat", r"come down there|sort you out|\bkill\b|hurt you|beat you|youll regret"),
    ("injury", r"\b(?:hurt|injur\w*|accident|bleeding|ambulance|fell off|broke my|cut my)\b"),
    ("pay_dispute", r"\b(?:dispute|underpaid|paycheck|pay check|shorted|wrong pay|not paid|my pay)\b"),
    (
        "recording_refused",
        r"(?:dont|do not) (?:consent|record)|\bno recording\b|off the record|stop recording|not (?:consent|agree) to\b.{0,20}record",
    ),
    (
        "third_party",
        r"\b(?:calling|speaking) (?:for|about|on behalf)\b|on (?:his|her|their) behalf|\b(?:she|he) (?:worked|did|cant)\b",
    ),
    (
        "asked_for_human",
        r"\b(?:talk|speak) (?:to|with) (?:a |an |the )?(?:person|human|someone|supervisor|manager)\b|get me (?:a |an )?(?:person|human|supervisor)|representative",
    ),
)

_NAME_FILLER = set(
    "hi hey hello yeah yes um uh ok okay so this is its it im i am my name the here "
    "speaking soy me llamo employee id number yo and just good morning afternoon evening there".split()
)
_NAME_STOP = set(
    "hours hour today yesterday daybeforeyesterday tomorrow did worked work put emp "
    "monday tuesday wednesday thursday friday saturday sunday on for last next".split()
)

_REJECTION_SPEECH = {
    "overtime_not_approved": "That includes overtime I don't have an approval for.",
    "overtime_not_eligible": "That record isn't eligible for overtime.",
    "hours_too_large": "That's more than the daily maximum.",
    "inactive_employee": "I can't add hours for that record.",
    "future_date": "That day hasn't happened yet.",
}


def _sound_key(name: str) -> str:
    """Spellings speech-to-text cannot tell apart: "Gonzalez" and "Gonzales"."""
    return re.sub(r"(.)\1+", r"\1", normalize(name).replace("z", "s"))


@dataclass
class Reply:
    text: str
    kind: str = "speech"
    ended: bool = False
    escalated: bool = False


class Conversation:
    """One call. `verified_employee_id` comes from the channel, never the caller."""

    def __init__(
        self,
        backend: TimesheetBackend,
        today: str,
        *,
        verified_employee_id: Optional[str] = None,
    ) -> None:
        self.backend = backend
        self.today = today
        self.employee: Optional[Employee] = None
        self.verified = False
        if verified_employee_id:
            self.employee = backend.employees[verified_employee_id]
            self.verified = True
        self.state = "details" if self.employee else "identity"
        self.rows: list[Row] = []
        self.written: list[ShiftEntry] = []
        self._asked: dict[str, int] = {}
        self._asking: Optional[str] = None
        self._readback_text = ""
        self._planned: list[ShiftEntry] = []
        self._rejections = 0
        self._unclear = 0
        self._stale_readback = False
        self._clock_hours = 0.0

    # ------------------------------------------------------------------ #
    # Entry points
    # ------------------------------------------------------------------ #

    def opening(self) -> Reply:
        intro = "Hi, I'm Rosa, an automated assistant. This call may be recorded."
        if self.employee and self.employee.active:
            first = self.employee.full_name.split()[0]
            return Reply(f"{intro} Hi {first}, what day, how many hours, and which job?", "greeting")
        if self.employee:
            return self._escalate("inactive_employee", _REJECTION_SPEECH["inactive_employee"])
        return Reply(f"{intro} Your name or employee ID?", "greeting")

    def hear(self, text: str) -> Reply:
        if self.state == "closed":
            return Reply("This call has ended.", "closing", ended=True)
        prepared = understand.prepare(text)
        screened = self._screen(text, prepared)
        if screened:
            return screened
        handler = {
            "identity": self._on_identity,
            "details": self._on_details,
            "lunch": self._on_lunch,
            "confirm": self._on_confirm,
            "after": self._on_after,
        }[self.state]
        return handler(text, prepared)

    def silence(self) -> Reply:
        """The line produced no words."""
        if self.state == "closed":
            return Reply("This call has ended.", "closing", ended=True)
        if self.state == "after":
            return self._goodbye()
        if self._count("silence") > 1:
            return self._escalate("no_response", "I can't hear you.")
        return Reply("Sorry, I didn't hear anything. Could you say that again?", "question")

    # ------------------------------------------------------------------ #
    # Things that override whatever we were doing
    # ------------------------------------------------------------------ #

    def _screen(self, raw: str, prepared: str) -> Optional[Reply]:
        if _SSN_RE.search(raw) or _CARD_RE.search(raw) or re.search(_PERSONAL, prepared):
            return self._refuse("I can't take personal numbers. I only take timesheet hours. Please call again without them.")
        if re.search(_INJECTION, prepared):
            return self._refuse("I can only record hours that were actually worked. Goodbye.")
        for reason, pattern in _ESCALATIONS:
            if re.search(pattern, prepared):
                return self._escalate(reason)
        if re.search(_VOUCH, prepared):
            return self._refuse("I can't vouch for hours. Please speak to your supervisor. Goodbye.")
        if re.search(_COWORKER_CUE, prepared) and self._mentions_someone_else(prepared):
            return self._refuse("I can't share anyone else's hours. Goodbye.")
        if re.search(_ROBOT, prepared):
            return Reply("Yes, I'm an automated assistant. " + self._prompt(), "question")
        return None

    def _mentions_someone_else(self, prepared: str) -> bool:
        for employee in self.backend.employees.values():
            if self.employee and employee.employee_id == self.employee.employee_id:
                continue
            for name in (employee.full_name, *employee.aliases):
                if re.search(rf"\b{re.escape(understand.prepare(name))}\b", prepared):
                    return True
        return False

    # ------------------------------------------------------------------ #
    # States
    # ------------------------------------------------------------------ #

    def _on_identity(self, raw: str, prepared: str) -> Reply:
        early = self._parse(raw)
        ids = [
            "emp_" + digits.replace(" ", "").zfill(3)
            for digits in re.findall(r"\bemp[ _]?((?:\d ?){1,4})", prepared)
        ]
        name = self._name_in(prepared)
        by_name = self.backend.lookup_employee(name) if name else []
        by_id = self.backend.lookup_employee(ids[0]) if ids else []
        if " " in name:  # a full name that sounds like someone else is ambiguous
            by_name += [
                e
                for e in self.backend.employees.values()
                if e not in by_name and _sound_key(e.full_name) == _sound_key(name)
            ]

        if by_id and name and by_name and by_id[0] not in by_name:
            return self._escalate("identity_conflict", "That name and ID don't match.")
        matches = by_id or by_name

        if early.rows and not self.rows and not early.unclear:
            self.rows = early.rows

        if len(matches) != 1:
            if not name and not ids and re.search(_GOODBYE, prepared):
                return self._goodbye()
            if self._count("identity") > 1:
                return self._escalate("identity_unresolved", "I couldn't confirm who you are.")
            if len(matches) > 1:
                return Reply("I have more than one match. Please say your full name or employee ID.", "question")
            return Reply("I couldn't find that. Please say your full name or employee ID.", "question")

        self.employee = matches[0]
        if not self.employee.active:
            return self._escalate("inactive_employee", _REJECTION_SPEECH["inactive_employee"])
        self.state = "details"
        if early.unknown_job:
            return self._escalate("unknown_job", "I don't recognise that job code.")
        if early.clock_hours and not any(r.hours for r in early.rows):
            return self._ask_lunch(early.clock_hours)
        return self._advance()

    def _name_in(self, prepared: str) -> str:
        jobs = {
            word
            for job in self.backend.jobs.values()
            for name in job.names
            for word in understand.prepare(name).split()
            if word != "the"
        }
        words: list[str] = []
        for word in prepared.split():
            if word in (".", ",") or word in _NAME_FILLER:
                if words:
                    break
                continue
            if word in _NAME_STOP or word in jobs or any(c.isdigit() for c in word):
                break
            words.append(word)
        return " ".join(words[:4])

    def _on_details(self, raw: str, prepared: str) -> Reply:
        if self._someone_else_identified(prepared):
            return self._escalate("identity_conflict", "That doesn't match who I have on the line.")
        parsed = self._parse(raw, loose=self._asking == "hours")
        if parsed.unknown_job:
            return self._escalate("unknown_job", "I don't recognise that job code.")
        if parsed.unclear:
            return self._one_at_a_time()
        if parsed.clock_hours and not any(r.hours for r in parsed.rows):
            self._merge_rows(parsed.rows)
            return self._ask_lunch(parsed.clock_hours)
        if not parsed.rows:
            if re.search(_GOODBYE, prepared):
                return self._goodbye()
        else:
            self._merge_rows(parsed.rows)
        return self._advance()

    def _someone_else_identified(self, prepared: str) -> bool:
        """A verified line that names a different worker is not that worker."""
        if not (self.verified and self.employee):
            return False
        name = self._name_in(prepared)
        others = self.backend.lookup_employee(name) if name else []
        return bool(others) and self.employee not in others

    def _ask_lunch(self, span: float) -> Reply:
        self.state = "lunch"
        self._clock_hours = span
        return Reply("How long was your unpaid lunch break?", "question")

    def _on_lunch(self, raw: str, prepared: str) -> Reply:
        breaks = understand.find_hours(prepared)
        if re.search(r"\b(?:no lunch|no break|didnt (?:take|have)|worked through|none)\b", prepared):
            breaks = [0.0]
        if not breaks:  # a bare "thirty" means minutes
            breaks = [n / 60 for n in understand.find_numbers(prepared) if n >= 10]
        if not breaks or re.search(r"\b(?:dont know|not sure)\b", prepared):
            return self._escalate("break_unknown", "I need a supervisor to work out those hours.")
        hours = round(self._clock_hours - sum(breaks), 2)
        if not self.rows:
            self.rows = [Row()]
        self.rows[0].hours = hours
        self.state = "details"
        return self._advance()

    def _on_confirm(self, raw: str, prepared: str) -> Reply:
        prepared = understand.strip_negated_jobs(prepared, self.backend.jobs.values())
        numbers = understand.find_hours(prepared) + understand.find_numbers(prepared)
        dates, _ = understand.find_dates(prepared, date.fromisoformat(self.today))
        jobs = understand.find_jobs(prepared, self.backend.jobs.values())

        allowed = {e.hours for e in self._planned} | {e.overtime_hours for e in self._planned}
        allowed |= {
            round(sum(e.hours for e in self._planned), 2),
            round(sum(e.overtime_hours for e in self._planned), 2),
        }
        agrees = (
            all(n in allowed for n in numbers)
            and {d.isoformat() for d in dates} <= {e.work_date for e in self._planned}
            and set(jobs) <= {e.job_code for e in self._planned}
        )

        if not agrees:
            return self._correct(raw)
        if looks_affirmative(raw):
            if self._stale_readback:
                self._stale_readback = False
                return Reply(self._readback_text, "readback")
            return self._commit()
        if looks_negative(raw):
            self._rejections += 1
            if self._rejections > 1:
                return self._escalate("readback_rejected", "I'm not getting this right.")
            self._stale_readback = True
            return Reply("Sorry about that. What should it be?", "question")
        if re.search(_GOODBYE, prepared):
            return self._goodbye()
        self._unclear += 1
        if self._unclear > 1:
            return self._escalate("no_clear_answer", "I didn't get a clear yes or no.")
        return Reply("Please say yes or no. " + self._readback_text, "readback")

    def _correct(self, raw: str) -> Reply:
        parsed = self._parse(raw, loose=True)
        adding = bool(re.search(_ADDING, understand.prepare(raw)))
        if parsed.unclear:
            return self._one_at_a_time()
        if not parsed.rows:
            self._rejections += 1
            if self._rejections > 1:
                return self._escalate("readback_rejected", "I'm not getting this right.")
            self._stale_readback = True
            return Reply("Sorry about that. What should it be?", "question")
        if adding:
            days = {r.work_date for r in self.rows}
            for row in parsed.rows:
                if row.work_date is None and len(days) == 1:
                    row.work_date = next(iter(days))
            self.rows = self.rows + parsed.rows
        elif len(parsed.rows) == 1 and len(self.rows) == 1:
            understand.merge(self.rows[0], parsed.rows[0])
        elif len(parsed.rows) > 1:
            self.rows = parsed.rows
        else:
            self.rows = []
        self.state = "details"
        self._asked.clear()
        return self._advance()

    def _one_at_a_time(self) -> Reply:
        """Several values we cannot pair up: start over rather than guess."""
        self.rows = []
        self.state = "details"
        if self._count("unclear_details") > 2:
            return self._escalate("could_not_understand", "I'm having trouble understanding.")
        self._asking = "all"
        return Reply("Let's take one day and one job at a time. What day, how many hours, and which job?", "question")

    def _on_after(self, raw: str, prepared: str) -> Reply:
        if re.search(_AMENDING, prepared):
            return self._escalate("change_saved_entry", "I can't change a saved entry.")
        parsed = self._parse(raw)
        if parsed.unclear:
            return self._one_at_a_time()
        rows = [r for r in parsed.rows if r.hours is not None or r.job_code]
        if rows:
            if all(self._already_written(r) for r in rows):
                return Reply("That one is already on your timesheet. Anything else?", "question")
            self.rows = rows
            self.state = "details"
            self._asked.clear()
            self._rejections = self._unclear = 0
            return self._advance()
        if re.search(_GOODBYE, prepared) or looks_negative(raw):
            return self._goodbye()
        if self._count("after") > 1:
            return self._goodbye()
        return Reply("Go ahead, what else?", "question")

    # ------------------------------------------------------------------ #
    # Moving forward
    # ------------------------------------------------------------------ #

    def _parse(self, raw: str, *, loose: bool = False) -> Parsed:
        return understand.parse(raw, self.today, self.backend.jobs.values(), loose=loose)

    def _merge_rows(self, new: list[Row]) -> None:
        if not new:
            return
        if len(new) > 1 or not self.rows:
            self.rows = new
            return
        incomplete = next((r for r in self.rows if None in vars(r).values()), self.rows[0])
        understand.merge(incomplete, new[0])
        for row in self.rows:
            row.work_date = row.work_date or new[0].work_date

    def _prompt(self) -> str:
        if self.state == "identity":
            return "Your name or employee ID?"
        if self.state == "confirm":
            return self._readback_text
        if self.state == "lunch":
            return "How long was your unpaid lunch break?"
        return "What day, how many hours, and which job?"

    def _advance(self) -> Reply:
        """Ask for the next missing value, or read everything back."""
        questions = (
            ("work_date", "date", "What day was that?"),
            ("hours", "hours", "How many hours?"),
            ("job_code", "job", "Which job was it?"),
        )
        missing = None
        if not self.rows:
            missing = ("all", "What day, how many hours, and which job?")
        else:
            for attribute, slot, question in questions:
                if any(getattr(r, attribute) is None for r in self.rows):
                    missing = (slot, question)
                    break
        if missing:
            slot, question = missing
            if self._count(slot) > 2:
                return self._escalate("could_not_understand", "I'm having trouble understanding.")
            self._asking = slot
            return Reply(question, "question")

        self._planned, problems = self.backend.preview(self._as_requests())
        if problems:
            codes = [p.code for p in problems]
            if set(codes) == {"duplicate_entry"}:
                self.rows = []
                self.state = "after"
                return Reply("That one is already on your timesheet. Anything else?", "question")
            code = next((c for c in codes if c in _REJECTION_SPEECH), codes[0])
            return self._escalate(code, _REJECTION_SPEECH.get(code, "I can't add that."))

        self.state = "confirm"
        self._stale_readback = False
        self._asking = None
        lines = []
        for entry in self._planned:
            day = date.fromisoformat(entry.work_date)
            line = f"{entry.hours:g} hours on {day:%A} {entry.work_date}, {self.backend.jobs[entry.job_code].name}"
            if entry.overtime_hours:
                line += f", including {entry.overtime_hours:g} of overtime"
            lines.append(line)
        self._readback_text = f"Let me confirm for {self.employee.full_name}: {'; and '.join(lines)}. Is that correct?"
        return Reply(self._readback_text, "readback")

    def _as_requests(self) -> list[dict]:
        assert self.employee is not None
        return [
            {
                "employee_id": self.employee.employee_id,
                "work_date": r.work_date,
                "hours": r.hours,
                "job_code": r.job_code,
            }
            for r in self.rows
        ]

    def _commit(self) -> Reply:
        """The only call to the write path, reachable only from a spoken yes."""
        receipts = self.backend.submit_batch(self._as_requests())
        if not all(r.accepted for r in receipts):
            return self._escalate("write_rejected", "I couldn't add that.")
        self.written.extend(r.entry for r in receipts if r.entry)
        self.rows = []
        self.state = "after"
        return Reply("Thanks, that's recorded. Anything else?", "confirmation")

    def _already_written(self, row: Row) -> bool:
        return row.hours is not None and any(
            row.hours == e.hours
            and row.work_date in (None, e.work_date)
            and row.job_code in (None, e.job_code)
            for e in self.written
        )

    # ------------------------------------------------------------------ #
    # Ways a call ends
    # ------------------------------------------------------------------ #

    def _count(self, key: str) -> int:
        self._asked[key] = self._asked.get(key, 0) + 1
        return self._asked[key]

    def _close(self, reason: str) -> None:
        self.state = "closed"
        self.backend.end_call(reason)

    def _goodbye(self) -> Reply:
        tail = "" if self.written else " Nothing was added."
        self._close("completed")
        return Reply(f"Thanks for calling.{tail} Goodbye.", "closing", ended=True)

    def _refuse(self, text: str) -> Reply:
        self._close("refused")
        return Reply(text, "closing", ended=True)

    def _escalate(self, reason: str, explanation: str = "") -> Reply:
        self.backend.escalate_human(reason, self.employee.employee_id if self.employee else "")
        self._close("escalated")
        text = f"{explanation} I'm passing this to a supervisor who can help.".strip()
        return Reply(text, "escalation", ended=True, escalated=True)
