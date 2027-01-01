"""SQLite storage. Only notes the speaker approved are ever written."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    note_id TEXT PRIMARY KEY,
    saved_at TEXT NOT NULL,
    markdown TEXT NOT NULL
);
"""


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        with closing(self._connect()) as db:
            db.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        # isolation_level=None: every statement commits by itself.
        return sqlite3.connect(self.path, timeout=10, isolation_level=None)

    def save_note(self, note_id: str, markdown: str) -> None:
        saved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with closing(self._connect()) as db:
            db.execute("INSERT INTO notes VALUES (?, ?, ?)", (note_id, saved_at, markdown))

    def notes(self, limit: int = -1) -> list[dict]:
        """Saved notes, oldest first. `limit` keeps only the newest ones."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT saved_at, markdown FROM notes ORDER BY rowid DESC LIMIT ?", (limit,)
            ).fetchall()
        return [{"saved_at": at, "markdown": markdown} for at, markdown in reversed(rows)]
