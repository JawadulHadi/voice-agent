# Getting started

## What you need

- **Python 3.10 or newer.** Check with `python --version` (macOS or Linux:
  `python3 --version`). Download from <https://www.python.org/downloads/>. On
  Windows, tick **Add Python to PATH** in the installer.
- **Chrome or Edge** for the microphone. Any browser works for typing.
- Nothing else. There are no packages to install and no keys to set.

## Get the code

```bash
git clone https://github.com/JawadulHadi/voicedesk-ai.git
cd voicedesk-ai
```

## Start it

**Windows:** double-click `start.bat`.

**Terminal:**

```bash
python run.py          # macOS or Linux: python3 run.py
```

**VS Code:** open the folder and press `F5`. This needs Microsoft's Python
extension.

You will see:

```text
Voice Agent is running at http://localhost:8000
Saved notes go to C:\...\voice_agent.db
Press Ctrl+C to stop.
```

and your browser opens that address. Leave the terminal window open while you use
the app.

## Options

```bash
python run.py serve --port 9000       # use another port
python run.py serve --no-browser      # do not open the browser
python run.py serve --today 2026-01-31  # pretend it is another day
python run.py --db work.db            # keep notes in another file
python run.py notes                   # print saved notes
python run.py --help
```

`--db` goes before the command; the other options go after `serve`.

## Install as a command (optional)

```bash
pip install -e .
voice-agent
```

The first run of `pip` downloads the build tool `setuptools`.

## Troubleshooting

| What you see | What to do |
| --- | --- |
| `No module named voice_agent` | Start with `python run.py` from the project folder |
| `python is not recognized` | Install Python and tick **Add Python to PATH**, then open a new terminal |
| `start.bat` closes or shows an error | Read the message it prints, then check `python --version` |
| It started on 8001 instead of 8000 | Another program, or another copy of this app, has 8000. Use the address printed |
| **Start listening** is greyed out | This browser has no speech recognition. Use Chrome or Edge |
| "Microphone unavailable (not-allowed)" | Click the icon beside the address bar and allow the microphone |
| "Microphone unavailable (network)" | The browser's speech service needs an internet connection. Type instead |
| It opens in a browser without a microphone button | Copy the address into Chrome or Edge |
