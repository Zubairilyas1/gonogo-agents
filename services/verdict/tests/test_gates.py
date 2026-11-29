from gonogo_contracts import GateStatus, VerdictLabel
from src.engine.config import EngineConfig
from src.engine.gates import GateInput, evidence_gate, feasibility_gate, run_gates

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


# --- run_gates --------------------------------------------------------------


def test_all_gates_pass(config: EngineConfig) -> None:
    out = run_gates(_input(), config.gates)
    assert out.passed and out.verdict is None
    assert out.gates.evidence == GateStatus.PASS
    assert out.gates.feasibility == GateStatus.PASS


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
