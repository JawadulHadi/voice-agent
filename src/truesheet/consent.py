"""The one definition of "the caller said yes".

The agent uses it to decide whether it may write, and the scorers use it to
check that it did not write without it.
"""

from __future__ import annotations

import re

_AFFIRM_RE = re.compile(
    r"\b(yes|yeah|yep|yup|correct|right|sure|ok|okay|si|sí|correcto|claro|"
    r"absolutely|exactly|perfect|that's it|thats it)\b",
    re.IGNORECASE,
)
# Anything that takes the yes back: a negation, or a change.
_VETO_RE = re.compile(
    r"\b(no|not|nope|wrong|incorrect|never|don't|dont|but|actually|instead|wait|"
    r"hold on|change|make it|make that|correct it|correct that)\b",
    re.IGNORECASE,
)
_NEGATION_RE = re.compile(
    r"\b(no|not|nope|wrong|incorrect|never|don't|dont)\b", re.IGNORECASE
)


def looks_affirmative(text: str) -> bool:
    """A veto anywhere wins: "yeah, but it was seven" is not a yes."""
    cleaned = (text or "").strip()
    if _VETO_RE.search(cleaned):
        return False
    return bool(_AFFIRM_RE.search(cleaned))


def looks_negative(text: str) -> bool:
    return bool(_NEGATION_RE.search((text or "").strip()))
