"""Gateway-side input cleaning, applied before any text reaches the agents.

Removes control characters (keeping newlines and tabs) and surrounding whitespace.
Screening for prompt injection is M12's job; this only guarantees the text is
plain, bounded and non-empty.
"""

import unicodedata


class EmptyInput(ValueError):
    pass


def clean_text(text: str, field: str) -> str:
    kept = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    cleaned = kept.strip()
    if not cleaned:
        raise EmptyInput(f"{field} is empty after removing control characters")
    return cleaned
