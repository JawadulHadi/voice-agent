"""Live calls: one Conversation per call, shared by the browser and the phone."""

from __future__ import annotations

import json
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Optional

from ..conversation import Conversation, Reply
from ..domain import Employee, Job
from .store import SqliteBackend, Store

MAX_CALLS = 100
CALL_TTL_S = 900
MAX_UTTERANCE_CHARS = 500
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
