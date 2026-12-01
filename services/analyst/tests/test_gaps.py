"""Gap finding without a database, and the /gaps contract."""

import pytest
from pydantic import ValidationError

from src.gaps import Feedback, NicheData, find_gaps, split_feedback, unique_feedback
from src.gaps_api import Gap, GapsRequest


def fb(chunk: str, text: str) -> Feedback:
    return Feedback(chunk, text)


NOTES = NicheData(
    name="notes, students, sync",
    trend="rising",
    product_texts=["StudyFlow shared notes for students", "Notewise sync notes with export"],
    feedback=[
        fb("card_a1#c0", "Please add offline mode, lecture halls have no wifi"),
        fb("card_a2#c1", "Offline support would be great for exams"),
        fb("card_a3#c0", "No offline mode, so I switched apps"),
        fb("card_a1#c0", "Export is slow"),  # "export": a product already claims it
        fb("card_a2#c0", "Export to PDF breaks tables"),
        fb("card_a4#c2", "Dark theme please"),  # only one mention: not a gap
    ],
)


def test_repeated_unmet_need_becomes_a_gap() -> None:
    [gap] = find_gaps(NOTES)
    assert gap.gap_id == "gap_notes_students_sync_offline"
    assert gap.mentions == 3
    assert gap.evidence_ids == ["card_a1#c0", "card_a2#c1", "card_a3#c0"]
    assert gap.trend == "rising"
    assert '3 users ask about "offline"' in gap.description
    assert "lecture halls have no wifi" in gap.description  # a real example


def test_a_need_a_product_already_claims_is_not_a_gap() -> None:
    assert all("export" not in g.gap_id for g in find_gaps(NOTES))


def test_single_mentions_and_filler_words_are_not_gaps() -> None:
    ids = {g.gap_id for g in find_gaps(NOTES)}
    assert not any(word in i for i in ids for word in ("dark", "theme", "please", "add"))


def test_feedback_is_split_and_repeats_dropped() -> None:
    chunk = "Show HN: Notewise Feedback: Export is slow. Feedback: No offline mode."
    pieces = split_feedback("card_x1#c0", chunk)
    assert [p.text for p in pieces] == ["Export is slow.", "No offline mode."]
    overlap = split_feedback("card_x1#c1", "Feedback: No offline mode.")
    kept = unique_feedback([*pieces, *overlap])
    assert [k.evidence_id for k in kept] == ["card_x1#c0", "card_x1#c0"]  # first copy wins


def test_no_feedback_no_gaps() -> None:
    assert find_gaps(NicheData("empty niche", "flat", ["something"], [])) == []


def test_gap_contract() -> None:
    [found] = find_gaps(NOTES)
    gap = Gap(
        gap_id=found.gap_id,
        niche=found.niche,
        description=found.description,
        evidence_ids=found.evidence_ids,
        trend=found.trend,  # type: ignore[arg-type]  # validated into the Trend enum
    )
    assert gap.trend == "rising"
    with pytest.raises(ValidationError):
        Gap(gap_id="bad id", niche="x", description="y", evidence_ids=["card_a#c0"], trend="flat")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        GapsRequest(k=0)
