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
_NO = (
    r"(?:no|nope|nah|not (?:yet|now|that|right)|(?:don'?t|do not)(?: save(?: it| that| this)?)?|"
    r"wrong|incorrect|that'?s (?:wrong|incorrect|not right)|never(?: mind)?|wait|hold on)"
)
# Again the whole utterance: "no, 6000 rupees" is a correction, not just a refusal.
_REFUSAL_RE = re.compile(rf"{_NO}(?:[\s,.!]+(?:{_NO}|thanks|thank you))*[\s,.!]*", re.IGNORECASE)


def looks_affirmative(text: str) -> bool:
    return bool(_AFFIRM_RE.fullmatch((text or "").replace("\u2019", "'").strip()))


def looks_negative(text: str) -> bool:
    return bool(_REFUSAL_RE.fullmatch((text or "").replace("\u2019", "'").strip()))
