# How it works

## Workflow

```mermaid
flowchart LR
  A[Speech or typing] --> B{A command?}
  B -- save --> C[Read back] --> D{Yes?}
  D -- yes --> E[(SQLite)]
  D -- no --> F[Note stays open]
  B -- correction or removal --> G[Change the last line] --> F
  B -- no --> H[Split into thoughts] --> I[Write one line each] --> F
```

The browser turns speech into text. The server receives text only and never
handles audio.

## Code

```text
src/voice_agent/
  listening/
    session.py    commands, corrections, removals, read-back, saving rules
    segments.py   where one thought ends and the next begins
    lines.py      kind of line, and the written line itself
    when.py       dates and times
    details.py    people, money, contacts, shopping items
    words.py      number words, calendar words, redaction
    consent.py    what counts as "yes"
  web/
    server.py     HTTP, request checks, security headers
    service.py    open sessions, limits, saving
    store.py      SQLite
    static/       the page, its style and its script
  cli.py          command line
```

`listening/` has no knowledge of the web or the database, so it can be tested and
reused on its own:

```python
from voice_agent.listening import NoteSession

session = NoteSession("2026-01-31")
session.hear("Remind me to call Ali tomorrow")
print(session.markdown())
```

(Run it with `src` on the Python path, or after `pip install -e .`.)

## A written line

| Field | Meaning |
| --- | --- |
| `kind` | task, meeting, shopping, payment, decision, question or note |
| `text` | The speaker's wording, with openers like "remind me to" removed |
| `quote`, `utterance`, `start`, `end` | The exact words and where they are |
| `also` | Later words that changed the line, located the same way |
| `date`, `time`, `amount`, `people`, `contact`, `shopping` | Details read from the words |
| `unsure` | Doubts to show and ask about |
| `changes` | What a correction changed |

Positions count characters as Python does (code points). The page slices text the
same way, so highlighting stays correct after emoji.

## Design decisions

- **Rules, not a model.** Free, offline, repeatable, and it cannot write a
  sentence that was not said. The cost is limited understanding.
- **Blank beats wrong.** When a value cannot be read with certainty it is left
  out or marked. A missing detail is visible; a wrong one is trusted.
- **Saving is separate from understanding.** Only a read-back followed by a clear
  yes reaches the database.
- **Unsaved work stays in memory.** Nothing is written for an abandoned note.
- **Taken back means gone.** Removed words are replaced with `[taken back]` before
  anything can be saved.
- **No dependencies.** A fresh clone runs.
