"""Live sessions: timesheet calls (browser and phone) and listening notes."""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

from ..conversation import Conversation, Reply
from ..domain import Employee, Job
from ..notes import NoteReply, NoteSession
from .store import SqliteBackend, Store

MAX_CALLS = 100
CALL_TTL_S = 900
MAX_UTTERANCE_CHARS = 500
MAX_NOTES = 100
NOTE_TTL_S = 3600
MAX_NOTE_CHARS = 2000
_SENSITIVE_RE = re.compile(r"\b\d{3}[- ]\d{2}[- ]\d{4}\b|\b(?:\d[ \-]?){13,19}\b")


class Busy(RuntimeError):
    pass


class UnknownCall(KeyError):
    pass


def redact(text: str) -> str:
    """Card and social security numbers never reach the database."""
    return _SENSITIVE_RE.sub("[redacted]", text)


@dataclass
class Roster:
    employees: list[Employee]
    jobs: list[Job]
    phones: dict[str, str] = field(default_factory=dict)  # caller number -> employee_id

    @classmethod
    def load(cls, path: Path) -> "Roster":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            employees=[Employee.from_dict(e) for e in data["employees"]],
            jobs=[Job.from_dict(j) for j in data["jobs"]],
            phones={e["phone"]: e["employee_id"] for e in data["employees"] if e.get("phone")},
        )


@dataclass
class _Call:
    conversation: Conversation
    channel: str
    turns: list[dict]
    touched: float


class CallService:
    def __init__(self, store: Store, roster: Roster, *, today: Optional[str] = None) -> None:
        self.store = store
        self.roster = roster
        self._today = today
        self._calls: dict[str, _Call] = {}
        self._lock = threading.Lock()

    @property
    def today(self) -> str:
        return self._today or date.today().isoformat()

    def start(
        self,
        channel: str,
        *,
        call_id: Optional[str] = None,
        verified_employee_id: Optional[str] = None,
    ) -> tuple[str, Reply]:
        with self._lock:
            cutoff = time.monotonic() - CALL_TTL_S
            self._calls = {k: c for k, c in self._calls.items() if c.touched > cutoff}
            if len(self._calls) >= MAX_CALLS:
                raise Busy("too many calls in progress")
            call_id = call_id or secrets.token_urlsafe(16)
            backend = SqliteBackend(self.store, self.roster.employees, self.roster.jobs, self.today)
            conversation = Conversation(
                backend, self.today, verified_employee_id=verified_employee_id
            )
            call = _Call(conversation, channel, [], time.monotonic())
            self._calls[call_id] = call
            reply = conversation.opening()
            self._record(call_id, call, None, reply)
            return call_id, reply

    def say(self, call_id: str, text: str) -> Reply:
        """An empty utterance means the line was silent."""
        with self._lock:
            call = self._calls.get(call_id)
            if call is None:
                raise UnknownCall(call_id)
            call.touched = time.monotonic()
            text = text.strip()[:MAX_UTTERANCE_CHARS]
            reply = call.conversation.hear(text) if text else call.conversation.silence()
            self._record(call_id, call, text, reply)
            if reply.ended:
                del self._calls[call_id]
            return reply

    def _record(self, call_id: str, call: _Call, said: Optional[str], reply: Reply) -> None:
        if said is not None:
            call.turns.append({"role": "caller", "text": redact(said)})
        call.turns.append({"role": "agent", "text": reply.text})
        self.store.save_transcript(call_id, call.channel, call.turns)


class NoteService:
    """Listening sessions live in memory; only a note the speaker approved is stored."""

    def __init__(self, store: Store, *, today: Optional[str] = None) -> None:
        self.store = store
        self._today = today
        self._sessions: dict[str, tuple[NoteSession, float]] = {}
        self._lock = threading.Lock()

    def start(self) -> dict:
        with self._lock:
            cutoff = time.monotonic() - NOTE_TTL_S
            self._sessions = {k: v for k, v in self._sessions.items() if v[1] > cutoff}
            if len(self._sessions) >= MAX_NOTES:
                raise Busy("too many notes in progress")
            note_id = secrets.token_urlsafe(16)
            session = NoteSession(self._today or date.today().isoformat())
            self._sessions[note_id] = (session, time.monotonic())
            return {"note_id": note_id, **asdict(session.opening()), **session.state()}

    def say(self, note_id: str, text: str) -> dict:
        with self._lock:
            if note_id not in self._sessions:
                raise UnknownCall(note_id)
            session = self._sessions[note_id][0]
            self._sessions[note_id] = (session, time.monotonic())
            if len(text) > MAX_NOTE_CHARS:
                # Cutting it short would write down something that was not said.
                reply = NoteReply("That was too long to take in one go. Say it in shorter pieces.")
            else:
                reply = session.hear(text)
            if reply.saved:
                try:
                    self.store.save_note(note_id, session.markdown())
                except sqlite3.Error:
                    session.closed = False
                    reply = NoteReply("I could not save it. Say save to try again.")
            if reply.ended:
                del self._sessions[note_id]
            return {**asdict(reply), **session.state()}
