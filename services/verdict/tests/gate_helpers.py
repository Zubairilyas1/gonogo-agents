from datetime import UTC, datetime

from gonogo_contracts import Compute, EvidenceItem, Goal, StudentProfile

NOW = datetime(2026, 11, 29, tzinfo=UTC)

# Team of 2, 10 h/week for 6 weeks = 120 h.
PROFILE = StudentProfile(
    user_id="u1",
    hours_per_week=10,
    weeks_available=6,
    team_size=2,
    compute=Compute.LAPTOP,
    goal=Goal.PORTFOLIO,
)


def ev(n: int, url: str, source: str) -> EvidenceItem:
    return EvidenceItem(
        evidence_id=f"card_{n}#c1",
        card_id=f"card_{n}",
        quote="users complain about this",
        source=source,
        url=url,
        retrieved_at=NOW,
    )


GOOD_EVIDENCE = [
    ev(1, "https://news.ycombinator.com/item?id=1", "hackernews"),
    ev(2, "https://github.com/a/b", "github"),
    ev(3, "https://www.producthunt.com/posts/x", "producthunt"),
]
