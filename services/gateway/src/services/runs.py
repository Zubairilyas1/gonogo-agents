"""Start Discover/Validate runs and follow them. The orchestrator does the work;
the gateway checks the user, records the run, and forwards."""

import uuid
from dataclasses import dataclass

from gonogo_contracts import (
    DiscoverInput,
    RunAnswer,
    RunApproval,
    RunKind,
    RunState,
    RunStatus,
    StartRun,
    StudentProfile,
    ValidateInput,
)

from ..clients.orchestrator import OrchestratorClient
from ..db import Profile, TraceIndex
from ..input_rail import clean_text
from ..repositories.profiles import ProfileRepository
from ..repositories.runs import RunRepository
from .profiles import FIELDS


class ProfileRequired(Exception):
    pass


class RunNotFound(Exception):
    pass


class NothingToApprove(Exception):
    """The run has no pending approval."""


# Orchestrator state -> traces_index.status
_INDEX_STATUS = {
    RunState.DONE: "ok",
    RunState.ERROR: "error",
    RunState.STOPPED_BUDGET: "stopped_budget",
    RunState.BLOCKED: "blocked",
}


def index_status(state: RunState) -> str:
    return _INDEX_STATUS.get(state, "running")


def new_run_id() -> str:
    return f"run_{uuid.uuid4().hex[:16]}"


@dataclass(frozen=True)
class StartedRun:
    status: RunStatus
    idea_id: uuid.UUID | None = None


@dataclass(frozen=True)
class RunService:
    runs: RunRepository
    profiles: ProfileRepository
    orchestrator: OrchestratorClient

    def _profile(self, user_id: uuid.UUID) -> tuple[StudentProfile, Profile]:
        row = self.profiles.get(user_id)
        if row is None:
            raise ProfileRequired(str(user_id))
        contract = StudentProfile(
            user_id=str(user_id), **{name: getattr(row, name) for name in FIELDS}
        )
        return contract, row

    def start_discover(self, user_id: uuid.UUID, data: DiscoverInput) -> StartedRun:
        profile, row = self._profile(user_id)
        niche = clean_text(data.niche, "niche") if data.niche else None
        run_id = new_run_id()
        self.runs.add(run_id, user_id, RunKind.DISCOVER.value)
        status = self.orchestrator.start(
            StartRun(
                run_id=run_id,
                kind=RunKind.DISCOVER,
                user_id=str(user_id),
                profile=profile,
                profile_version=row.version,
                discover=DiscoverInput(niche=niche, count=data.count),
            )
        )
        return StartedRun(status)

    def start_validate(self, user_id: uuid.UUID, data: ValidateInput) -> StartedRun:
        profile, row = self._profile(user_id)
        clean = ValidateInput(
            title=clean_text(data.title, "title"), text=clean_text(data.text, "text")
        )
        idea, version = self.runs.add_idea(user_id, clean.title, clean.text, row.version)
        run_id = new_run_id()
        self.runs.add(run_id, user_id, RunKind.VALIDATE.value, idea_id=idea.id)
        status = self.orchestrator.start(
            StartRun(
                run_id=run_id,
                kind=RunKind.VALIDATE,
                user_id=str(user_id),
                profile=profile,
                profile_version=row.version,
                validate_input=clean,
                idea_version_id=str(version.id),
            )
        )
        return StartedRun(status, idea_id=idea.id)

    def owned(self, user_id: uuid.UUID, run_id: str) -> TraceIndex:
        row = self.runs.get_owned(run_id, user_id)
        if row is None:
            raise RunNotFound(run_id)
        return row

    def status(self, user_id: uuid.UUID, run_id: str) -> RunStatus:
        row = self.owned(user_id, run_id)
        status = self.orchestrator.status(run_id)
        self.runs.update_progress(row, index_status(status.state), status.spend_usd)
        return status

    def answer(self, user_id: uuid.UUID, run_id: str, answer: RunAnswer) -> RunStatus:
        self.owned(user_id, run_id)
        return self.orchestrator.answer(run_id, RunAnswer(text=clean_text(answer.text, "answer")))

    def approve(self, user_id: uuid.UUID, run_id: str, approval: RunApproval) -> RunStatus:
        """Approve or decline the pending expensive step, and keep the decision on record."""
        self.owned(user_id, run_id)
        pending = self.orchestrator.status(run_id).approval
        if pending is None:
            raise NothingToApprove(run_id)
        status = self.orchestrator.approve(run_id, approval)
        self.runs.add_approval(
            run_id, user_id, pending.action, pending.estimated_cost_usd, approval.approve
        )
        return status
