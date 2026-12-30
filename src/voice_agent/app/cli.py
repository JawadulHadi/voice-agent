"""`python -m voice_agent <command>`."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import phone, web
from .service import CallService, NoteService, Roster
from .store import Store

DEFAULT_ROSTER = Path(__file__).resolve().parents[3] / "evals" / "golden" / "roster.json"


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="voice-agent", description="Voice agent: listen and write, or log hours.")
    parser.add_argument("--db", default="voice_agent.db", help="SQLite file (default: %(default)s)")
    parser.add_argument("--roster", type=Path, default=DEFAULT_ROSTER, help="employees and jobs JSON")
    commands = parser.add_subparsers(dest="command", required=True)

    demo = commands.add_parser("demo", help="talk to the agent in your browser")
    demo.add_argument("--port", type=int, default=8000)
    demo.add_argument("--today", help="pretend today is this date (YYYY-MM-DD)")

    line = commands.add_parser("phone", help="serve the Twilio voice webhook")
    line.add_argument("--port", type=int, default=8080)
    line.add_argument("--allow-unknown-callers", action="store_true")

    approve = commands.add_parser("approve", help="supervisor: approve overtime")
    approve.add_argument("employee_id")
    approve.add_argument("date")
    approve.add_argument("hours", type=float)

    commands.add_parser("sheet", help="print recorded hours and handoffs")
    commands.add_parser("notes", help="print saved notes")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        roster = Roster.load(args.roster)
    except (OSError, ValueError, KeyError) as exc:
        print(f"could not load the roster {args.roster}: {exc}", file=sys.stderr)
        return 2
    store = Store(args.db)

    if args.command == "approve":
        if args.employee_id not in {e.employee_id for e in roster.employees}:
            print(f"no employee {args.employee_id!r} in the roster", file=sys.stderr)
            return 2
        try:
            store.approve(args.employee_id, args.date, args.hours)
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 2
        print(f"approved {args.hours:g}h overtime for {args.employee_id} on {args.date}")
        return 0

    if args.command == "sheet":
        for e in store.entries():
            print(
                f"{e['work_date']}  {e['employee_id']}  {e['job_code']}  "
                f"{e['hours']:g}h  (overtime {e['overtime_hours']:g})"
            )
        for e in store.escalations():
            print(f"HANDOFF  {e['at']}  {e['reason']}  {e['employee_id']}")
        return 0

    if args.command == "notes":
        # A redirected Windows console cannot show every character people say.
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(errors="replace")
        for note in store.notes():
            print(note["markdown"])
        return 0

    if args.command == "demo":
        calls = CallService(store, roster, today=args.today)
        server = web.make_server(calls, NoteService(store, today=args.today), args.port)
        print(f"Voice Agent demo: http://localhost:{args.port}  (Ctrl+C to stop)")
    else:
        try:
            server = phone.make_server(
                CallService(store, roster),
                port=args.port,
                auth_token=os.environ.get("TWILIO_AUTH_TOKEN", ""),
                public_url=os.environ.get("PUBLIC_BASE_URL", ""),
                transfer_to=os.environ.get("ESCALATION_NUMBER") or None,
                allow_unknown_callers=args.allow_unknown_callers,
            )
        except ValueError as exc:
            print(f"{exc}: set TWILIO_AUTH_TOKEN and PUBLIC_BASE_URL", file=sys.stderr)
            return 2
        if not roster.phones and not args.allow_unknown_callers:
            print("warning: no phone numbers in the roster, so every caller is handed off")
        print(f"Voice Agent phone webhook on 127.0.0.1:{args.port}  (Ctrl+C to stop)")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
