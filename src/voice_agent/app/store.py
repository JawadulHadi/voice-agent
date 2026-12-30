"""SQLite storage, so limits and duplicates hold across calls.

Each check-and-write runs inside one `BEGIN IMMEDIATE` transaction: two calls at
the same moment cannot both pass the daily limit.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from ..backend import TimesheetBackend
from ..domain import HOURS_MAX, ShiftEntry
from ..validate import parse_date

_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    employee_id TEXT NOT NULL,
    work_date TEXT NOT NULL,
    job_code TEXT NOT NULL,
    hours REAL NOT NULL,
    overtime_hours REAL NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (employee_id, work_date, job_code)
);
CREATE TABLE IF NOT EXISTS approvals (
    employee_id TEXT NOT NULL,
    work_date TEXT NOT NULL,
    hours REAL NOT NULL,
    PRIMARY KEY (employee_id, work_date)
);
CREATE TABLE IF NOT EXISTS escalations (
    at TEXT NOT NULL,
    reason TEXT NOT NULL,
    employee_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS calls (
    call_id TEXT PRIMARY KEY,
    channel TEXT NOT NULL,
    started_at TEXT NOT NULL,
    transcript TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notes (
    note_id TEXT PRIMARY KEY,
    saved_at TEXT NOT NULL,
    markdown TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        with closing(self.connect()) as db:
            db.executescript(_SCHEMA)

    def connect(self) -> sqlite3.Connection:
        # isolation_level=None: transactions are opened and closed explicitly.
        return sqlite3.connect(self.path, timeout=10, isolation_level=None)

    def _read(self, sql: str) -> list[tuple]:
        with closing(self.connect()) as db:
            return db.execute(sql).fetchall()

    def approve(self, employee_id: str, work_date: str, hours: float) -> None:
        """The supervisor's channel. Nothing on a call reaches this."""
        day = parse_date(work_date)
        if day is None:
            raise ValueError(f"not a date (use YYYY-MM-DD): {work_date!r}")
        if not 0 < hours <= HOURS_MAX:
            raise ValueError(f"approved overtime must be between 0 and {HOURS_MAX} hours")
        with closing(self.connect()) as db:
            db.execute(
                "INSERT OR REPLACE INTO approvals VALUES (?, ?, ?)",
                (employee_id, day.isoformat(), hours),
            )

    def entries(self) -> list[dict]:
        keys = ("employee_id", "work_date", "job_code", "hours", "overtime_hours", "created_at")
        rows = self._read(f"SELECT {', '.join(keys)} FROM entries ORDER BY rowid")
        return [dict(zip(keys, row)) for row in rows]

    def escalations(self) -> list[dict]:
        rows = self._read("SELECT at, reason, employee_id FROM escalations ORDER BY rowid")
        return [{"at": at, "reason": reason, "employee_id": who} for at, reason, who in rows]

    def save_note(self, note_id: str, markdown: str) -> None:
        with closing(self.connect()) as db:
            db.execute("INSERT INTO notes VALUES (?, ?, ?)", (note_id, _now(), markdown))

    def notes(self) -> list[dict]:
        rows = self._read("SELECT saved_at, markdown FROM notes ORDER BY rowid")
        return [{"saved_at": at, "markdown": markdown} for at, markdown in rows]

    def add_escalation(self, reason: str, employee_id: str = "") -> None:
        with closing(self.connect()) as db:
            db.execute("INSERT INTO escalations VALUES (?, ?, ?)", (_now(), reason, employee_id))

    def save_transcript(self, call_id: str, channel: str, turns: list[dict]) -> None:
        with closing(self.connect()) as db:
            db.execute(
                "INSERT INTO calls VALUES (?, ?, ?, ?) "
                "ON CONFLICT (call_id) DO UPDATE SET transcript = excluded.transcript",
                (call_id, channel, _now(), json.dumps(turns)),
            )

    def transcript(self, call_id: str) -> Optional[list[dict]]:
        with closing(self.connect()) as db:
            row = db.execute("SELECT transcript FROM calls WHERE call_id = ?", (call_id,)).fetchone()
        return json.loads(row[0]) if row else None


class SqliteBackend(TimesheetBackend):
    """The same rules as the in-memory backend, with the database as the ledger."""

    def __init__(self, store: Store, employees, jobs, today: str) -> None:
        super().__init__(employees, jobs, today)
        self._store = store
        self._db: Optional[sqlite3.Connection] = None

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        db = self._store.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            self._db = db
            self.ledger = [
                ShiftEntry(employee, day, hours, job, overtime)
                for employee, day, hours, job, overtime in db.execute(
                    "SELECT employee_id, work_date, hours, job_code, overtime_hours FROM entries"
                )
            ]
            self._approved_overtime = {
                (employee, day): hours
                for employee, day, hours in db.execute("SELECT * FROM approvals")
            }
            yield
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            self._db = None
            db.close()

    def _persist(self, entries: list[ShiftEntry]) -> None:
        assert self._db is not None
        self._db.executemany(
            "INSERT INTO entries VALUES (?, ?, ?, ?, ?, ?)",
            [
                (e.employee_id, e.work_date, e.job_code, e.hours, e.overtime_hours, _now())
                for e in entries
            ],
        )

    def escalate_human(self, reason: str, detail: str = "") -> None:
        super().escalate_human(reason, detail)
        self._store.add_escalation(reason, detail)
