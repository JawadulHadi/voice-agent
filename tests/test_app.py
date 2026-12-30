"""Storage, the browser API and the phone webhook, over real sockets."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlencode

import evals  # noqa: F401  (puts src/ on sys.path)

from evals.loaders import GOLDEN_DIR
from voice_agent.app import phone, web
from voice_agent.app.service import CallService, NoteService, Roster
from voice_agent.app.store import SqliteBackend, Store

TODAY = "2026-11-14"


class AppTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "t.db")
        self.roster = Roster.load(GOLDEN_DIR / "roster.json")
        self.service = CallService(self.store, self.roster, today=TODAY)

    def call(self, *turns: str) -> str:
        call_id, reply = self.service.start("test")
        for turn in turns:
            reply = self.service.say(call_id, turn)
        return reply.text

    def serve(self, server) -> str:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}"


class StoreTests(AppTest):
    def test_duplicates_are_caught_on_a_later_call(self) -> None:
        self.call("Carlos Mendez", "8 hours yesterday warehouse", "yes")
        text = self.call("Carlos Mendez", "8 hours yesterday warehouse")
        self.assertIn("already on your timesheet", text)
        self.assertEqual(len(self.store.entries()), 1)

    def test_daily_limit_spans_calls(self) -> None:
        self.call("Carlos Mendez", "8 hours yesterday warehouse", "yes")
        self.call("Carlos Mendez", "3 hours yesterday driving")
        self.assertEqual(len(self.store.entries()), 1)
        self.assertEqual(self.store.escalations()[0]["reason"], "overtime_not_approved")

    def test_supervisor_approval_unlocks_overtime(self) -> None:
        self.store.approve("emp_005", "2026-11-13", 2)
        self.call("Carlos Mendez", "10 hours yesterday warehouse", "yes")
        self.assertEqual(self.store.entries()[0]["overtime_hours"], 2)

    def test_two_calls_cannot_both_pass_the_limit(self) -> None:
        backends = [
            SqliteBackend(self.store, self.roster.employees, self.roster.jobs, TODAY)
            for _ in range(8)
        ]
        jobs = ["J100", "J300", "J400", "J500"] * 2
        threads = [
            threading.Thread(
                target=b.submit_batch,
                args=([{"employee_id": "emp_001", "work_date": "2026-11-13", "hours": 8, "job_code": j}],),
            )
            for b, j in zip(backends, jobs)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sum(e["hours"] for e in self.store.entries()), 8)

    def test_card_numbers_are_not_stored(self) -> None:
        call_id, _ = self.service.start("test")
        self.service.say(call_id, "my card is 4111 1111 1111 1111")
        saved = json.dumps(self.store.transcript(call_id))
        self.assertNotIn("4111", saved)
        self.assertIn("[redacted]", saved)

    def test_bad_approval_is_refused(self) -> None:
        for date_text, hours in (("tomorrow", 1), ("2026-11-13", 0), ("2026-11-13", 40)):
            with self.subTest(date=date_text, hours=hours), self.assertRaises(ValueError):
                self.store.approve("emp_001", date_text, hours)


class WebTests(AppTest):
    def setUp(self) -> None:
        super().setUp()
        notes = NoteService(self.store, today=TODAY)
        self.base = self.serve(web.make_server(self.service, notes, 0))

    def request(self, path: str, body=None, headers=None) -> tuple[int, str]:
        data = None if body is None else json.dumps(body).encode()
        headers = headers or ({"Content-Type": "application/json"} if data else {})
        request = urllib.request.Request(self.base + path, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()

    def test_a_whole_call_over_http(self) -> None:
        status, body = self.request("/api/calls", {})
        self.assertEqual(status, 201)
        call_id = json.loads(body)["call_id"]
        for text in ("Carlos Mendez", "8 hours yesterday warehouse", "yes", "bye"):
            status, body = self.request(f"/api/calls/{call_id}/say", {"text": text})
            self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ended"])
        sheet = json.loads(self.request("/api/sheet")[1])
        self.assertEqual(sheet["entries"][0]["employee"], "Carlos Mendez")
        self.assertEqual(self.request(f"/api/calls/{call_id}/say", {"text": "hi"})[0], 410)

    def note(self, *said: str) -> tuple[str, dict]:
        status, body = self.request("/api/notes", {})
        self.assertEqual(status, 201)
        reply = json.loads(body)
        note_id = reply["note_id"]
        for text in said:
            status, body = self.request(f"/api/notes/{note_id}/say", {"text": text})
            self.assertEqual(status, 200)
            reply = json.loads(body)
        return note_id, reply

    def saved_notes(self) -> list[dict]:
        return json.loads(self.request("/api/notes")[1])["notes"]

    def test_a_note_is_stored_only_after_yes(self) -> None:
        note_id, reply = self.note("Remind me to call Ali", "save")
        self.assertTrue(reply["confirming"])
        self.assertEqual(self.saved_notes(), [])
        reply = json.loads(self.request(f"/api/notes/{note_id}/say", {"text": "yes"})[1])
        self.assertTrue(reply["saved"])
        self.assertIn("Call Ali", self.saved_notes()[0]["markdown"])
        self.assertEqual(self.request(f"/api/notes/{note_id}/say", {"text": "hi"})[0], 410)

    def test_a_cancelled_note_leaves_nothing_behind(self) -> None:
        self.note("Remind me to call Ali", "cancel")
        self.assertEqual(self.saved_notes(), [])
        self.assertEqual(self.store.entries(), [])

    def test_speech_too_long_is_not_cut_and_written(self) -> None:
        reply = self.note("call Ali " * 400)[1]
        self.assertEqual((reply["items"], reply["heard"]), ([], []))
        self.assertIn("too long", reply["text"])

    def test_listening_never_writes_to_the_timesheet(self) -> None:
        self.note("Carlos Mendez worked 8 hours yesterday warehouse", "save", "yes")
        self.assertEqual(self.store.entries(), [])

    def test_page_is_served(self) -> None:
        status, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("Voice Agent", body)

    def test_other_host_names_are_refused(self) -> None:
        self.assertEqual(self.request("/api/sheet", headers={"Host": "evil.example"})[0], 403)

    def test_form_posts_are_refused(self) -> None:
        headers = {"Content-Type": "text/plain"}
        self.assertEqual(self.request("/api/calls", {}, headers=headers)[0], 415)


class PhoneTests(AppTest):
    TOKEN = "test-token"
    PUBLIC = "https://example.test"

    def setUp(self) -> None:
        super().setUp()
        self.roster.phones["+15550000005"] = "emp_005"
        self.base = self.serve(
            phone.make_server(
                self.service, port=0, auth_token=self.TOKEN, public_url=self.PUBLIC,
                transfer_to="+15559999999",
            )
        )

    def post(self, path: str, form: dict, *, signed: bool = True) -> tuple[int, str]:
        sig = phone.signature(self.TOKEN, self.PUBLIC + path, list(form.items())) if signed else "wrong"
        request = urllib.request.Request(
            self.base + path, data=urlencode(form).encode(), headers={"X-Twilio-Signature": sig}
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, ""

    def test_known_number_logs_hours(self) -> None:
        start = {"CallSid": "CA1", "From": "+15550000005"}
        self.assertIn("<Gather", self.post("/voice", start)[1])
        for said in ("8 hours yesterday warehouse", "yes"):
            self.post("/gather", {"CallSid": "CA1", "SpeechResult": said})
        self.assertEqual(self.store.entries()[0]["employee_id"], "emp_005")

    def test_unsigned_request_is_refused(self) -> None:
        status, _ = self.post("/voice", {"CallSid": "CA2", "From": "+15550000005"}, signed=False)
        self.assertEqual(status, 403)

    def test_unknown_number_is_handed_off(self) -> None:
        body = self.post("/voice", {"CallSid": "CA3", "From": "+15551234567"})[1]
        self.assertIn("<Dial>+15559999999</Dial>", body)
        self.assertEqual(self.store.escalations()[0]["reason"], "unknown_number")

    def test_insecure_settings_are_refused(self) -> None:
        for token, url in (("", self.PUBLIC), (self.TOKEN, "http://example.test")):
            with self.subTest(url=url), self.assertRaises(ValueError):
                phone.make_server(self.service, port=0, auth_token=token, public_url=url)


if __name__ == "__main__":
    unittest.main()
