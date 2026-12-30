"""What counts as "yes, save it"."""

from __future__ import annotations

import re

_YES = (
    r"(?:yes|yeah|yep|yup|correct|right|sure|ok|okay|absolutely|exactly|perfect|go ahead|"
    r"do it|that'?s (?:it|right|correct)|si|sí|correcto|claro)"
)
_AFTER_YES = r"(?:please|thanks|thank you|save(?: it| that| this)?)"
# The whole utterance must be a yes. "Okay, also call Bob" is something new to
# write down, and treating it as a yes would save the note and lose the sentence.
_AFFIRM_RE = re.compile(rf"{_YES}(?:[\s,.!]+(?:{_YES}|{_AFTER_YES}))*[\s,.!]*", re.IGNORECASE)
_NEGATION_RE = re.compile(r"\b(no|not|nope|wrong|incorrect|never|don't|dont)\b", re.IGNORECASE)


def looks_affirmative(text: str) -> bool:
    return bool(_AFFIRM_RE.fullmatch((text or "").replace("\u2019", "'").strip()))


def looks_negative(text: str) -> bool:
    return bool(_NEGATION_RE.search((text or "").strip()))
