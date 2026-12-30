"""The browser demo. Local only: it has no login and shows the whole sheet."""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .service import Busy, CallService, NoteService, UnknownCall

PAGE = Path(__file__).with_name("index.html")
MAX_BODY = 16384  # room for MAX_NOTE_CHARS of any alphabet
_SAY_RE = re.compile(r"^/api/(calls|notes)/([\w-]{1,64})/say$")


def make_server(service: CallService, notes: NoteService, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if not self._local():
                return
            if self.path == "/":
                self._send(HTTPStatus.OK, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/sheet":
                self._json(HTTPStatus.OK, self._sheet())
            elif self.path == "/api/notes":
                self._json(HTTPStatus.OK, {"notes": notes.store.notes()[-20:]})
            else:
                self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self) -> None:
            if not self._local():
                return
            # Requiring JSON forces a preflight on cross-site requests, which we never allow.
            if self.headers.get_content_type() != "application/json":
                self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "send JSON"})
                return
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 <= length <= MAX_BODY:
                    raise ValueError
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                self._json(HTTPStatus.BAD_REQUEST, {"error": "bad request body"})
                return

            try:
                if self.path == "/api/calls":
                    call_id, reply = service.start("web")
                    self._json(HTTPStatus.CREATED, {"call_id": call_id, **asdict(reply)})
                    return
                if self.path == "/api/notes":
                    self._json(HTTPStatus.CREATED, notes.start())
                    return
                match = _SAY_RE.match(self.path)
                if not match or not isinstance(body.get("text"), str):
                    self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                    return
                kind, session_id = match.groups()
                if kind == "notes":
                    self._json(HTTPStatus.OK, notes.say(session_id, body["text"]))
                else:
                    self._json(HTTPStatus.OK, asdict(service.say(session_id, body["text"])))
            except UnknownCall:
                self._json(HTTPStatus.GONE, {"error": "that session has ended"})
            except Busy:
                self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "busy, try again shortly"})

        def _sheet(self) -> dict:
            names = {e.employee_id: e.full_name for e in service.roster.employees}
            jobs = {j.job_code: j.name for j in service.roster.jobs}
            return {
                "today": service.today,
                "entries": [
                    {**e, "employee": names.get(e["employee_id"]), "job": jobs.get(e["job_code"])}
                    for e in service.store.entries()
                ],
                "escalations": [
                    {**e, "employee": names.get(e["employee_id"], "")}
                    for e in service.store.escalations()
                ],
            }

        def _local(self) -> bool:
            """Reject other host names, which is how DNS rebinding arrives."""
            port_now = self.server.server_address[1]
            if self.headers.get("Host") in (f"127.0.0.1:{port_now}", f"localhost:{port_now}"):
                return True
            self._json(HTTPStatus.FORBIDDEN, {"error": "local requests only"})
            return False

        def _json(self, status: HTTPStatus, payload: dict) -> None:
            self._send(status, json.dumps(payload).encode(), "application/json")

        def _send(self, status: HTTPStatus, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                "connect-src 'self'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:
            pass  # request lines carry call IDs; keep them out of the console

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
