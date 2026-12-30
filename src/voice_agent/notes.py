"""Listen, then write down what was understood.

Three rules make this different from a transcript or a summary:

1. Every written line carries the exact words it came from.
2. What is unclear is marked and asked about, never guessed.
3. Nothing is paraphrased into existence: a line is the caller's own wording,
   plus details read out of those same words.

Plain rules, no model: free, offline and reproducible. Speech that fits no known
kind is kept word for word as a note.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Optional

from .consent import looks_affirmative, looks_negative
from .understand import WEEKDAYS, _words_to_numbers

MAX_UTTERANCES = 200
TAKEN_BACK = "[taken back]"

_MONTHS = (
    "january february march april may june july august september october november december"
).split()
_SENSITIVE_RE = re.compile(r"\b\d{3}[- ]\d{2}[- ]\d{4}\b|\b(?:\d[ \-]?){13,19}\b")

# Where one thought ends and the next begins. The text between boundaries is kept as is.
_BOUNDARY_RE = re.compile(
    r"(?<=[.!?;])\s+(?![ap]\.m)"
    r"|,?\s+(?:and then|and also|also|then|plus)\s+"
    r"|(?<!\byou)(?<!\bplease)(?<!\bthat),?\s+(?:and\s+)?(?=(?:i need to|i have to|i should|i must|we need to|remind me|"
    r"don'?t forget|we decided|we agreed|scratch that)\b)"
    r"|,?\s+and\s+(?=(?:the meeting|there'?s|there is|i have a|we have a)\b)"
    r"|,?\s+and\s+(?=(?:call|email|text|send|buy|order|pay|book|finish|ask|tell|meet|schedule|pick up)\b)"
    r"|,\s*(?=(?:no wait|actually|sorry|i mean|make that|make it)\b)",
    re.IGNORECASE,
)

# A piece that only says when, or only clears the throat, belongs to what follows it.
_LEAD_IN_RE = re.compile(
    rf"(?:(?:on|at|by|in|the|this|next|tomorrow|today|tonight|morning|afternoon|evening|night|week|month|first|so|and|"
    rf"please|hey|um+|uh+|i think|after that|{'|'.join(WEEKDAYS)}|{'|'.join(_MONTHS)}|\d+(?:st|nd|rd|th)?)\b[\s,]*)+",
    re.IGNORECASE,
)
_CORRECTION_RE = re.compile(r"^(?:(?:no wait|no(?=,)|actually|sorry|i mean|make that|make it)\b[\s,]*)+", re.IGNORECASE)
_SURE_CORRECTION_RE = re.compile(r"^(?:no wait|i mean|make that|make it)\b", re.IGNORECASE)
# Words a bare new value is made of; anything much beyond these is a new sentence.
_VALUE_WORDS_RE = re.compile(
    rf"\b(?:at|on|to|for|it|is|make|that|change|instead|the|am|pm|o'?clock|next|this|last|tomorrow|today|tonight|yesterday|"
    rf"day|after|morning|afternoon|evening|night|noon|midnight|dollars?|rupees?|rs|euros?|pounds?|usd|pkr|"
    rf"{'|'.join(WEEKDAYS)}|{'|'.join(_MONTHS)}|\d+(?::\d\d)?(?:st|nd|rd|th|am|pm)?)\b|[$€£,.]"
)
# "Remove that stain" is a chore, so only "scratch that" may be followed by more words.
_REMOVE_RE = re.compile(
    r"^(?:scratch that\b|(?:scratch it|(?:delete|remove|forget) (?:that|it|the last one)|undo(?: that)?)(?=[\s,.!]*$))[\s,.!]*",
    re.IGNORECASE,
)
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
_SHOPPING_RE = re.compile(
    r"\b(?:buy|(?<!\bin )(?<!\bthe )(?<!\ban )(?<!\bmy )order|shopping list(?: is)?:?)\s+(.+)$", re.IGNORECASE
)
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

_PERSON_RE = re.compile(
    r"\b(?i:call|email|text|message|tell|ask|meet|meeting|pay|send|with|from|to)\s+"
    r"([A-Z][a-z']+(?:\s+[A-Z][a-z']+)?)(?:\s+and\s+([A-Z][a-z']+))?"
)
_RELATION_RE = re.compile(r"\b(mom|mum|dad|boss|manager|doctor|dentist|client|team|landlord|wife|husband)\b", re.IGNORECASE)
_NOT_NAMES = {w.title() for w in (*WEEKDAYS, *_MONTHS)} | {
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
_TIME_RE = re.compile(
    r"\b(?:at|by|around|before|after) (\d{1,2})(?:[:.](\d\d))?(?![\d,.]\d)\s*(am\b|pm\b|o'?clock\b)?"
    r"(?!\s*(?:dollars?|rupees?|euros?|pounds?|days?|weeks?|months?|people|percent|%|hours?|st\b|nd\b|rd\b|th\b))|"
    r"(?<![\d:])(\d{1,2})(?::(\d\d))?\s*(am|pm)\b"
)
# Words that answer or stall but carry nothing to write down.
_FILLER_RE = re.compile(r"(?:(?:yes|yeah|yep|no|nope|okay|ok|sure|um+|uh+|oh|so|well|but|and|thanks|thank you)\b[\s,.!]*)+", re.IGNORECASE)
_HALF_DAY_RE = re.compile(r"^(?:in the )?(morning|afternoon|evening|night|am|pm)\.?$", re.IGNORECASE)

_SAVE_RE = re.compile(r"^(?:save(?: (?:it|that|them|this))?|that'?s (?:all|it|everything)|i'?m done|done)[.!]?$", re.IGNORECASE)
_RECAP_RE = re.compile(r"^(?:read (?:it|that) back|what (?:do you have|did you (?:understand|hear|get))|recap)[.?!]?$", re.IGNORECASE)
_CLEAR_RE = re.compile(r"^(?:start over|clear (?:everything|all|it))[.!]?$", re.IGNORECASE)
_CANCEL_RE = re.compile(r"^(?:cancel|goodbye|bye|stop listening)[.!]?$", re.IGNORECASE)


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


@dataclass
class NoteReply:
    text: str
    ended: bool = False
    saved: bool = False


def redact(text: str) -> str:
    return _SENSITIVE_RE.sub("[redacted]", text)


def _detail_text(segment: str) -> str:
    """Lowercase with number words as digits, commas inside numbers kept."""
    t = segment.lower().replace("\u2019", "'")
    t = re.sub(r"\b([ap])\.\s?m\.?", r"\1m", t)
    t = re.sub(r"(?<!\d),|,(?!\d)|[?!;]|\.(?!\d)", " , ", t)
    return _words_to_numbers(t)


def _next_weekday(today: date, weekday: int) -> date:
    return today + timedelta(days=(weekday - today.weekday()) % 7 or 7)


def find_when(text: str, today: date) -> tuple[Optional[str], list[str]]:
    """A date for something being planned: plain weekdays look forward."""
    unsure: list[str] = []
    named = set(re.findall(rf"\b(?:tomorrow|today|tonight|yesterday|{'|'.join(WEEKDAYS)})\b", text))
    if len(named - {"tonight"}) > 1:
        unsure.append("more than one day is mentioned")
    for phrase, offset in (("day after tomorrow", 2), ("tomorrow", 1), ("tonight", 0),
                           ("today", 0), ("yesterday", -1)):
        if re.search(rf"\b{phrase}\b", text):
            return (today + timedelta(days=offset)).isoformat(), unsure
    span = re.search(r"\bin (\d{1,3}) (day|week)s?\b", text)
    if span:
        days = int(span.group(1)) * (7 if span.group(2) == "week" else 1)
        return (today + timedelta(days=days)).isoformat(), unsure

    months = "|".join(_MONTHS)
    match = re.search(rf"\b({months}) (?:the )?(\d{{1,2}})(?:st|nd|rd|th)?\b", text)
    month_day = (match.group(1), match.group(2)) if match else None
    if not month_day:
        match = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?({months})\b", text)
        month_day = (match.group(2), match.group(1)) if match else None
    ordinal = re.search(r"\bthe (\d{1,2})(?:st|nd|rd|th)\b", text)
    try:
        if month_day:
            month = _MONTHS.index(month_day[0]) + 1
            found = date(today.year, month, int(month_day[1]))
            if found < today:
                found = date(today.year + 1, month, int(month_day[1]))
            return found.isoformat(), unsure
        if ordinal:
            found = today.replace(day=1)
            day = int(ordinal.group(1))
            if day < today.day:
                found = (found + timedelta(days=32)).replace(day=1)
            return found.replace(day=day).isoformat(), unsure
    except ValueError:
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


def find_amount(text: str) -> Optional[str]:
    match = _MONEY_RE.search(text)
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


def _shopping_list(segment: str) -> list[str]:
    match = _SHOPPING_RE.search(segment)
    if not match:
        return []
    rest = re.split(
        r"\b(?:tomorrow|today|tonight|on|at|for|from|before|after|by|next|this)\b", match.group(1), flags=re.I
    )[0]
    parts = re.split(r",|\band\b", rest)
    return [p for p in (re.sub(r"^\s*(?:some|a|an|the)\s+", "", part).strip(" .!?") for part in parts) if p]


def _kind(segment: str) -> str:
    question = bool(_QUESTION_RE.search(segment))
    if _DECISION_RE.search(segment):
        return "decision"
    if question and not re.search(r"\b(?:remind me|don'?t forget)\b", segment, re.I):
        return "question"
    if _SHOPPING_RE.search(segment):
        return "shopping"
    if _PAYMENT_RE.search(segment):
        return "payment"
    if _MEETING_RE.search(segment):
        return "meeting"
    if _TASK_RE.search(segment):
        return "task"
    return "note"


def _segments(text: str) -> list[tuple[int, int]]:
    spans, position = [], 0
    for boundary in _BOUNDARY_RE.finditer(text):
        spans.append((position, boundary.start()))
        position = boundary.end()
    spans.append((position, len(text)))
    trimmed = []
    for start, end in spans:
        while start < end and text[start] in " ,":
            start += 1
        while end > start and text[end - 1] in " ,":
            end -= 1
        if re.search(r"[A-Za-z0-9]", text[start:end]):
            trimmed.append((start, end))
    joined: list[tuple[int, int]] = []
    carried: Optional[int] = None
    for start, end in trimmed:
        if carried is not None:
            start, carried = carried, None
        if _LEAD_IN_RE.fullmatch(text[start:end]):
            carried = start
        else:
            joined.append((start, end))
    if carried is not None:
        joined.append((carried, trimmed[-1][1]))
    return joined


def understand_line(segment: str, today: date, utterance: int, start: int) -> Item:
    detail = _detail_text(segment)
    when, date_unsure = find_when(detail, today)
    at, time_unsure = find_time(detail)
    lead = _LEAD_RE.match(segment)
    kind = _kind(segment.strip())
    text = segment[lead.end() if lead else 0:].strip(" .,!" if kind == "question" else " .,!?") or segment.strip()
    contact = _EMAIL_RE.search(segment) or _PHONE_RE.search(segment)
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
        contact=contact.group(0) if contact else None,
        shopping=_shopping_list(segment) if kind == "shopping" else [],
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


class NoteSession:
    """One listening session. Nothing is saved until the speaker says yes."""

    def __init__(self, today: str) -> None:
        self.today = date.fromisoformat(today)
        self.heard: list[str] = []
        self.items: list[Item] = []
        self.confirming = False
        self.closed = False

    def opening(self) -> NoteReply:
        return NoteReply("I'm listening. Say what's on your mind, then say save.")

    def hear(self, text: str) -> NoteReply:
        if self.closed:
            return NoteReply("This note is closed.", ended=True)
        said = redact(text.strip())
        if not said:
            return NoteReply("I didn't catch that.")
        if self.confirming:
            self.confirming = False
            if looks_affirmative(said):
                self.closed = True
                return NoteReply("Saved.", ended=True, saved=True)
            if looks_negative(said) and len(said.split()) <= 3:
                return NoteReply("Not saved. Tell me what to change, or say scratch that.")

        if _CANCEL_RE.match(said):
            self.closed = True
            return NoteReply("Closed without saving.", ended=True)
        if _CLEAR_RE.match(said):
            self.items, self.heard = [], []
            return NoteReply("Cleared. Start again.")
        if _SAVE_RE.match(said):
            return self._read_back(ask_to_save=True)
        if _RECAP_RE.match(said):
            return self._read_back(ask_to_save=False)
        if len(self.heard) >= MAX_UTTERANCES:
            return NoteReply("This note is full. Say save.")
        half = _HALF_DAY_RE.match(said)
        if half and self._settle_time(half.group(1).lower(), said):
            return NoteReply("Thanks, updated.")
        return self._take(said)

    def _take(self, said: str) -> NoteReply:
        index = len(self.heard)
        self.heard.append(said)
        added: list[Item] = []
        removed: list[Item] = []
        changed: list[str] = []
        for start, end in _segments(said):
            segment = said[start:end]
            if _FILLER_RE.fullmatch(segment):
                continue
            remove = _REMOVE_RE.match(segment)
            if remove:
                if self.items:
                    gone = self.items.pop()
                    added = [i for i in added if i is not gone]
                    removed.append(gone)
                    changed.append(f"removed: {gone.text}")
                start += remove.end()
                segment = said[start:end]
                if not segment:
                    continue
            correction = _CORRECTION_RE.match(segment)
            if correction and self.items:
                note = self._correct(self.items[-1], segment[correction.end():])
                if note:
                    self.items[-1].cite(index, start, segment)
                    changed.append(note)
                    continue
            item = understand_line(segment, self.today, index, start)
            if self.items and _SURE_CORRECTION_RE.match(segment):
                item.unsure.append("this sounds like a correction, so check the line before")
            self.items.append(item)
            added.append(item)
        for gone in removed:  # after the loop, which reads positions in `said`
            self._withdraw(gone)
        return NoteReply(self._acknowledge(added, changed))

    def _withdraw(self, gone: Item) -> None:
        """Words that were taken back are not kept, so they are not saved either."""
        spans = [{"utterance": gone.utterance, "start": gone.start, "end": gone.end}, *gone.also]
        for span in sorted(spans, key=lambda s: (s["utterance"], s["start"]), reverse=True):
            index, start, end = span["utterance"], span["start"], span["end"]
            line = self.heard[index]
            self.heard[index] = line[:start] + TAKEN_BACK + line[end:]
            shift = len(TAKEN_BACK) - (end - start)
            for item in self.items:
                if item.utterance == index and item.start >= end:
                    item.start += shift
                    item.end += shift
                for later in item.also:
                    if later["utterance"] == index and later["start"] >= end:
                        later["start"] += shift
                        later["end"] += shift

    def _correct(self, item: Item, words: str) -> Optional[str]:
        """Apply "no wait, 4 pm" to the line before it, and say what changed."""
        detail = _detail_text(words)
        if len(_VALUE_WORDS_RE.sub(" ", detail).split()) > 1:
            return None
        bare = re.fullmatch(r"\s*(?:at )?(\d{1,2}(?::\d\d)?\s*(?:am|pm)?)[\s,]*", detail)
        at, time_unsure = find_time(f"at {bare.group(1)}" if bare and item.time else detail)
        when, date_unsure = find_when(detail, self.today)
        amount = find_amount(detail)
        changes = []
        for name, new in (("date", when), ("time", at), ("amount", amount)):
            old = getattr(item, name)
            if new and new != old:
                setattr(item, name, new)
                changes.append(f"{name} {old or 'not set'} to {new}")
        if not changes:
            return None
        if at:
            item.unsure = [u for u in item.unsure if "morning" not in u] + time_unsure
        if when:
            item.unsure = [u for u in item.unsure if "day" not in u.lower()] + date_unsure
        item.changes += changes
        return "changed " + ", ".join(changes)

    def _settle_time(self, half: str, said: str) -> bool:
        for item in reversed(self.items):
            question = next((u for u in item.unsure if "morning or the afternoon" in u), None)
            if question and item.time:
                hour, minute = item.time.split(":")
                hour = int(hour) % 12 + (0 if half in ("morning", "am") else 12)
                item.time = f"{hour:02d}:{minute}"
                item.unsure.remove(question)
                item.cite(len(self.heard), 0, said)
                self.heard.append(said)
                return True
        return False

    def _acknowledge(self, added: list[Item], changed: list[str]) -> str:
        parts = list(changed)
        if len(added) == 1:
            parts.append(f"got a {describe(added[0])}")
        elif added:
            parts.append(f"got {len(added)} things")
        if not parts:
            return "Okay, nothing new to write down."
        text = "; ".join(parts)
        text = text[0].upper() + text[1:] + "."
        question = next((u for i in added for u in i.unsure), None)
        if question:
            text += f" Not sure: {question.rstrip('?')}?" if question.startswith("is ") else f" Not sure: {question}."
        return text

    def _read_back(self, *, ask_to_save: bool) -> NoteReply:
        if not self.items:
            return NoteReply("I have nothing written down yet.")
        lines = "; ".join(describe(i) for i in self.items[:6])
        more = f"; and {len(self.items) - 6} more" if len(self.items) > 6 else ""
        open_questions = sum(len(i.unsure) for i in self.items)
        doubt = f" {open_questions} still unclear." if open_questions else ""
        self.confirming = ask_to_save
        ask = " Should I save this?" if ask_to_save else ""
        return NoteReply(f"I have {len(self.items)}: {lines}{more}.{doubt}{ask}")

    def markdown(self) -> str:
        lines = [f"# Note, {self.today.isoformat()}", "", "## What I understood", ""]
        for item in self.items:
            lines.append(f"- {describe(item)}")
            if item.people:
                lines.append(f"  - who: {', '.join(item.people)}")
            if item.contact:
                lines.append(f"  - contact: {item.contact}")
            for doubt in item.unsure:
                lines.append(f"  - not sure: {doubt}")
            lines.append(f'  - from: "{item.quote}"')
            lines += [f'  - then: "{later["quote"]}"' for later in item.also]
        lines += ["", "## What I heard", ""] + [f"> {line}" for line in self.heard]
        return "\n".join(lines) + "\n"

    def state(self) -> dict:
        return {
            "confirming": self.confirming,
            "heard": self.heard,
            "items": [asdict(i) for i in self.items],
            "markdown": self.markdown(),
        }
