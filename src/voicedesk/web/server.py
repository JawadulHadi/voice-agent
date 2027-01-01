"""The HTTP server. Local only: it has no login and shows every saved note."""

from __future__ import annotations

import json
import re
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .service import Busy, NoteService, UnknownNote

STATIC = Path(__file__).with_name("static")
# Only these files can be requested; a path is never built from the request.
PAGES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
MAX_BODY = 16384  # room for MAX_UTTERANCE_CHARS of any alphabet
MAX_LISTED_NOTES = 20
MAX_DRAIN = 1_048_576  # read and discard up to this much of a refused body
_SAY_RE = re.compile(r"^/api/notes/([\w-]{1,64})/say$")
_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


class _Server(ThreadingHTTPServer):
    # On Windows, address reuse lets a second server take a port that is already
    # in use, and requests then reach the wrong one.
    allow_reuse_address = sys.platform != "win32"
    daemon_threads = True


def make_server(notes: NoteService, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        timeout = 10  # a body that is promised but never sent must not hold a thread

        def do_GET(self) -> None:
            if not self._local():
                return
            if self.path in PAGES:
                name, content_type = PAGES[self.path]
                self._send(HTTPStatus.OK, (STATIC / name).read_bytes(), content_type)
            elif self.path == "/api/notes":
                self._json(HTTPStatus.OK, {"notes": notes.store.notes(MAX_LISTED_NOTES)})
            else:
                self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self) -> None:
            # Read the body before refusing anything: closing with unread data makes
            # Windows drop the connection, and the refusal never arrives.
            try:
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(max(0, min(length, MAX_DRAIN)))
            except ValueError:
                length, raw = -1, b""
            if not self._local():
                return
            # Requiring JSON forces a preflight on cross-site requests, which we never allow.
            if self.headers.get_content_type() != "application/json":
                self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "send JSON"})
                return
            try:
                if not 0 <= length <= MAX_BODY:
                    raise ValueError
                body = json.loads(raw or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                self._json(HTTPStatus.BAD_REQUEST, {"error": "bad request body"})
                return

            try:
                if self.path == "/api/notes":
                    self._json(HTTPStatus.CREATED, notes.start())
                    return
                match = _SAY_RE.match(self.path)
                if not match or not isinstance(body.get("text"), str):
                    self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
                    return
                self._json(HTTPStatus.OK, notes.say(match.group(1), body["text"]))
            except UnknownNote:
                self._json(HTTPStatus.GONE, {"error": "that note has ended"})
            except Busy:
                self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "busy, try again shortly"})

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
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", _CSP)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:
            pass  # request lines carry note IDs; keep them out of the console

    return _Server(("127.0.0.1", port), Handler)
