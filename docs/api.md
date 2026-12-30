# HTTP API

The page talks to a local server. The same endpoints are described in
[openapi.yaml](openapi.yaml).

There is no login. The server listens on `127.0.0.1` only and rejects requests
whose `Host` is not `127.0.0.1` or `localhost`.

| Method and path | Does |
| --- | --- |
| `GET /` | The page (also `/styles.css`, `/app.js`) |
| `GET /api/notes` | The 20 newest saved notes, oldest first |
| `POST /api/notes` | Opens a session. Send `{}` |
| `POST /api/notes/{note_id}/say` | Takes one thing said: `{"text": "..."}` |

Every `POST` needs `Content-Type: application/json`.

## Example

```bash
curl -s -X POST http://localhost:8000/api/notes -H "Content-Type: application/json" -d "{}"
curl -s -X POST http://localhost:8000/api/notes/NOTE_ID/say \
  -H "Content-Type: application/json" -d "{\"text\": \"Remind me to call Ali\"}"
```

## Reply

Both `POST` calls return:

| Field | Meaning |
| --- | --- |
| `text` | What the agent says back |
| `confirming` | It is waiting for yes or no |
| `ended` | The session is closed |
| `saved` | The note was written to the database |
| `heard` | What was said, in order |
| `items` | The written lines ([fields](how-it-works.md#a-written-line)) |
| `markdown` | The note as text |

Opening a session also returns `note_id`.

## Errors

Errors are `{"error": "..."}`.

| Status | Why |
| --- | --- |
| 400 | Body is not a JSON object, or is over 16 KB |
| 403 | `Host` is not local |
| 404 | No such path |
| 410 | The session ended or expired |
| 415 | Not sent as JSON |
| 503 | 100 sessions are already open |

Text over 2000 characters is not an error: the reply says it was too long, and
nothing is written.
