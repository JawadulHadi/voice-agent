"""Where one thought ends and the next begins, keeping each one's position."""

from __future__ import annotations

import re
from typing import Optional

from .words import MONTHS, WEEKDAYS

# Where one thought ends and the next begins. The text between boundaries is kept as is.
_BOUNDARY_RE = re.compile(
    # A full stop ends a thought, except after a title or "rs.".
    r"(?<=[.!?;])(?<!\bdr\.)(?<!\bmr\.)(?<!\bmrs\.)(?<!\bms\.)(?<!\bprof\.)(?<!\bst\.)(?<!\brs\.)\s+(?![ap]\.m)"
    r"|,?\s+(?:and then|and also|also|then|plus)\s+"
    r"|(?<!\byou)(?<!\bplease)(?<!\bthat),?\s+(?:and\s+)?(?=(?:i need to|i have to|i should|i must|we need to|remind me|"
    r"don'?t forget|we decided|we agreed|scratch that)\b)"
    r"|,?\s+and\s+(?=(?:the meeting|there'?s|there is|i have a|we have a)\b)"
    r"|,?\s+and\s+(?=(?:call|email|text|send|buy|order|pay|book|finish|ask|tell|meet|schedule|pick up)\b)"
    r"|,\s*(?=(?:no wait|actually|sorry|i mean|make that|make it)\b)",
    re.IGNORECASE,
)
# A piece that only says when, or only clears the throat, belongs to what follows it.
_LEAD_IN_RE = re.compile(
    rf"(?:(?:on|at|by|in|the|this|next|tomorrow|today|tonight|morning|afternoon|evening|night|week|month|first|so|and|"
    rf"please|hey|um+|uh+|i think|after that|no wait|no|actually|sorry|i mean|{'|'.join(WEEKDAYS)}|{'|'.join(MONTHS)}|\d+(?:st|nd|rd|th)?)\b[\s,]*)+",
    re.IGNORECASE,
)


def split(text: str) -> list[tuple[int, int]]:
    """Start and end of each thought inside `text`."""
    spans, position = [], 0
    for boundary in _BOUNDARY_RE.finditer(text):
        spans.append((position, boundary.start()))
        position = boundary.end()
    spans.append((position, len(text)))
    trimmed = []
    for start, end in spans:
        while start < end and text[start] in " ,":
            start += 1
        while end > start and text[end - 1] in " ,":
            end -= 1
        if any(c.isalnum() for c in text[start:end]):  # any script, not only Latin
            trimmed.append((start, end))
    joined: list[tuple[int, int]] = []
    carried: Optional[int] = None
    for start, end in trimmed:
        if carried is not None:
            start, carried = carried, None
        if _LEAD_IN_RE.fullmatch(text[start:end]):
            carried = start
        else:
            joined.append((start, end))
    if carried is not None:
        joined.append((carried, trimmed[-1][1]))
    return joined
