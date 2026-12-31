# Privacy

## What is stored

Only notes you confirmed with "yes": the written lines and what was heard, in a
SQLite file (`voice_agent.db` by default) in the folder you started the app from.

Unsaved notes are held in memory. They go when you cancel them or the app stops.
After an hour of inactivity a note can no longer be added to or saved, and it is
removed from memory the next time the app is used.

## What leaves your computer

| Input | Where it goes |
| --- | --- |
| Typing | Nowhere. It goes only to the server on your own computer |
| Microphone in Chrome or Edge | The browser sends audio to its maker (Google or Microsoft) to turn it into text, under their terms |

The app itself makes no outside requests and has no analytics.

## Redaction

Numbers shaped like payment cards (13 to 19 digits) are replaced with
`[redacted]` before being written. US social security numbers are replaced only
when written with separators, `123-45-6789` or `123 45 6789`; nine digits run
together, `123456789`, are **not** replaced. **This is a safety net, not a
guarantee.** Passwords and other secrets are not detected. Do not dictate
sensitive numbers.

Words you take back with "scratch that" are removed from the note.

## Deleting your data

Stop the app and delete the database file named on the "Saved notes go to" line
it prints when it starts. That is `voice_agent.db` unless you chose another file
with `--db`. This removes every note saved in that file.

The file is not encrypted. Anyone who can read your files can read it.
