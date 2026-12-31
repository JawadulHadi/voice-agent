"""Sessions, storage and the HTTP server, over real sockets."""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

# Lets this file run by itself (the editor's run button) as well as in the suite.
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / part) for part in ("src", ".")]

from tests.support import TODAY  # noqa: E402
from voice_agent.web import service  # noqa: E402
from voice_agent.web.server import make_server  # noqa: E402
from voice_agent.web.service import Busy, NoteService, UnknownNote  # noqa: E402
from voice_agent.web.store import Store  # noqa: E402


class AppTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "t.db")
        self.notes = NoteService(self.store, today=TODAY)


class StoreTests(AppTest):
    def test_notes_come_back_oldest_first(self) -> None:
        for name in ("one", "two", "three"):
            self.store.save_note(name, name)
        self.assertEqual([n["markdown"] for n in self.store.notes()], ["one", "two", "three"])
        self.assertEqual([n["markdown"] for n in self.store.notes(2)], ["two", "three"])


class ServiceTests(AppTest):
    def test_a_failed_save_can_be_tried_again(self) -> None:
        note_id = self.notes.start()["note_id"]
        for text in ("Remind me to call Ali", "save"):
            self.notes.say(note_id, text)
        with mock.patch.object(self.store, "save_note", side_effect=sqlite3.OperationalError):
            reply = self.notes.say(note_id, "yes")
        self.assertFalse(reply["saved"] or reply["ended"])
        self.notes.say(note_id, "save")
        self.assertTrue(self.notes.say(note_id, "yes")["saved"])
        self.assertEqual(len(self.store.notes()), 1)

    def test_too_many_sessions_are_refused(self) -> None:
        with mock.patch.object(service, "MAX_SESSIONS", 1):
            self.notes.start()
            with self.assertRaises(Busy):
                self.notes.start()

    def test_an_idle_session_is_dropped(self) -> None:
        with mock.patch.object(service, "SESSION_TTL_S", -1):
            first = self.notes.start()["note_id"]
            self.notes.start()
        with self.assertRaises(UnknownNote):
            self.notes.say(first, "hello")


class ExpiryTests(AppTest):
    def test_an_expired_note_cannot_be_added_to_or_saved(self) -> None:
        note_id = self.notes.start()["note_id"]
        self.notes.say(note_id, "call Ali")
        self.notes.say(note_id, "save")
        with mock.patch.object(service, "SESSION_TTL_S", -1):
            with self.assertRaises(UnknownNote):
                self.notes.say(note_id, "yes")
        self.assertEqual(self.store.notes(), [])


class ServerTests(AppTest):
    def setUp(self) -> None:
        super().setUp()
        server = make_server(self.notes, 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_address[1]}"

    def request(self, path: str, body=None, headers=None) -> tuple[int, str, dict]:
        data = None if body is None else json.dumps(body).encode()
        headers = headers or ({"Content-Type": "application/json"} if data else {})
        request = urllib.request.Request(self.base + path, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.read().decode(), dict(response.headers)
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode(), dict(error.headers)

    def note(self, *said: str) -> tuple[str, dict]:
        status, body, _ = self.request("/api/notes", {})
        self.assertEqual(status, 201)
        reply = json.loads(body)
        note_id = reply["note_id"]
        for text in said:
            status, body, _ = self.request(f"/api/notes/{note_id}/say", {"text": text})
            self.assertEqual(status, 200)
            reply = json.loads(body)
        return note_id, reply

    def saved(self) -> list[dict]:
        return json.loads(self.request("/api/notes")[1])["notes"]

    def test_a_note_is_stored_only_after_yes(self) -> None:
        note_id, reply = self.note("Remind me to call Ali", "save")
        self.assertTrue(reply["confirming"])
        self.assertEqual(self.saved(), [])
        reply = json.loads(self.request(f"/api/notes/{note_id}/say", {"text": "yes"})[1])
        self.assertTrue(reply["saved"])
        self.assertIn("Call Ali", self.saved()[0]["markdown"])
        self.assertEqual(self.request(f"/api/notes/{note_id}/say", {"text": "hi"})[0], 410)

    def test_a_cancelled_note_leaves_nothing_behind(self) -> None:
        self.note("Remind me to call Ali", "cancel")
        self.assertEqual(self.saved(), [])

    def test_speech_too_long_is_not_cut_and_written(self) -> None:
        reply = self.note("call Ali " * 400)[1]
        self.assertEqual((reply["items"], reply["heard"]), ([], []))
        self.assertIn("too long", reply["text"])

    def test_the_page_and_its_files_are_served(self) -> None:
        for path, kind in (("/", "text/html"), ("/styles.css", "text/css"), ("/app.js", "text/javascript")):
            with self.subTest(path=path):
                status, body, headers = self.request(path)
                self.assertEqual(status, 200)
                self.assertTrue(body)
                self.assertTrue(headers["Content-Type"].startswith(kind))
                self.assertNotIn("unsafe-inline", headers["Content-Security-Policy"])

    def test_no_other_file_can_be_requested(self) -> None:
        for path in ("/server.py", "/../store.py", "/static/index.html", "/voice_agent.db"):
            with self.subTest(path=path):
                self.assertEqual(self.request(path)[0], 404)

    def test_other_host_names_are_refused(self) -> None:
        self.assertEqual(self.request("/api/notes", headers={"Host": "evil.example"})[0], 403)

    def test_form_posts_are_refused(self) -> None:
        headers = {"Content-Type": "text/plain"}
        self.assertEqual(self.request("/api/notes", {}, headers=headers)[0], 415)

    def test_bad_bodies_are_refused(self) -> None:
        for body in (["not an object"], {"text": "x" * 20000}):
            with self.subTest(body=str(body)[:30]):
                self.assertEqual(self.request("/api/notes", body)[0], 400)


if __name__ == "__main__":
    unittest.main()
