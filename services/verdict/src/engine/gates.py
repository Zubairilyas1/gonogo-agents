"""Hard gates (Description 5.2). They run in order and the first failure decides.

Order: evidence -> feasibility -> risk -> duplicate. A failed evidence gate gives
INSUFFICIENT_EVIDENCE; every other failed gate gives NO-GO. Gates after the first
failure are recorded as not_run.
"""

import re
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
    blockers: list[str] = Field(
        default_factory=list, description="Risk flags that block the idea (legal, safety, ...)"
    )
    duplicate_of: str | None = Field(
        default=None, description="Existing product with the same core feature for the same user"
    )
    differentiation: float | None = Field(
        default=None, ge=0, le=5, description="Differentiation score; None if abstained"
    )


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


def independent_sources(evidence: list[EvidenceItem]) -> int:
    """Distinct sites; several cards from one site count as one source."""
    return len({_host(e.url) for e in evidence})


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


# The risk scorer is asked to list blockers "(or none)"; the stand-in model often writes
# that answer into the list ("None", "No legal or safety blockers were found ..."). In
# the Z28 evaluation that failed the risk gate for 4 of 44 ideas, 3 of them labelled GO.
_NO_BLOCKER = re.compile(
    r"^\W*(?:(?:none|n/?a|nothing)\W*"
    r"|no\b(?=.*\b(?:blockers?|problems?|issues?|concerns?|risks?)\b).*)$",
    re.IGNORECASE,
)


def real_blockers(blockers: list[str]) -> list[str]:
    """Blocker entries that name a problem, without "none" / "no blockers found"."""
    return [b for b in blockers if b.strip() and not _NO_BLOCKER.match(b.strip())]


def risk_gate(data: GateInput, rules: GateRules) -> GateResult:
    """No blocker flag (illegal, unsafe, needs data the team cannot get, ...)."""
    blockers = real_blockers(data.blockers)
    if blockers:
        return GateResult(False, "blocked by: " + "; ".join(blockers))
    return GateResult(True, "no blocker flags")


def duplicate_gate(data: GateInput, rules: GateRules) -> GateResult:
    """Not a copy of an existing product, unless it is clearly differentiated."""
    if data.duplicate_of is None:
        return GateResult(True, "no same-core-feature product found")
    override = rules.duplicate_differentiation_override
    diff = data.differentiation
    if diff is not None and diff >= override:
        return GateResult(
            True,
            f"similar to {data.duplicate_of} but differentiation {diff:g} >= {override:g}",
        )
    shown = "abstained" if diff is None else f"{diff:g}"
    return GateResult(
        False,
        f"duplicates {data.duplicate_of} (differentiation {shown}, needs >= {override:g})",
    )


Gate = Callable[[GateInput, GateRules], GateResult]

# (name on the Gates contract, check, verdict when it fails)
GATES: list[tuple[str, Gate, VerdictLabel]] = [
    ("evidence", evidence_gate, VerdictLabel.INSUFFICIENT_EVIDENCE),
    ("feasibility", feasibility_gate, VerdictLabel.NO_GO),
    ("risk", risk_gate, VerdictLabel.NO_GO),
    ("duplicate", duplicate_gate, VerdictLabel.NO_GO),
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
