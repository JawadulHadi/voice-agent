# Voice Agent

**Say what is on your mind. It writes down what it understood, and shows you the
words each line came from.**

Tasks, meetings, shopping lists, payments and decisions, taken from ordinary
speech. Anything unclear is marked and asked about, not guessed.

![What was heard on the left with the words behind each line highlighted, what was understood on the right](docs/images/demo.png)

Runs on your computer. Python standard library only: no API key, no account, no
monthly bill.

## Run it

You need [Python 3.10 or newer](https://www.python.org/downloads/). For the
microphone, use Chrome or Edge.

| You are on | Do this |
| --- | --- |
| Windows, no terminal | Double-click **`start.bat`** |
| Any system, terminal | `python run.py` (on macOS or Linux: `python3 run.py`) |
| VS Code | Press **F5** |

The app opens in your browser at <http://localhost:8000>. Nothing needs to be
installed or configured. Press `Ctrl+C` in the terminal to stop it.

Stuck? See [Getting started](docs/getting-started.md#troubleshooting).

## Your first note

1. Press **Start listening** and allow the microphone, or type in the box.
2. Say: *"Remind me to call Ali tomorrow at 3."*
3. It asks whether you mean morning or afternoon. Say: *"In the afternoon."*
4. Say: *"Meeting with Sara on Friday at 2 pm, no wait, 4 pm."*
5. Say: *"Save."* It reads everything back.
6. Say: *"Yes."* The note appears under **Saved notes**.

## What it does

| You say | It writes |
| --- | --- |
| "Remind me to call Ali tomorrow at 3" | A task with a date and a person, and asks: morning or afternoon? |
| "Meeting with Sara on Friday at 2 pm, no wait, 4 pm" | One meeting at 16:00, showing it changed from 14:00 |
| "Buy milk, eggs and bread and pay the bill, 4500 rupees" | A shopping list and a payment |
| "We decided to launch next week" | A decision, marked: no exact day |
| "Scratch that" | Removes the last line; the words are not kept |
| "Save" | Reads everything back, and saves only after "yes" |

Three rules make it different from a transcript or a summary:

1. **Every line carries its evidence**, including later words that changed it.
2. **Doubt is shown**, not hidden.
3. **Nothing is saved until you say yes.**

The full list of phrasings and commands is in the [user guide](docs/user-guide.md).

## How it works

```text
speech ─► browser ─► split into thoughts ─► one line each, with quote and doubts
                                                   │
                     "save" ─► read back ─► "yes" ─┘─► SQLite file on your computer
```

It uses written rules, not a language model. That makes it free, private,
predictable and unable to invent a sentence you did not say. It also means it
only understands the phrasings it was taught. See
[How it works](docs/how-it-works.md).

## Privacy

- Notes are stored in `voice_agent.db` on your computer, and only after "yes".
- The server accepts connections from your computer only.
- **The microphone is the exception:** Chrome and Edge send audio to their maker
  to turn it into text. Typing never leaves your computer.

Details: [Privacy](docs/privacy.md).

## Project layout

```text
run.py, start.bat     start the app
src/voice_agent/
  listening/          speech text to written lines
  web/                local server, storage and the page
  cli.py              command line
tests/                the test suite and example conversations
docs/                 documentation and wiki pages
```

## Tests

```bash
python -m unittest
```

## Documentation

| Page | For |
| --- | --- |
| [Getting started](docs/getting-started.md) | Running it, options, troubleshooting |
| [User guide](docs/user-guide.md) | What you can say |
| [How it works](docs/how-it-works.md) | Design and code structure |
| [HTTP API](docs/api.md) | The local endpoints ([OpenAPI](docs/openapi.yaml)) |
| [Development](docs/development.md) | Tests, adding a phrasing, releases |
| [Guidelines](docs/guidelines.md) | Product, code and writing standards |
| [Privacy](docs/privacy.md) | What is stored and what is sent |
| [Roadmap](docs/roadmap.md) | What is missing |
| [Contributing](CONTRIBUTING.md) | How to propose a change |
| [Security](SECURITY.md) | Reporting a problem safely |
| [Changelog](CHANGELOG.md) | What changed |

## Limits

- Not yet tested with a real microphone across accents and noisy rooms
- English only
- Names are picked up only when written with a capital letter
- No editing of a saved note
- No login, so it is for one person on one computer

## License

[MIT](LICENSE)
