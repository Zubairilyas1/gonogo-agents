"""Knowledge base contracts (M6): idea cards and evidence items."""

from datetime import date, datetime

from pydantic import Field, model_validator

from .common import CARD_ID_PATTERN, EVIDENCE_ID_PATTERN, URL_PATTERN, Contract


class IdeaCard(Contract):
    """One product, startup or idea collected from a public source."""

    id: str = Field(pattern=CARD_ID_PATTERN, examples=["card_8f21"])
    name: str = Field(min_length=1, max_length=200)
    summary: str = Field(max_length=500, description="One line on what it does")
    problem: str = ""
    customer: str = ""
    niche_tags: list[str] = Field(default_factory=list)
    stage: str = Field(default="unknown", examples=["launched", "seed", "unknown"])
    funding_usd: int | None = Field(default=None, ge=0)
    source: str = Field(min_length=1, examples=["hackernews", "github", "yc"])
    url: str = Field(pattern=URL_PATTERN)
    published_at: date | None = None
    fetched_at: date
    text: str = Field(description="Cleaned text used for embeddings")


class EvidenceItem(Contract):
    """A citable piece of a card. evidence_id is '<card_id>#c<chunk number>'."""

    evidence_id: str = Field(pattern=EVIDENCE_ID_PATTERN, examples=["card_8f21#c2"])
    card_id: str = Field(pattern=CARD_ID_PATTERN)
    quote: str = Field(min_length=1)
    source: str = Field(min_length=1)
    url: str = Field(pattern=URL_PATTERN)
    retrieved_at: datetime

    @model_validator(mode="after")
    def _evidence_belongs_to_card(self) -> "EvidenceItem":
        if self.evidence_id.split("#", 1)[0] != self.card_id:
            raise ValueError("evidence_id must start with card_id")
        return self
