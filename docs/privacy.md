# Privacy

## What is stored

Only notes you confirmed with "yes": the written lines and what was heard, in a
SQLite file (`voice_agent.db` by default) in the folder you started the app from.

Unsaved notes are held in memory and disappear when cancelled, after an hour of
inactivity, or when the app stops.

## What leaves your computer

| Input | Where it goes |
| --- | --- |
| Typing | Nowhere. It goes only to the server on your own computer |
| Microphone in Chrome or Edge | The browser sends audio to its maker (Google or Microsoft) to turn it into text, under their terms |

The app itself makes no outside requests and has no analytics.

## Redaction

Numbers shaped like payment cards (13 to 19 digits) and US social security
numbers are replaced with `[redacted]` before being written. **This is a safety
net, not a guarantee.** Passwords and other secrets are not detected, so do not
dictate them.

Words you take back with "scratch that" are removed from the note.

## Deleting your data

Stop the app and delete `voice_agent.db`. This removes every saved note.

The file is not encrypted. Anyone who can read your files can read it.
