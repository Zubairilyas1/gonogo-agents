import re
from datetime import date

import pytest
from gonogo_contracts import IdeaCard
from gonogo_contracts.common import EVIDENCE_ID_PATTERN
from gonogo_ingest.chunk import CHUNK_WORDS, OVERLAP_WORDS, chunk_card, split_words


def card(text: str, card_id: str = "card_abc123") -> IdeaCard:
    return IdeaCard(
        id=card_id,
        name="StudyFlow",
        summary="shared notes for students",
        source="hackernews",
        url="https://studyflow.app",
        published_at=date(2026, 11, 30),
        fetched_at=date(2026, 12, 1),
        text=text,
    )


def words(n: int) -> str:
    return " ".join(f"w{i}" for i in range(n))


def test_every_chunk_carries_its_card_id() -> None:
    chunks = chunk_card(card(words(1000)))
    assert len(chunks) > 1
    for position, chunk in enumerate(chunks):
        assert chunk.card_id == "card_abc123"
        assert chunk.chunk_id == f"card_abc123#c{position}"
        assert chunk.chunk_id.split("#")[0] == chunk.card_id
        assert re.fullmatch(EVIDENCE_ID_PATTERN, chunk.chunk_id)  # a valid evidence id
        assert (chunk.source, chunk.published_at) == ("hackernews", date(2026, 11, 30))


def test_chunks_are_about_300_tokens_and_overlap() -> None:
    chunks = chunk_card(card(words(1000)))
    sizes = [len(c.text.split()) for c in chunks]
    assert max(sizes) == CHUNK_WORDS  # 220 words, about 300 tokens
    for first, second in zip(chunks, chunks[1:], strict=False):
        assert first.text.split()[-OVERLAP_WORDS:] == second.text.split()[:OVERLAP_WORDS]


def test_all_words_are_covered_without_a_tiny_tail() -> None:
    text = words(1000)
    chunks = chunk_card(card(text))
    covered = {w for c in chunks for w in c.text.split()}
    assert covered == set(text.split())
    assert len(chunks[-1].text.split()) > OVERLAP_WORDS


def test_short_text_is_one_chunk() -> None:
    [chunk] = chunk_card(card("Show HN: StudyFlow\nStudents lose their notes."))
    assert chunk.text == "Show HN: StudyFlow Students lose their notes."
    assert chunk.chunk_id == "card_abc123#c0"


def test_empty_text_falls_back_to_name_and_summary() -> None:
    [chunk] = chunk_card(card(""))
    assert chunk.text == "StudyFlow shared notes for students"


def test_same_text_gives_same_chunks() -> None:
    assert chunk_card(card(words(700))) == chunk_card(card(words(700)))


@pytest.mark.parametrize(("size", "overlap"), [(10, 10), (10, -1)])
def test_bad_window_settings_are_refused(size: int, overlap: int) -> None:
    with pytest.raises(ValueError):
        split_words(["a"] * 30, size, overlap)
