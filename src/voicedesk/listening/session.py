"""A listening session: what was heard, what was written, and when it is saved."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import date
from typing import Optional

from .consent import looks_affirmative, looks_negative
from .lines import Item, describe, understand_line
from .segments import split
from .when import find_time, find_when
from .details import find_amount
from .words import MONTHS, WEEKDAYS, detail_text, redact

MAX_UTTERANCES = 200
TAKEN_BACK = "[taken back]"
_CORRECTION_RE = re.compile(r"^(?:(?:no wait|no|actually|sorry|i mean|make that|make it)\b[\s,]*)+", re.IGNORECASE)
# "sorry" and "actually" also start ordinary sentences; these do not.
_SURE_CORRECTION_RE = re.compile(r"\b(?:no wait|i mean|make that|make it)\b", re.IGNORECASE)
# Words a bare new value is made of; anything much beyond these is a new sentence.
_VALUE_WORDS_RE = re.compile(
    rf"\b(?:at|on|to|for|it|is|make|that|change|instead|the|am|pm|o'?clock|next|this|last|tomorrow|today|tonight|yesterday|"
    rf"day|after|morning|afternoon|evening|night|noon|midnight|dollars?|rupees?|rs|euros?|pounds?|usd|pkr|"
    rf"hundred|thousand|lakh|million|crore|billion|cents?|pence|paise|"
    rf"{'|'.join(WEEKDAYS)}|{'|'.join(MONTHS)}|\d+(?::\d\d)?(?:st|nd|rd|th|am|pm|k)?)\b|'s\b|[$€£,.]"
)
# "Remove that stain" is a chore, so only "scratch that" may be followed by more words.
_REMOVE_RE = re.compile(
    r"^(?:scratch that\b|(?:scratch it|(?:delete|remove|forget) (?:that|it|the last one)|undo(?: that)?)(?=[\s,.!]*$))[\s,.!]*",
    re.IGNORECASE,
)
# Words that answer or stall but carry nothing to write down.
_FILLER_RE = re.compile(r"(?:(?:yes|yeah|yep|no|nope|okay|ok|sure|um+|uh+|oh|so|well|but|and|thanks|thank you)\b[\s,.!]*)+", re.IGNORECASE)
_HALF_DAY_RE = re.compile(r"^(?:in the )?(morning|afternoon|evening|night|am|pm)\.?$", re.IGNORECASE)
_SAVE_RE = re.compile(r"^(?:save(?: (?:it|that|them|this))?|that'?s (?:all|it|everything)|i'?m done|done)[.!]?$", re.IGNORECASE)
_RECAP_RE = re.compile(r"^(?:read (?:it|that) back|what (?:do you have|did you (?:understand|hear|get))|recap)[.?!]?$", re.IGNORECASE)
_CLEAR_RE = re.compile(r"^(?:start over|clear (?:everything|all|it))[.!]?$", re.IGNORECASE)
_CANCEL_RE = re.compile(r"^(?:cancel|goodbye|bye|stop listening)[.!]?$", re.IGNORECASE)


@dataclass
class NoteReply:
    text: str
    ended: bool = False
    saved: bool = False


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
            if looks_negative(said):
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
        for start, end in split(said):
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
            sure = bool(correction and _SURE_CORRECTION_RE.search(correction.group(0)))
            if correction and self.items:
                note = self._correct(self.items[-1], segment[correction.end():], sure=sure)
                if note:
                    self.items[-1].cite(index, start, segment)
                    changed.append(note)
                    continue
            item = understand_line(segment, self.today, index, start)
            if self.items and sure:
                item.unsure.append("this sounds like a correction, so check the line before")
            self.items.append(item)
            added.append(item)
        self._withdraw(removed)  # after the loop, which reads positions in `said`
        return NoteReply(self._acknowledge(added, changed))

    def _withdraw(self, removed: list[Item]) -> None:
        """Words that were taken back are not kept, so they are not saved either."""
        spans = []
        for gone in removed:
            spans += [{"utterance": gone.utterance, "start": gone.start, "end": gone.end}, *gone.also]
        # Last first, across all of them, so no replacement moves one still to be done.
        for span in sorted(spans, key=lambda s: (s["utterance"], s["start"]), reverse=True):
            index, start, end = span["utterance"], span["start"], span["end"]
            line = self.heard[index]
            self.heard[index] = line[:start] + TAKEN_BACK + line[end:]
            delta = len(TAKEN_BACK) - (end - start)
            for item in self.items:
                if item.utterance == index and item.start >= end:
                    item.start += delta
                    item.end += delta
                for later in item.also:
                    if later["utterance"] == index and later["start"] >= end:
                        later["start"] += delta
                        later["end"] += delta

    def _correct(self, item: Item, words: str, *, sure: bool) -> Optional[str]:
        """Apply "no wait, 4 pm" to the line before it, and say what changed."""
        detail = detail_text(words)
        if len(_VALUE_WORDS_RE.sub(" ", detail).split()) > (1 if sure else 0):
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
            item.unsure = [u for u in item.unsure if "morning" not in u and "time" not in u] + time_unsure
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
            "heard": list(self.heard),
            "items": [asdict(i) for i in self.items],
            "markdown": self.markdown(),
        }
