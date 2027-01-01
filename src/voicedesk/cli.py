"""The command line: start the app, or print saved notes."""

from __future__ import annotations

import argparse
import sqlite3
import sys
import webbrowser
from datetime import date
from pathlib import Path

from . import __version__
from .web.server import make_server
from .web.service import NoteService
from .web.store import Store

DEFAULT_PORT = 8000
PORTS_TO_TRY = 10


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="voicedesk-ai", description="Listens, then writes down what it understood."
    )
    parser.add_argument("--version", action="version", version=f"voicedesk-ai {__version__}")
    parser.add_argument("--db", default="voicedesk.db", help="SQLite file (default: %(default)s)")
    commands = parser.add_subparsers(dest="command")

    serve = commands.add_parser("serve", help="start the app and open the browser (the default)")
    serve.add_argument("--port", type=int, default=DEFAULT_PORT)
    serve.add_argument("--today", help="pretend today is this date (YYYY-MM-DD)")
    serve.add_argument("--no-browser", action="store_true", help="do not open the browser")

    commands.add_parser("notes", help="print saved notes")
    args = parser.parse_args(argv)
    if args.command is None:  # no command means serve, with its defaults
        args = parser.parse_args([*(argv if argv is not None else sys.argv[1:]), "serve"])
    return args


def bind(notes: NoteService, port: int):
    """Take `port`, or the next free one after it."""
    error: OSError | None = None
    for candidate in range(port, port + PORTS_TO_TRY if port else 1):
        try:
            return make_server(notes, candidate)
        except OSError as exc:
            error = exc
    assert error is not None
    raise error


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        store = Store(args.db)
    except sqlite3.Error as exc:
        print(f"could not open the database {args.db}: {exc}", file=sys.stderr)
        return 2

    if args.command == "notes":
        # A redirected Windows console cannot show every character people say.
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(errors="replace")
        for note in store.notes():
            print(note["markdown"])
        return 0

    if args.today:
        try:
            date.fromisoformat(args.today)
        except ValueError:
            print(f"--today must be a date like 2026-01-31, not {args.today!r}", file=sys.stderr)
            return 2

    try:
        server = bind(NoteService(store, today=args.today), args.port)
    except (OSError, OverflowError) as exc:
        print(f"could not start on port {args.port}: {exc}", file=sys.stderr)
        return 2

    url = f"http://localhost:{server.server_address[1]}"
    print(f"VoiceDesk AI is running at {url}")
    print(f"Saved notes go to {Path(args.db).resolve()}")
    print("Press Ctrl+C to stop.", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
