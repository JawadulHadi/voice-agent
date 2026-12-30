"""Listen, then write down what was understood.

Three rules make this different from a transcript or a summary:

1. Every written line carries the exact words it came from.
2. What is unclear is marked and asked about, never guessed.
3. Nothing is paraphrased into existence: a line is the speaker's own wording,
   plus details read out of those same words.

Plain rules, no model: free, offline and reproducible. Speech that fits no known
kind is kept word for word as a note.
"""

from .lines import Item, describe
from .session import NoteReply, NoteSession

__all__ = ["Item", "NoteReply", "NoteSession", "describe"]
