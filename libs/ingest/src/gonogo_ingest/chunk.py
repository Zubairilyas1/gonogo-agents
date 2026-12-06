"""Split card text into overlapping chunks; each chunk is a citable piece of evidence.

    chunk_id = "<card_id>#c<N>"   (the evidence_id every score and claim cites)

Size is counted in words, not model tokens: English averages about 1.3 tokens per
word, so CHUNK_WORDS = 220 is roughly 300 tokens without needing the tokenizer.
Neighbouring chunks share OVERLAP_WORDS words, so a sentence cut at a boundary is
still whole in one of them. Same text in, same chunks and ids out.
"""

from dataclasses import dataclass
from datetime import date

from gonogo_contracts import IdeaCard

CHUNK_WORDS = 220  # ~300 tokens (work plan S10)
OVERLAP_WORDS = 40


@dataclass(frozen=True)
class ChunkRow:
    chunk_id: str
    card_id: str
    position: int
    text: str
    published_at: date | None  # copied from the card: filters need no join
    source: str


def split_words(
    words: list[str], size: int = CHUNK_WORDS, overlap: int = OVERLAP_WORDS
) -> list[list[str]]:
    """Windows of `size` words, each starting `size - overlap` after the last."""
    if not 0 <= overlap < size:
        raise ValueError("overlap must be at least 0 and smaller than size")
    if len(words) <= size:
        return [words] if words else []
    step = size - overlap
    windows = []
    for start in range(0, len(words), step):
        windows.append(words[start : start + size])
        if start + size >= len(words):
            break  # the rest is inside this window; no tiny tail chunk
    return windows


def chunk_card(card: IdeaCard) -> list[ChunkRow]:
    words = card.text.split() or f"{card.name} {card.summary}".split()
    return [
        ChunkRow(
            chunk_id=f"{card.id}#c{position}",
            card_id=card.id,
            position=position,
            text=" ".join(window),
            published_at=card.published_at,
            source=card.source,
        )
        for position, window in enumerate(split_words(words))
    ]
