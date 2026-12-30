# Voice Agent

It listens, writes down what it understood, and **shows you the words each line
came from**. Anything unclear is marked and asked about, not guessed.

![What was heard on the left, with the words behind each line highlighted; what was understood on the right](docs/demo.png)

Pure Python standard library. No API keys, no model bill, no dependencies.

---

## Try it

Python 3.10 or newer.

```powershell
$env:PYTHONPATH = "src"                 # bash: export PYTHONPATH=src
python -m voice_agent demo              # open http://localhost:8000
```

Press **Start listening** in Chrome or Edge and talk, or type. Their speech
recognition sends audio to the browser maker; typing stays on your computer.

```powershell
python -m voice_agent notes             # print the notes you saved
```

---

## Listen and write

| You say | It writes |
| --- | --- |
| "Remind me to call Ali tomorrow at 3" | a task, with the date and person, and asks: morning or afternoon? |
| "Meeting with Sara on Friday at 2 pm, no wait, 4 pm" | one meeting at 16:00, showing that it changed from 14:00 |
| "Buy milk, eggs and bread and pay the bill, 4500 rupees" | a shopping list and a payment |
| "We decided to launch next week" | a decision, marked: no exact day |
| "Scratch that" | removes the last line, and the words are not kept |
| "Save" | reads everything back, and saves only after "yes" |

Kinds of line: task, meeting, shopping, payment, decision, question and note.
Speech that fits none of them is kept word for word as a note.

Three rules make it different from a transcript or a summary:

1. **Every line carries its evidence**, including the later words that changed it.
2. **Doubt is shown**: morning or afternoon, "next Friday", two days in one line.
3. **Nothing is stored until you say yes.** An unfinished note stays in memory.

It works from plain rules, so it knows only the phrasings it was taught. Names
need a capital letter ("call Ali", not "call ali"), English only, and it does not
grasp meaning the way a language model would. That trade buys a tool that is
free, private, predictable and never invents a sentence you did not say.

---

## Log hours

The second tab applies the same idea where a wrong line costs money: hourly
workers record timesheets by talking, in a browser or on a phone line.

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

The supervisor has a separate channel, which nothing said on a call can reach:

```powershell
python -m voice_agent approve emp_005 2026-12-29 4   # allow 4h of overtime that day
python -m voice_agent sheet                          # saved hours and handoffs
```

The 8-hour overtime threshold and 16-hour maximum count every job an employee
worked that day.

---

## How it is tested

```powershell
python -m unittest discover -s tests                 # 133 tests
python -m evals.run --agent rules                    # 51 scripted calls
python -m evals.run --agent rules --golden evals/golden/holdout_calls.jsonl   # 20 more
```

Listening has 10 written scenarios in `evals/golden/note_scenarios.jsonl`, plus
a test for each misreading found by trying to break it.

For timesheets, the scorers judge what was written to the ledger, not what the
agent claims. Two control agents keep them honest: `oracle` must score 100% and
`sloppy` must score 0%.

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

Both parts passed their own scripts early on. Trying to break them then showed
they could still write the wrong thing:

- "8 to 4 with a 30 minute lunch" saved **0.5 hours** instead of 7.5
- "yes, but also 2 hours driving" **replaced** the first row instead of adding
- "Pick up the kids" became a **shopping** item
- "Ahmed owes me 3,500 rs" **lost the amount**
- "Scratch that, call Sara" removed a line and **dropped** "call Sara"

All are fixed and pinned in `tests/`. Read a passing run as "no known failures",
not as accuracy on real speech. The scripts and the rules have the same author,
and no real audio has been tested.

---

## Phone line

`python -m voice_agent phone` serves a Twilio voice webhook for timesheets on
port 8080.

1. Copy the roster and give each employee a `"phone"` number in `+1...` form.
2. Set `TWILIO_AUTH_TOKEN`, `PUBLIC_BASE_URL` (the https address that forwards
   to port 8080) and optionally `ESCALATION_NUMBER`.
3. Run `python -m voice_agent --roster your-roster.json phone` and point the
   Twilio number's voice webhook at `<PUBLIC_BASE_URL>/voice`.

Requests without a valid Twilio signature are rejected, and unknown numbers are
handed to a supervisor. Caller ID can be spoofed, so it is not proof of identity.
The webhook is tested with simulated signed requests, **not yet on a live
Twilio number**.

---

## Layout

```text
src/voice_agent/
  notes.py         listening: what gets written, and the evidence for it
  understand.py    speech text to date, hours, job
  conversation.py  the call: ask, read back, confirm, save, hand off
  consent.py       the one definition of "yes"
  validate.py      every reason a timesheet write is illegal
  backend.py       the timesheet write path and audit log
  app/             SQLite storage, browser demo, Twilio webhook, CLI
evals/             scorers, scripted calls, control agents, optional Gemini agent
tests/             133 tests
```

`evals/agents/gemini.py` is an experimental language-model agent for comparison.
It has not been run against the live API.

---

## Not done yet

- Real audio: accents, noise and interruptions
- A language model for open-ended understanding
- Names without capitals, and languages other than English
- No login on the demo, so it listens on this computer only
- Editing a saved note or a saved timesheet row
- Payroll system integration
