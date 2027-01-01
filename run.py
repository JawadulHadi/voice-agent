"""Start VoiceDesk AI from a fresh clone: `python run.py`. Nothing to install."""

import sys
from pathlib import Path

if sys.version_info < (3, 10):
    raise SystemExit("VoiceDesk AI needs Python 3.10 or newer: https://www.python.org/downloads/")

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from voicedesk.cli import main  # noqa: E402

raise SystemExit(main())
