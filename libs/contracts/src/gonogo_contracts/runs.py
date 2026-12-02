"""Run contracts (M1 gateway <-> M3 orchestrator): start a run, read it, stream it.

A run is one Discover, Validate or Challenge workflow (a what-if is a Validate run
on a new idea version). The gateway starts it, the orchestrator
executes it and emits RunEvents; the UI watches them live (U3) and answers
questions (U4) or approves expensive steps (U5).
"""

import re
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field, model_validator

from .common import EVIDENCE_ID_PATTERN, Contract, Dimension
from .profile import StudentProfile

# Generous for an idea description, small enough to keep prompts and costs bounded.
MAX_IDEA_TEXT = 4000


class RunKind(StrEnum):
    DISCOVER = "discover"
    VALIDATE = "validate"
    CHALLENGE = "challenge"  # Skeptic + critic re-check one claim of a verdict


class RunState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    WAITING_ANSWER = "waiting_answer"  # a clarifying question is open (U4)
    WAITING_APPROVAL = "waiting_approval"  # an expensive step needs a yes/no (U5)
    DONE = "done"
    ERROR = "error"
    STOPPED_BUDGET = "stopped_budget"
    BLOCKED = "blocked"  # stopped by a guardrail

    @property
    def finished(self) -> bool:
        return self in {
            RunState.DONE,
            RunState.ERROR,
            RunState.STOPPED_BUDGET,
            RunState.BLOCKED,
        }


class DiscoverInput(Contract):
    niche: str | None = Field(default=None, max_length=200, examples=["edtech for students"])
    count: int = Field(default=5, ge=1, le=20, description="How many ideas to return")


class ValidateInput(Contract):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=MAX_IDEA_TEXT)


class ChallengeInput(Contract):
    """A claim on a verdict card the student disputes (Description 5.3, Challenge)."""

    dimension: Dimension
    claim: str = Field(min_length=1, max_length=500)
    evidence_ids: list[str] = Field(
        default_factory=list, description="Evidence the claim rests on, if known"
    )

    @model_validator(mode="after")
    def _ids_valid(self) -> "ChallengeInput":
        for eid in self.evidence_ids:
            if re.fullmatch(EVIDENCE_ID_PATTERN, eid) is None:
                raise ValueError(f"invalid evidence id: {eid}")
        return self


class StartRun(Contract):
    """Gateway -> orchestrator: POST /runs."""

    run_id: str = Field(min_length=1)
    kind: RunKind
    user_id: str = Field(min_length=1)
    profile: StudentProfile
    profile_version: int = Field(ge=1)
    discover: DiscoverInput | None = None
    validate_input: ValidateInput | None = None
    challenge: ChallengeInput | None = None
    idea_version_id: str | None = Field(
        default=None, description="Set for validate and challenge runs"
    )
    idea_version: int | None = Field(default=None, ge=1, description="Version number (1, 2, ...)")
    parent_idea_version_id: str | None = Field(
        default=None,
        description="What-if: the version this was derived from (reuse unchanged work)",
    )

    @model_validator(mode="after")
    def _input_matches_kind(self) -> "StartRun":
        if self.kind == RunKind.DISCOVER and self.discover is None:
            raise ValueError("discover runs need discover input")
        if self.kind == RunKind.VALIDATE and (
            self.validate_input is None or self.idea_version_id is None
        ):
            raise ValueError("validate runs need validate input and idea_version_id")
        if self.kind == RunKind.CHALLENGE and (
            self.challenge is None or self.idea_version_id is None
        ):
            raise ValueError("challenge runs need challenge input and idea_version_id")
        return self


class PendingApproval(Contract):
    action: str = Field(min_length=1, examples=["deep search: 40 more pages"])
    estimated_cost_usd: float = Field(ge=0)


class RunStatus(Contract):
    """GET /runs/{id}: where a run is and, when done, its result."""

    run_id: str
    kind: RunKind
    state: RunState
    created_at: datetime
    spend_usd: float = Field(default=0.0, ge=0)
    question: str | None = None
    approval: PendingApproval | None = None
    result: dict[str, Any] | None = Field(
        default=None, description="Discover: ranked ideas; validate: the Verdict"
    )
    error: str | None = None


class RunEventType(StrEnum):
    AGENT_STARTED = "agent_started"
    TOOL_CALL = "tool_call"
    LLM_CALL = "llm_call"
    QUESTION = "question"
    APPROVAL_NEEDED = "approval_needed"
    SPEND = "spend"
    RESULT = "result"
    ERROR = "error"
    DONE = "done"


class RunEvent(Contract):
    """One live progress event (sent over SSE with id = seq)."""

    run_id: str
    seq: int = Field(ge=0, description="Increasing per run; used to resume a stream")
    type: RunEventType
    agent: str | None = Field(default=None, examples=["competition_scorer"])
    message: str = ""
    data: dict[str, Any] = Field(default_factory=dict)
    spend_usd_total: float = Field(default=0.0, ge=0)
    ts: datetime


class RunAnswer(Contract):
    text: str = Field(min_length=1, max_length=1000)


class RunApproval(Contract):
    approve: bool
