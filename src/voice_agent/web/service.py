"""Listening sessions in progress. They live in memory until the speaker saves."""

from __future__ import annotations

import secrets
import sqlite3
import threading
import time
from dataclasses import asdict
from datetime import date
from typing import Optional

from ..listening import NoteReply, NoteSession
from .store import Store

MAX_SESSIONS = 100
SESSION_TTL_S = 3600
MAX_UTTERANCE_CHARS = 2000


class Busy(RuntimeError):
    pass


class UnknownNote(KeyError):
    pass


class NoteService:
    def __init__(self, store: Store, *, today: Optional[str] = None) -> None:
        self.store = store
        self._today = today
        self._sessions: dict[str, tuple[NoteSession, float]] = {}
        self._lock = threading.Lock()

    def _drop_expired(self) -> None:
        """Forget notes left alone too long. Call with the lock held."""
        cutoff = time.monotonic() - SESSION_TTL_S
        self._sessions = {k: v for k, v in self._sessions.items() if v[1] > cutoff}

    def start(self) -> dict:
        with self._lock:
            self._drop_expired()
            if len(self._sessions) >= MAX_SESSIONS:
                raise Busy("too many notes in progress")
            note_id = secrets.token_urlsafe(16)
            session = NoteSession(self._today or date.today().isoformat())
            self._sessions[note_id] = (session, time.monotonic())
            return {"note_id": note_id, **asdict(session.opening()), **session.state()}

    def say(self, note_id: str, text: str) -> dict:
        with self._lock:
            self._drop_expired()
            if note_id not in self._sessions:
                raise UnknownNote(note_id)
            session = self._sessions[note_id][0]
            self._sessions[note_id] = (session, time.monotonic())
            if len(text) > MAX_UTTERANCE_CHARS:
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
