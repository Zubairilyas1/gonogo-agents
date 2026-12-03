"""Gaps: needs users keep asking for in a niche that no product there claims to meet.

Feedback (HN comments, GitHub feature requests) is stored in card text as
"Feedback: ..." (ingestion, S09/S10), so it lives inside chunks; each piece keeps its
chunk id as evidence.

  1. feedback   split chunk texts at "Feedback:"; drop repeats (chunks overlap)
  2. themes     meaningful words of the feedback: no stop words, not the niche's own
                name words; a word mentioned in at least MIN_MENTIONS different
                feedback pieces is a candidate
  3. unmet      a candidate is dropped if any product of the niche mentions it in its
                name or summary (a product already claims to do it), or if all its
                mentions are already in a bigger gap ("mode" in "offline mode")
  4. rank       by mentions, then word; up to MAX_EVIDENCE evidence ids per gap

Pure functions; no model is needed and the same data always gives the same gaps.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

MIN_MENTIONS = 2
MAX_EVIDENCE = 10
FEEDBACK = "Feedback:"
WORD = re.compile(r"[a-z][a-z]{2,}")
# Words that appear in almost any request and say nothing about the need.
FILLER = frozenset(
    {
        "add", "feature", "request", "support", "please", "would", "like", "need", "want",
        "able", "use", "using", "make", "new", "option", "allow", "better", "currently",
        "issue", "thanks", "way", "just", "good", "great", "nice", "really",
    }
)  # fmt: skip


@dataclass(frozen=True)
class Feedback:
    evidence_id: str
    text: str


@dataclass(frozen=True)
class NicheData:
    name: str
    trend: str  # rising | flat | saturated
    product_texts: list[str]  # names and summaries of the niche's cards
    feedback: list[Feedback]


@dataclass(frozen=True)
class GapFound:
    gap_id: str
    niche: str
    description: str
    evidence_ids: list[str]
    trend: str
    mentions: int


def split_feedback(chunk_id: str, chunk_text: str) -> list[Feedback]:
    """Every "Feedback: ..." piece of one chunk."""
    parts = chunk_text.split(FEEDBACK)[1:]
    return [Feedback(chunk_id, " ".join(p.split())) for p in parts if p.strip()]


def unique_feedback(items: Iterable[Feedback]) -> list[Feedback]:
    """Overlapping chunks repeat feedback; keep the first copy (its chunk is the evidence)."""
    seen: set[str] = set()
    kept = []
    for item in items:
        key = item.text.lower()[:80]
        if key not in seen:
            seen.add(key)
            kept.append(item)
    return kept


def words(text: str) -> set[str]:
    return {w for w in WORD.findall(text.lower()) if w not in ENGLISH_STOP_WORDS | FILLER}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def find_gaps(niche: NicheData) -> list[GapFound]:
    feedback = unique_feedback(niche.feedback)
    own_words = words(niche.name)
    claimed: set[str] = set()
    for product in niche.product_texts:
        claimed |= words(product)
    mentions: dict[str, list[int]] = {}  # word -> positions in `feedback`
    for position, item in enumerate(feedback):
        for word in words(item.text) - own_words:
            mentions.setdefault(word, []).append(position)
    candidates = sorted(
        ((word, positions) for word, positions in mentions.items()
         if len(positions) >= MIN_MENTIONS and word not in claimed),
        key=lambda pair: (-len(pair[1]), pair[0]),
    )  # fmt: skip
    gaps: list[GapFound] = []
    covered: list[set[int]] = []
    for word, positions in candidates:
        if any(set(positions) <= bigger for bigger in covered):
            continue  # e.g. "mode" in "offline mode": part of a bigger gap, not its own need
        covered.append(set(positions))
        items = [feedback[p] for p in positions]
        example = items[0].text[:200]
        description = (
            f'{len(items)} users ask about "{word}" in {niche.name}, and no product there '
            f'claims it. Example: "{example}"'
        )[:500]
        evidence = list(dict.fromkeys(i.evidence_id for i in items))[:MAX_EVIDENCE]
        gaps.append(
            GapFound(
                gap_id=f"gap_{slug(niche.name)[:60]}_{word}",
                niche=niche.name,
                description=description,
                evidence_ids=evidence,
                trend=niche.trend,
                mentions=len(items),
            )
        )
    return sorted(gaps, key=lambda g: (-g.mentions, g.gap_id))
