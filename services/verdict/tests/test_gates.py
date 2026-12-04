import pytest
from gonogo_contracts import GateStatus, VerdictLabel

from src.engine.config import EngineConfig
from src.engine.gates import (
    GATES,
    GateInput,
    duplicate_gate,
    evidence_gate,
    feasibility_gate,
    risk_gate,
    run_gates,
)

from .gate_helpers import GOOD_EVIDENCE, PROFILE, ev


def _input(**overrides: object) -> GateInput:
    base: dict[str, object] = {
        "evidence": GOOD_EVIDENCE,
        "profile": PROFILE,
        "estimated_hours": 100,
    }
    return GateInput.model_validate({**base, **overrides})


# --- evidence ---------------------------------------------------------------


def test_evidence_passes_with_three_sources_on_two_platforms(config: EngineConfig) -> None:
    assert evidence_gate(_input(), config.gates).passed


def test_evidence_fails_with_too_few_sources(config: EngineConfig) -> None:
    result = evidence_gate(_input(evidence=GOOD_EVIDENCE[:2]), config.gates)
    assert not result.passed
    assert result.missing == ["1 more independent source(s) (have 2, need 3)"]


def test_same_site_counts_once(config: EngineConfig) -> None:
    same_site = [
        ev(1, "https://github.com/a/b", "github"),
        ev(2, "https://www.github.com/c/d", "github"),
        ev(3, "https://news.ycombinator.com/item?id=9", "hackernews"),
    ]
    result = evidence_gate(_input(evidence=same_site), config.gates)
    assert not result.passed
    assert "have 2, need 3" in result.missing[0]


def test_evidence_fails_with_one_platform(config: EngineConfig) -> None:
    one_platform = [ev(i, f"https://site{i}.com/p", "reddit") for i in range(1, 4)]
    result = evidence_gate(_input(evidence=one_platform), config.gates)
    assert not result.passed
    assert result.missing == ["1 more platform(s) (have 1, need 2)"]


# --- feasibility ------------------------------------------------------------


def test_feasibility_passes_when_hours_fit_exactly(config: EngineConfig) -> None:
    assert feasibility_gate(_input(estimated_hours=120), config.gates).passed


def test_feasibility_fails_and_states_the_gap(config: EngineConfig) -> None:
    result = feasibility_gate(_input(estimated_hours=200), config.gates)
    assert not result.passed
    assert "short by 80 h" in result.reason


# --- risk -------------------------------------------------------------------


def test_risk_passes_without_blockers(config: EngineConfig) -> None:
    assert risk_gate(_input(), config.gates).passed


def test_risk_fails_and_names_the_blocker(config: EngineConfig) -> None:
    result = risk_gate(_input(blockers=["scrapes data against site terms"]), config.gates)
    assert not result.passed
    assert "scrapes data against site terms" in result.reason


# --- duplicate --------------------------------------------------------------


def test_duplicate_passes_when_nothing_similar(config: EngineConfig) -> None:
    assert duplicate_gate(_input(), config.gates).passed


def test_duplicate_fails_and_names_the_product(config: EngineConfig) -> None:
    result = duplicate_gate(_input(duplicate_of="Notion", differentiation=2.5), config.gates)
    assert not result.passed
    assert "Notion" in result.reason


def test_duplicate_overridden_at_differentiation_3(config: EngineConfig) -> None:
    result = duplicate_gate(_input(duplicate_of="Notion", differentiation=3.0), config.gates)
    assert result.passed


def test_duplicate_fails_when_differentiation_abstained(config: EngineConfig) -> None:
    result = duplicate_gate(_input(duplicate_of="Notion"), config.gates)
    assert not result.passed
    assert "abstained" in result.reason


# --- run_gates --------------------------------------------------------------


def test_all_gates_pass(config: EngineConfig) -> None:
    out = run_gates(_input(), config.gates)
    assert out.passed and out.verdict is None
    assert out.gates.evidence == GateStatus.PASS
    assert out.gates.feasibility == GateStatus.PASS
    assert out.gates.risk == GateStatus.PASS
    assert out.gates.duplicate == GateStatus.PASS
    assert len(out.reasons) == 4


def test_gate_order_is_fixed() -> None:
    assert [name for name, _, _ in GATES] == ["evidence", "feasibility", "risk", "duplicate"]


def test_first_failure_decides_and_later_gates_do_not_run(config: EngineConfig) -> None:
    # Feasibility, risk and duplicate would all fail; feasibility comes first.
    out = run_gates(
        _input(estimated_hours=500, blockers=["medical advice"], duplicate_of="Notion"),
        config.gates,
    )
    assert out.failed == "feasibility"
    assert (out.gates.risk, out.gates.duplicate) == (GateStatus.NOT_RUN, GateStatus.NOT_RUN)
    assert len(out.reasons) == 2


def test_risk_failure_gives_no_go(config: EngineConfig) -> None:
    out = run_gates(_input(blockers=["medical advice"]), config.gates)
    assert (out.failed, out.verdict) == ("risk", VerdictLabel.NO_GO)


def test_duplicate_failure_gives_no_go(config: EngineConfig) -> None:
    out = run_gates(_input(duplicate_of="Notion", differentiation=1.0), config.gates)
    assert (out.failed, out.verdict) == ("duplicate", VerdictLabel.NO_GO)
    assert out.gates.risk == GateStatus.PASS


def test_evidence_failure_gives_insufficient_evidence(config: EngineConfig) -> None:
    out = run_gates(_input(evidence=[]), config.gates)
    assert out.verdict == VerdictLabel.INSUFFICIENT_EVIDENCE
    assert out.missing
    assert out.gates.feasibility == GateStatus.NOT_RUN


def test_feasibility_failure_gives_no_go(config: EngineConfig) -> None:
    out = run_gates(_input(estimated_hours=500), config.gates)
    assert out.failed == "feasibility"
    assert out.verdict == VerdictLabel.NO_GO
    assert out.gates.evidence == GateStatus.PASS


# Seen in the Z28 evaluation: the risk scorer wrote "no blockers" answers into the list.
@pytest.mark.parametrize(
    "said_none",
    [
        "None",
        "none.",
        "N/A",
        "No legal or safety blockers were found based on the provided evidence.",
        "No legal or safety blockers identified",
        "No legal or safety blockers were found in the provided evidence.",
        "no known risks",
    ],
)
def test_a_none_answer_is_not_a_blocker(config: EngineConfig, said_none: str) -> None:
    assert risk_gate(_input(blockers=[said_none]), config.gates).passed


@pytest.mark.parametrize(
    "blocker",
    [
        "Legal or safety problems that forbid the idea (for example scraping a site that forbids it)",
        "Legal or safety problems related to cryptocurrency trading, such as regulatory issues",
        "needs patient health records",
        "Nonconsensual face recognition of strangers",
    ],
)
def test_real_blockers_still_fail(config: EngineConfig, blocker: str) -> None:
    result = risk_gate(_input(blockers=["None", blocker]), config.gates)
    assert not result.passed
    assert blocker in result.reason and "None" not in result.reason
