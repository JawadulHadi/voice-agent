"""Twilio voice webhook: the same conversation, over a phone number.

Serves only the two webhook paths, so it is safe to put behind a public tunnel.
Every request must carry a valid Twilio signature. Caller ID identifies the
worker; it can be spoofed, so treat it as a convenience and not as proof.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional
from urllib.parse import parse_qsl
from xml.sax.saxutils import escape

from ..conversation import Reply
from .service import Busy, CallService, UnknownCall

MAX_BODY = 65536


def signature(auth_token: str, url: str, params: list[tuple[str, str]]) -> str:
    """Twilio's scheme: HMAC-SHA1 over the URL followed by the sorted form fields."""
    data = url + "".join(key + value for key, value in sorted(params))
    digest = hmac.new(auth_token.encode(), data.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def twiml(reply: Reply, transfer_to: Optional[str] = None) -> str:
    say = f"<Say>{escape(reply.text)}</Say>"
    if not reply.ended:
        body = (
            '<Gather input="speech" action="/gather" method="POST" '
            f'speechTimeout="auto" actionOnEmptyResult="true">{say}</Gather>'
        )
    else:
        dial = f"<Dial>{escape(transfer_to)}</Dial>" if reply.escalated and transfer_to else ""
        body = f"{say}{dial}<Hangup/>"
    return f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>'


def make_server(
    service: CallService,
    *,
    port: int,
    auth_token: str,
    public_url: str,
    transfer_to: Optional[str] = None,
    allow_unknown_callers: bool = False,
) -> ThreadingHTTPServer:
    if not auth_token or not public_url.startswith("https://"):
        raise ValueError("an auth token and an https public URL are required")
    base = public_url.rstrip("/")

    def answer(path: str, form: dict[str, str]) -> Reply:
        call_id = form.get("CallSid", "")
        if path == "/voice":
            employee_id = service.roster.phones.get(form.get("From", ""))
            if employee_id is None and not allow_unknown_callers:
                service.store.add_escalation("unknown_number")
                return Reply(
                    "I don't recognise this number. A supervisor will follow up.",
                    ended=True,
                    escalated=True,
                )
            return service.start(
                "phone", call_id=call_id, verified_employee_id=employee_id
            )[1]
        return service.say(call_id, form.get("SpeechResult", ""))

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            if self.path not in ("/voice", "/gather"):
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            try:
                length = int(self.headers.get("Content-Length", 0))
            except ValueError:
                length = -1
            if not 0 <= length <= MAX_BODY:
                self.send_error(HTTPStatus.BAD_REQUEST)
                return
            params = parse_qsl(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)
            expected = signature(auth_token, base + self.path, params)
            given = self.headers.get("X-Twilio-Signature", "")
            if not hmac.compare_digest(expected.encode(), given.encode("utf-8", "replace")):
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            try:
                reply = answer(self.path, dict(params))
            except (Busy, UnknownCall):
                reply = Reply("Sorry, please call back.", ended=True)
            body = twiml(reply, transfer_to).encode()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/xml; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
