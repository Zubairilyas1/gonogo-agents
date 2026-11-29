"""Hard gates (Description 5.2). They run in order and the first failure decides.

Order: evidence -> feasibility -> risk -> duplicate. A failed evidence gate gives
INSUFFICIENT_EVIDENCE; every other failed gate gives NO-GO. Gates after the first
failure are recorded as not_run.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from gonogo_contracts import (
    EvidenceItem,
    Gates,
    GateStatus,
    StudentProfile,
    VerdictLabel,
)
from pydantic import BaseModel, ConfigDict, Field

from .config import GateRules


class GateInput(BaseModel):
    """Everything the gates look at, collected by the orchestrator."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence: list[EvidenceItem] = Field(default_factory=list)
    profile: StudentProfile
    estimated_hours: float = Field(ge=0, description="Feasibility Validator estimate")


@dataclass(frozen=True)
class GateResult:
    passed: bool
    reason: str
    missing: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class GateOutcome:
    gates: Gates
    failed: str | None = None
    verdict: VerdictLabel | None = None  # set only when a gate failed
    reasons: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.failed is None


def _host(url: str) -> str:
    host = urlsplit(url).hostname or url
    return host.removeprefix("www.")


def evidence_gate(data: GateInput, rules: GateRules) -> GateResult:
    """Enough independent sources (distinct sites) on enough platforms."""
    sources = {_host(e.url) for e in data.evidence}
    platforms = {e.source for e in data.evidence}
    missing: list[str] = []
    if len(sources) < rules.evidence_min_sources:
        missing.append(
            f"{rules.evidence_min_sources - len(sources)} more independent source(s) "
            f"(have {len(sources)}, need {rules.evidence_min_sources})"
        )
    if len(platforms) < rules.evidence_min_platforms:
        missing.append(
            f"{rules.evidence_min_platforms - len(platforms)} more platform(s) "
            f"(have {len(platforms)}, need {rules.evidence_min_platforms})"
        )
    if missing:
        return GateResult(False, "not enough evidence: " + "; ".join(missing), missing)
    return GateResult(True, f"{len(sources)} sources on {len(platforms)} platforms")


def feasibility_gate(data: GateInput, rules: GateRules) -> GateResult:
    """The estimated build hours fit the hours the team actually has."""
    available = data.profile.total_hours
    if data.estimated_hours > available:
        gap = data.estimated_hours - available
        return GateResult(
            False,
            f"needs about {data.estimated_hours:g} h but the team has {available:g} h "
            f"(short by {gap:g} h)",
        )
    return GateResult(True, f"{data.estimated_hours:g} h fits in {available:g} h")


Gate = Callable[[GateInput, GateRules], GateResult]

# (name on the Gates contract, check, verdict when it fails)
GATES: list[tuple[str, Gate, VerdictLabel]] = [
    ("evidence", evidence_gate, VerdictLabel.INSUFFICIENT_EVIDENCE),
    ("feasibility", feasibility_gate, VerdictLabel.NO_GO),
]


def run_gates(data: GateInput, rules: GateRules) -> GateOutcome:
    statuses: dict[str, GateStatus] = {}
    reasons: list[str] = []
    for name, check, fail_verdict in GATES:
        result = check(data, rules)
        reasons.append(f"{name} gate {'passed' if result.passed else 'failed'}: {result.reason}")
        if not result.passed:
            statuses[name] = GateStatus.FAIL
            return GateOutcome(
                gates=Gates(**statuses),
                failed=name,
                verdict=fail_verdict,
                reasons=reasons,
                missing=result.missing,
            )
        statuses[name] = GateStatus.PASS
    return GateOutcome(gates=Gates(**statuses), reasons=reasons)
