"""Shared by the test files."""

from __future__ import annotations

import json
from pathlib import Path

from voice_agent.listening import NoteSession

TODAY = "2026-12-30"  # a Wednesday
SCENARIOS = Path(__file__).with_name("data") / "scenarios.jsonl"


def listen(*said: str) -> NoteSession:
    session = NoteSession(TODAY)
    for line in said:
        session.hear(line)
    return session


def scenarios() -> list[dict]:
    text = SCENARIOS.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line]
