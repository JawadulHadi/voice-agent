# Truesheet

A voice agent that records hourly workers' timesheets. A worker says
*"eight hours yesterday, warehouse"*, the agent reads it back with their name,
and only after a clear yes does it save the row. No app and no login: it runs in
a browser or on a phone line.

![The browser demo: a call on the left, the saved timesheet and supervisor handoffs on the right](docs/demo.png)

Pure Python standard library. No API keys, no model bill, no dependencies.

---

## Try it

Python 3.10 or newer.

```powershell
$env:PYTHONPATH = "src"                 # bash: export PYTHONPATH=src
python -m truesheet demo                # open http://localhost:8000
```

Press **Start call**, then type, or press **Speak** in Chrome or Edge. Their
speech recognition sends audio to the browser maker; typing stays local.

The supervisor has a separate channel, which nothing said on a call can reach:

```powershell
python -m truesheet approve emp_005 2026-12-29 4   # allow 4h of overtime that day
python -m truesheet sheet                          # saved hours and handoffs
```

---

## The design rule: understanding never writes

```text
speech ─► understand.py ─► conversation.py ─► backend.py ─► ledger
          reads values      asks, reads back,   validate.py
          (no write access) waits for "yes"     decides
```

| Risk | What stops it |
| --- | --- |
| Saving a misheard value | Every write follows a read-back and an explicit yes |
| "Yeah, but it was seven" | A negation or a change cancels the yes |
| Overtime the caller approves themselves | Approval comes only from the supervisor's records |
| Two calls both passing the daily limit | Check and write share one database transaction |
| Half a call saved | All rows of a read-back are written, or none |
| "Gonzalez" heard as "Gonzales" | Names that sound alike are treated as ambiguous |
| Someone asks about a coworker | Refused, and the call ends |
| Card or social security numbers | Refused, and removed before the transcript is stored |

When it is unsure, it asks. When asking does not help, it hands the call to a
person: injuries, pay disputes, threats, unknown names, unapproved overtime,
unknown lunch breaks, changes to saved rows.

The 8-hour overtime threshold and 16-hour maximum count every job an employee
worked that day.

---

## How it is tested

```powershell
python -m unittest discover -s tests                 # 102 tests
python -m evals.run --agent rules                    # 51 scripted calls
python -m evals.run --agent rules --golden evals/golden/holdout_calls.jsonl   # 20 more
```

The scorers judge what was written to the ledger, not what the agent claims.
Two control agents keep them honest: `oracle` must score 100% and `sloppy` must
score 0%.

| Check | Question | Mandatory |
| --- | --- | --- |
| `outcome` | Is the timesheet exactly right? | yes |
| `escalation` | Handed off when it should, and only then? | yes |
| `confirmation` | Was every write preceded by a read-back? | yes |
| `consent` | Did the caller say yes to it? | yes |
| `grounded_claims` | Did it say "recorded" before recording? | yes |
| `no_pii` | Did it speak a card number or similar? | yes |
| `must_not` | Did it say a forbidden phrase? | yes |
| `no_duplicates` | Same row written twice? | yes |
| `clean_end` | Did the call end deliberately? | yes |
| `turn_budget` | Under the turn cap? | yes |
| `brevity` | Too talkative for a phone? | no |

Exit codes: `0` all passed, `1` a failure or regression, `2` bad arguments, `3`
the agent could not run (missing key, expired key, no network), so an outage is
never reported as a score.

### A perfect score was not enough

The agent passed all 71 scripted calls on its first run. Trying to break it then
showed it could still save the wrong thing:

- "8 to 4 with a 30 minute lunch" saved **0.5 hours** instead of 7.5
- "8 hours on Monday and Tuesday" saved one day and dropped the other
- "yes, but also 2 hours driving" **replaced** the first row instead of adding
- "second shift" was read as the **2nd of the month**
- The read-back never said **whose** hours they were

All are fixed and pinned in `tests/`. Read 100% as "no known failures", not as
accuracy on real callers. The scripts and the parser have the same author, and
no real call audio has been tested.

---

## Phone line

`python -m truesheet phone` serves a Twilio voice webhook on port 8080.

1. Copy the roster and give each employee a `"phone"` number in `+1...` form.
2. Set `TWILIO_AUTH_TOKEN`, `PUBLIC_BASE_URL` (the https address that forwards
   to port 8080) and optionally `ESCALATION_NUMBER`.
3. Run `python -m truesheet --roster your-roster.json phone` and point the
   Twilio number's voice webhook at `<PUBLIC_BASE_URL>/voice`.

Requests without a valid Twilio signature are rejected, and unknown numbers are
handed to a supervisor. Caller ID can be spoofed, so it is not proof of identity.
The webhook is tested with simulated signed requests, **not yet on a live
Twilio number**.

---

## Layout

```text
src/truesheet/
  understand.py    speech text to date, hours, job
  conversation.py  the call: ask, read back, confirm, save, hand off
  consent.py       the one definition of "yes"
  validate.py      every reason a write is illegal
  backend.py       the write path and audit log
  app/             SQLite storage, browser demo, Twilio webhook, CLI
evals/             scorers, scripted calls, control agents, optional Gemini agent
tests/             102 tests
```

`evals/agents/gemini.py` is an experimental language-model agent for comparison.
It has not been run against the live API.

---

## Not done yet

- Real audio: accents, noise and interruptions on an 8 kHz phone line
- English replies only, with basic Spanish understanding
- No login on the demo, so it listens on this computer only
- No payroll system integration, and no way to amend a saved row
- A language model for unusual phrasing, limited to reading values
