"""The command line."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

# Lets this file run by itself (the editor's run button) as well as in the suite.
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / part) for part in ("src", ".")]

from voice_agent import cli  # noqa: E402
from voice_agent.web.service import NoteService  # noqa: E402
from voice_agent.web.store import Store  # noqa: E402


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = str(Path(folder.name) / "t.db")

    def test_no_command_means_serve(self) -> None:
        args = cli.parse_args(["--db", self.db])
        self.assertEqual((args.command, args.port, args.db), ("serve", cli.DEFAULT_PORT, self.db))

    def test_saved_notes_are_printed(self) -> None:
        Store(self.db).save_note("a", "# A note")
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["--db", self.db, "notes"]), 0)
        self.assertIn("# A note", out.getvalue())

    def test_a_date_that_is_not_one_is_refused(self) -> None:
        with redirect_stderr(io.StringIO()) as err:
            code = cli.main(["--db", self.db, "serve", "--today", "soon", "--no-browser"])
        self.assertEqual(code, 2)
        self.assertIn("2026-01-31", err.getvalue())

    def test_a_busy_port_moves_to_the_next_one(self) -> None:
        notes = NoteService(Store(self.db))
        first = cli.bind(notes, 0)
        self.addCleanup(first.server_close)
        taken = first.server_address[1]
        second = cli.bind(notes, taken)
        self.addCleanup(second.server_close)
        self.assertNotEqual(second.server_address[1], taken)


if __name__ == "__main__":
    unittest.main()
