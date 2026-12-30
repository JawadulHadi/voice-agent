# Security

## Reporting a problem

Please do not open a public issue. Use **Report a vulnerability** on the
repository's **Security** tab if it is shown; otherwise contact the repository
owner privately through their GitHub profile.

Say what you did, what happened and what the effect could be. Do not include
other people's data.

## Supported versions

Only the latest version on `main`.

## What the app assumes

It is a single-user tool for your own computer. There is **no login** and saved
notes are **not encrypted**.

| Threat | Protection |
| --- | --- |
| Another machine connecting | Listens on `127.0.0.1` only |
| A website reaching it through your browser | `Host` check, JSON-only requests, no cross-site permission |
| Script hidden in what was said | Shown as text only; strict content security policy |
| Reading other files | Only three fixed files are served |
| Oversized input | Request and utterance size limits, session limits |

Not protected against: other users or programs on the same computer.
