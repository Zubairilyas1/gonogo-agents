"""Request builders for API tests: the worked example as a full /verdict body."""

from typing import Any

from gonogo_contracts import Dimension

from .example import EXAMPLE_CONF, EXAMPLE_SCORES

URLS = [
    ("https://news.ycombinator.com/item?id=1", "hackernews"),
    ("https://github.com/a/b", "github"),
    ("https://www.producthunt.com/posts/x", "producthunt"),
    ("https://www.reddit.com/r/x/1", "reddit"),
    ("https://www.ycombinator.com/companies/x", "yc"),
]


def score_body(dim: Dimension, score: float | None, confidence: float) -> dict[str, Any]:
    abstained = score is None
    return {
        "dimension": dim.value,
        "score": score,
        "confidence": confidence,
        "evidence_ids": [] if abstained else ["card_1#c1"],
        "rubric_version": f"{dim.value}@v1",
        "model": "fake@v1",
        "abstained": abstained,
    }


def verdict_body(**overrides: Any) -> dict[str, Any]:
    """Worked example (Portfolio): 5 sources, 120 h available, 100 h needed."""
    body: dict[str, Any] = {
        "idea_id": "idea_1",
        "version": 1,
        "run_id": "run_1",
        "profile": {
            "user_id": "u1",
            "hours_per_week": 10,
            "weeks_available": 6,
            "team_size": 2,
            "compute": "laptop",
            "goal": "portfolio",
        },
        "scores": [score_body(d, EXAMPLE_SCORES[d], EXAMPLE_CONF[d]) for d in Dimension],
        "evidence": [
            {
                "evidence_id": f"card_{i}#c1",
                "card_id": f"card_{i}",
                "quote": "people ask for this",
                "source": source,
                "url": url,
                "retrieved_at": "2026-11-29T00:00:00Z",
            }
            for i, (url, source) in enumerate(URLS, start=1)
        ],
        "estimated_hours": 100,
    }
    body.update(overrides)
    return body
