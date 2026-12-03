"""The card store: cards.jsonl and card_sources.jsonl, one file per table.

These mirror the knowledge-base tables `cards` and `card_sources` (Guide Fig. 1);
S10/S12 load them into kb-db. Files are rewritten atomically (write a temporary
file, then rename), so a crash never leaves half a store.
"""

import os
from datetime import date
from pathlib import Path

from gonogo_contracts import IdeaCard
from pydantic import BaseModel, ConfigDict, Field

CARDS_FILE = "cards.jsonl"
SOURCES_FILE = "card_sources.jsonl"


class CardSource(BaseModel):
    """One place a card was seen: a story, a comment, a repository ..."""

    model_config = ConfigDict(extra="forbid")

    card_id: str
    platform: str  # hackernews, github, yc ...
    kind: str  # story, comment, repo ...
    external_id: str
    url: str
    fetched_at: date


class CardRecord(BaseModel):
    """A card with all its sources (in memory while ingesting)."""

    card: IdeaCard
    sources: list[CardSource] = Field(default_factory=list)

    def has_source(self, platform: str, kind: str, external_id: str) -> bool:
        return any(
            (s.platform, s.kind, s.external_id) == (platform, kind, external_id)
            for s in self.sources
        )


def load_store(cards_dir: Path) -> dict[str, CardRecord]:
    cards_path, sources_path = cards_dir / CARDS_FILE, cards_dir / SOURCES_FILE
    if not cards_path.exists():
        return {}
    records = {
        card.id: CardRecord(card=card)
        for card in (IdeaCard.model_validate_json(line) for line in _read(cards_path))
    }
    if sources_path.exists():
        for line in _read(sources_path):
            source = CardSource.model_validate_json(line)
            if source.card_id in records:
                records[source.card_id].sources.append(source)
    return records


def save_store(cards_dir: Path, records: dict[str, CardRecord]) -> None:
    cards_dir.mkdir(parents=True, exist_ok=True)
    ordered = [records[card_id] for card_id in sorted(records)]  # stable file order
    _write_atomic(cards_dir / CARDS_FILE, [r.card.model_dump_json() for r in ordered])
    _write_atomic(
        cards_dir / SOURCES_FILE,
        [s.model_dump_json() for r in ordered for s in _sorted_sources(r.sources)],
    )


def _sorted_sources(sources: list[CardSource]) -> list[CardSource]:
    return sorted(sources, key=lambda s: (s.platform, s.kind, s.external_id))


def _read(path: Path) -> list[str]:
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _write_atomic(path: Path, lines: list[str]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("".join(line + "\n" for line in lines), encoding="utf-8", newline="\n")
    os.replace(tmp, path)  # atomic on the same file system
