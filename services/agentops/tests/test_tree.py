"""Tree and summary, without a database."""

import pytest

from src.traces import build_tree, summarise

from .conftest import RUN, record


def test_records_nest_under_their_parent_step() -> None:
    [root] = build_tree(RUN)
    assert root.record.step_id == 0
    assert [c.record.step_id for c in root.children] == [1, 2, 4]  # ordered by time
    llm_call = root.children[1]
    assert [c.record.step_id for c in llm_call.children] == [3]  # the fallback call


def test_records_with_an_unknown_parent_become_roots() -> None:
    roots = build_tree([record(5, parent=99, seconds=1), record(6, None, seconds=0)])
    assert [r.record.step_id for r in roots] == [6, 5]  # nothing is hidden


def test_summary_adds_up_the_run() -> None:
    s = summarise("run_90", RUN)
    assert (s.steps, s.tokens_in, s.tokens_out) == (5, 1600, 290)
    assert s.cost_usd == pytest.approx(0.0024)
    assert (s.errors, s.retries, s.fallbacks, s.cache_hits) == (1, 1, 1, 1)
    assert s.wall_ms == pytest.approx(5030.0)  # first record to the end of the last one
    by_agent = {a.agent: a for a in s.by_agent}
    assert by_agent["competition_scorer"].steps == 3
    assert by_agent["competition_scorer"].latency_ms == pytest.approx(2520.0)
    assert by_agent["verdict"].errors == 1


def test_summary_needs_records() -> None:
    with pytest.raises(ValueError):
        summarise("run_x", [])
