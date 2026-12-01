"""Raw items -> idea cards (IdeaCard, Appendix B).

Stories become cards. Comments are feedback on a story (complaints, missing
features): their text is added to the story's card and they become one more
source of it. Fields we cannot know from the source stay empty ("", unknown):
problem and customer for products, niche_tags (assigned later by M7).
"""

import re
from dataclasses import dataclass, field

from gonogo_contracts import IdeaCard

from .raw import RawItem
from .store import CardRecord, CardSource
from .urls import canonical_url, card_id_for

TITLE_PREFIX = re.compile(r"^\s*(show|launch|ask)\s+hn\s*:\s*", re.IGNORECASE)
YC_BATCH = re.compile(r"\s*\(YC\s+[A-Z]\d{2}\)", re.IGNORECASE)
NAME_SEPARATOR = re.compile(r"\s+[–—-]\s+|:\s+")  # "Name - tagline", "Name: tagline"
FIRST_SENTENCE = re.compile(r"^(.{20,}?[.!?])(\s|$)", re.DOTALL)
STAGE_BY_TAG = {
    "launch_hn": "seed",
    "show_hn": "launched",
    "ask_hn": "idea",
    "yc": "seed",  # a YC company has seed funding
    "repo": "launched",  # a GitHub repository is a working product
}
# Feedback on another item, not a product: added to its parent's card as text and a source.
FEEDBACK_KINDS = {"comment", "issue"}
MAX_NAME, MAX_SUMMARY, MAX_TEXT = 200, 500, 20_000
FEEDBACK = "Feedback:"


@dataclass
class NormaliseReport:
    cards_added: int = 0
    sources_added: int = 0
    comments_attached: int = 0  # comments and issues added to their parent's card
    dropped: dict[str, int] = field(default_factory=dict)  # reason -> count

    def drop(self, reason: str) -> None:
        self.dropped[reason] = self.dropped.get(reason, 0) + 1


def split_title(title: str) -> tuple[str, str]:
    """'Show HN: StudyFlow - shared notes (YC W26)' -> ('StudyFlow', 'shared notes')."""
    rest = YC_BATCH.sub("", TITLE_PREFIX.sub("", title)).strip()
    parts = NAME_SEPARATOR.split(rest, maxsplit=1)
    if len(parts) == 2 and 0 < len(parts[0].strip()) <= 60:
        return parts[0].strip(), parts[1].strip()
    return rest, ""


def first_sentence(text: str) -> str:
    text = " ".join(text.split())
    match = FIRST_SENTENCE.match(text)
    return match.group(1) if match else text


def card_url(item: RawItem) -> str | None:
    """The product's own URL if there is one (so other sources can match it), else the item's."""
    return (item.link and canonical_url(item.link)) or canonical_url(item.url)


def story_to_record(item: RawItem) -> CardRecord | None:
    url = card_url(item)
    if url is None or not item.title.strip():
        return None
    name, tagline = split_title(item.title)
    is_question = "ask_hn" in item.tags
    # An Ask HN question is its own best summary; otherwise tagline, then first sentence.
    summary = tagline or (name if is_question else first_sentence(item.text)) or name
    card = IdeaCard(
        id=card_id_for(url),
        name=name[:MAX_NAME],
        summary=summary[:MAX_SUMMARY],
        problem=name if is_question else "",  # an Ask HN title states the need
        stage=next((STAGE_BY_TAG[t] for t in item.tags if t in STAGE_BY_TAG), "unknown"),
        source=item.source,
        url=url,
        published_at=item.published_at.date() if item.published_at else None,
        fetched_at=item.fetched_at.date(),
        text="\n".join(part for part in (item.title.strip(), item.text.strip()) if part)[
            :MAX_TEXT
        ],
    )
    return CardRecord(card=card, sources=[_source(card.id, item)])


def add_items(
    records: dict[str, CardRecord], items: list[RawItem], report: NormaliseReport
) -> None:
    """Add products (stories, repositories, companies) as cards and attach feedback
    (comments, issues) to its parent's card (in place)."""
    by_external: dict[tuple[str, str], str] = {
        (s.platform, s.external_id): card_id
        for card_id, record in records.items()
        for s in record.sources
        if s.kind not in FEEDBACK_KINDS
    }
    for item in (i for i in items if i.kind not in FEEDBACK_KINDS):
        if by_external.get((item.source, item.external_id)) in records:
            continue  # recorded in an earlier run, possibly merged into another card
        new = story_to_record(item)
        if new is None:
            report.drop("no_title_or_url")
            continue
        existing = records.get(new.card.id)
        if existing is None:
            records[new.card.id] = new
            report.cards_added += 1
            report.sources_added += 1
        elif not existing.has_source(item.source, item.kind, item.external_id):
            existing.sources.append(new.sources[0])  # same product, another listing
            report.sources_added += 1
        by_external[(item.source, item.external_id)] = new.card.id

    for item in (i for i in items if i.kind in FEEDBACK_KINDS):
        card_id = by_external.get((item.source, item.parent_id or ""))
        if card_id is None:
            report.drop(f"{item.kind}_without_parent")
            continue
        record = records[card_id]
        if record.has_source(item.source, item.kind, item.external_id):
            continue  # already attached in an earlier run
        record.sources.append(_source(card_id, item))
        feedback = ". ".join(p for p in (item.title.strip(), item.text.strip()) if p)
        record.card = record.card.model_copy(
            update={"text": _append(record.card.text, f"{FEEDBACK} {feedback}")}
        )
        report.comments_attached += 1
        report.sources_added += 1


def _append(text: str, extra: str) -> str:
    return f"{text}\n{extra}"[:MAX_TEXT]


def _source(card_id: str, item: RawItem) -> CardSource:
    return CardSource(
        card_id=card_id,
        platform=item.source,
        kind=item.kind,
        external_id=item.external_id,
        url=item.url,
        fetched_at=item.fetched_at.date(),
    )
