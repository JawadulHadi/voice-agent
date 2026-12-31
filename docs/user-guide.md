# User guide

Talk in ordinary sentences. Each thought becomes one line. You can say several in
one breath: *"Call Ali and buy milk and pay the rent"* gives three lines.

## Kinds of line

| Kind | Sounds like |
| --- | --- |
| task | "Remind me to…", "I need to…", "Email Omar…", "Pick up the kids" |
| meeting | "Meeting with…", "I have an appointment…", "Let's meet…" |
| shopping | "Buy…", "Order…", "Shopping list…" |
| payment | "Pay…", "I paid…", "Ahmed owes me…" |
| decision | "We decided…", "We agreed…", "Let's go with…" |
| question | "When is the deadline?" |
| note | Anything else, kept word for word |

## What it reads from a line

| Detail | Examples it understands |
| --- | --- |
| Date | today, tonight, tomorrow, day after tomorrow, yesterday, in 3 days, Friday, next Monday, last Friday, January 5th, January 5th 2028, the 5th |
| Time | at 3 pm, at 9.30, 4 pm, five thirty pm, 5 o'clock, noon, midnight, "at 3" (asks which half of the day) |
| People | Names with a capital letter after words like call, email, with, to; also mum, dad, boss, doctor, landlord |
| Money | $45, €20, £10, rs 500, 4500 rupees, $2 million, 3 lakh rupees, 5 dollars and 50 cents |
| Contact | Email addresses and phone numbers |
| Shopping items | "milk, eggs and bread" |

Currencies are written as USD, EUR, GBP or PKR.

## Doubts

A line with a doubt has a coloured border and says why, for example:

- *is 3:00 in the morning or the afternoon?* Answer "in the afternoon".
- *'next Friday' could also mean a week later*
- *no exact day for 'next week'*
- *more than one day is mentioned*, so the date is left empty
- *that date does not exist*
- *the time could not be read exactly*, for "half past nine" or "quarter to six",
  so say "9:30" or "5:45"
- *this sounds like a correction, so check the line before*

## Changing what was written

| Say | Effect |
| --- | --- |
| "no wait, 4 pm" / "make it Thursday" / "no, 6000 rupees" | Changes the last line's time, date or amount |
| "scratch that" | Removes the last line. You can go on: "scratch that, call Sara" |
| "delete that" / "remove the last one" / "undo" | Removes the last line |
| "start over" | Clears the whole note |

"sorry" and "actually" also start ordinary sentences, so they change a line only
when a new value follows on its own: "sorry, 4 pm", not "sorry, cancel Monday".

A correction changes only dates, times and amounts. To change a name or the
wording, say "scratch that" and say the line again.

## Saving

| Say | Effect |
| --- | --- |
| "read it back" | Reads the note, saves nothing |
| "save" / "that's all" / "done" | Reads the note and asks whether to save |
| "yes" | Saves it |
| "no" | Keeps it open so you can change it |
| "cancel" / "goodbye" | Closes the note without saving |

Only a short, plain yes saves: "yes", "okay", "yes please", "that's right", "go
ahead". Anything longer is treated as more to write down, so "Okay, also call Bob"
adds the call and keeps the note open.

## Copy and download

**Copy** puts the note on the clipboard, **Download** saves it as `note.md`. Both
work before and after saving. A note contains what was understood, then what was
heard.

## Limits

- One thing you say can be up to 2000 characters, 1000 when typed
- A note holds up to 200 things said
- An unsaved note expires after an hour without activity, and is lost when the app stops
- The page lists the 20 newest saved notes; `python run.py notes` prints them all
- Card numbers are replaced with `[redacted]`. US social security numbers are
  replaced only with separators (`123-45-6789`, `123 45 6789`), not as
  `123456789`. Do not dictate sensitive numbers
