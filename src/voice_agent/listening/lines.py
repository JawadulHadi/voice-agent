"""One thought in, one written line out."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

from .details import SHOPPING_RE, find_amount, find_contact, find_people, shopping_list
from .when import find_time, find_when
from .words import detail_text

_LEAD_RE = re.compile(
    r"^(?:(?:um+|uh+|so|okay|ok|well|and|also|then|please|hey)\b[\s,]*)*"
    r"(?:(?:can you |could you )?remind me (?:to|that)\s+|don'?t (?:let me )?forget (?:to|that)\s+|"
    r"(?:i|we)(?:'ve got| have| need| should| must| got)(?: to)?\s+(?=(?:email|call|send|buy|order|pay|book|"
    r"finish|ask|tell|meet|schedule|pick|submit|prepare|review|fix|update|write|clean|go|see|water)\b))?",
    re.IGNORECASE,
)
_TASK_RE = re.compile(
    r"\b(?:remind me|don'?t forget|do not forget|need to|have to|got to|i should|i must)\b|"
    r"^(?:please )?(?:call|email|text|send|pick up|do (?:the|my)|wash|water|lock|check|take|finish|submit|prepare|review|fix|update|ask|tell|book|schedule|write|clean)\b",
    re.IGNORECASE,
)
_DECISION_RE = re.compile(r"\b(?:we decided|we agreed|decided to|agreed to|let'?s go with|we'?ll go with)\b", re.IGNORECASE)
_PAYMENT_RE = re.compile(r"\b(?:pay|paid|owes?|transfer)\b", re.IGNORECASE)
_MEETING_RE = re.compile(
    r"\b(?:meeting|appointment|interview|lunch|dinner|coffee) (?:with|at|on|tomorrow|today)\b|"
    r"\b(?:i have|we have|there is|there's) (?:a |an )?(?:\w+ )?(?:meeting|appointment|interview)\b|"
    r"\b(?:\w+ )?(?:appointment|interview)\b|\b(?:the|our|my) (?:\w+ )?meeting\b|\blet'?s meet\b|^meet(?:ing)? ",
    re.IGNORECASE,
)
# "Do the laundry" is not a question, so a question word alone is not enough.
_QUESTION_RE = re.compile(
    r"\?$|^(?:(?:what|where|who|why|how|when)(?:'s)?\s+(?:is|are|am|was|were|do|does|did|can|could|should|will|would|time|day|much|many)\b|"
    r"(?:is|are|can|could|should|will|would|do|does|did)\s+(?:i|we|you|they|he|she|it|there)\b|(?:is|are)\s+(?:the|my|our)\b)",
    re.IGNORECASE,
)


@dataclass
class Item:
    """One written line, with the evidence for it."""

    kind: str
    text: str
    quote: str
    utterance: int
    start: int
    end: int
    date: Optional[str] = None
    time: Optional[str] = None
    people: list[str] = field(default_factory=list)
    amount: Optional[str] = None
    contact: Optional[str] = None
    shopping: list[str] = field(default_factory=list)
    unsure: list[str] = field(default_factory=list)
    changes: list[str] = field(default_factory=list)
    also: list[dict] = field(default_factory=list)  # later words that changed this line

    def cite(self, utterance: int, start: int, quote: str) -> None:
        self.also.append({"utterance": utterance, "start": start, "end": start + len(quote), "quote": quote})


def kind_of(segment: str) -> str:
    question = bool(_QUESTION_RE.search(segment))
    if _DECISION_RE.search(segment):
        return "decision"
    if question and not re.search(r"\b(?:remind me|don'?t forget)\b", segment, re.I):
        return "question"
    if SHOPPING_RE.search(segment):
        return "shopping"
    if _PAYMENT_RE.search(segment):
        return "payment"
    if _MEETING_RE.search(segment):
        return "meeting"
    if _TASK_RE.search(segment):
        return "task"
    return "note"


def understand_line(segment: str, today: date, utterance: int, start: int) -> Item:
    detail = detail_text(segment)
    when, date_unsure = find_when(detail, today)
    at, time_unsure = find_time(detail)
    lead = _LEAD_RE.match(segment)
    kind = kind_of(segment.strip())
    text = segment[lead.end() if lead else 0:].strip(" .,!" if kind == "question" else " .,!?") or segment.strip()
    return Item(
        kind=kind,
        text=text[0].upper() + text[1:],
        quote=segment,
        utterance=utterance,
        start=start,
        end=start + len(segment),
        date=when,
        time=at,
        people=find_people(segment),
        amount=find_amount(detail),
        contact=find_contact(segment),
        shopping=shopping_list(segment) if kind == "shopping" else [],
        unsure=date_unsure + time_unsure,
    )


def describe(item: Item) -> str:
    """The line as a person would say it back."""
    details = []
    if item.date:
        day = date.fromisoformat(item.date)
        details.append(f"{day:%A} {day.day} {day:%B}")
    if item.time:
        details.append(item.time)
    if item.amount:
        details.append(item.amount)
    body = ", ".join(item.shopping) if item.shopping else item.text.rstrip("?.")
    now = "now " if item.changes else ""  # the wording may still hold the old value
    tail = f" ({now}{', '.join(details)})" if details else ""
    return f"{item.kind}: {body}{tail}"
