"""Start Discover/Validate runs and follow them. The orchestrator does the work;
the gateway checks the user, records the run, and forwards."""

import logging
import uuid
from dataclasses import dataclass
from typing import Any

from gonogo_contracts import (
    MAX_IDEA_TEXT,
    ChallengeInput,
    DiscoverInput,
    RunAnswer,
    RunApproval,
    RunKind,
    RunState,
    RunStatus,
    StartRun,
    StudentProfile,
    ValidateInput,
    Verdict,
)

from ..clients.orchestrator import (
    OrchestratorClient,
    OrchestratorUnavailable,
    UpstreamRunNotFound,
)
from ..db import Profile, TraceIndex
from ..input_rail import clean_text
from ..repositories.ideas import IdeaRepository
from ..repositories.profiles import ProfileRepository
from ..repositories.runs import RunRepository
from ..schemas import ChallengeRequest, WhatIfRequest
from .ideas import IdeaNotFound, NoVerdictYet
from .profiles import FIELDS

logger = logging.getLogger(__name__)


class ProfileRequired(Exception):
    pass


class RunNotFound(Exception):
    pass


class NothingToApprove(Exception):
    """The run has no pending approval."""


class InvalidChange(ValueError):
    """The what-if option does not exist, or the new text would be too long."""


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
    version: int | None = None


def public_result(result: dict[str, Any], idea_id: uuid.UUID | None = None) -> dict[str, Any]:
    """What students see in RunStatus.result: the Verdict itself for runs that produce one
    (validate, what-if, challenge), as the contract says. The orchestrator wraps it with
    the bookkeeping the gateway needs to store it (idea version, profile version); that
    stays internal. Discover results pass through unchanged.
    """
    verdict = result.get("verdict")
    if not isinstance(verdict, dict):
        return result
    if idea_id is not None:
        # The orchestrator names the idea *version* in Verdict.idea_id; the UI uses the
        # verdict's idea_id for challenge and what-if (/ideas/{idea_id}/...), so give the
        # student the idea's own id, as history and compare do.
        verdict = {**verdict, "idea_id": str(idea_id)}
    return verdict


@dataclass(frozen=True)
class RunService:
    runs: RunRepository
    profiles: ProfileRepository
    ideas: IdeaRepository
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
                idea_version=version.version,
            )
        )
        return StartedRun(status, idea_id=idea.id, version=version.version)

    def start_challenge(
        self, user_id: uuid.UUID, idea_id: uuid.UUID, data: ChallengeRequest
    ) -> StartedRun:
        """Skeptic + critic re-check one claim of the verdict on this version."""
        profile, row = self._profile(user_id)
        idea = self.ideas.get_owned(user_id, idea_id)
        version = self.ideas.version(idea_id, data.version) if idea else None
        if idea is None or version is None:
            raise IdeaNotFound(str(idea_id))
        if version.id not in self.ideas.latest_verdicts([version.id]):
            raise NoVerdictYet(f"{idea_id} v{version.version}")
        challenge = ChallengeInput(
            dimension=data.dimension,
            claim=clean_text(data.claim, "claim"),
            evidence_ids=data.evidence_ids,
        )
        run_id = new_run_id()
        self.runs.add(run_id, user_id, RunKind.CHALLENGE.value, idea_id=idea.id)
        status = self.orchestrator.start(
            StartRun(
                run_id=run_id,
                kind=RunKind.CHALLENGE,
                user_id=str(user_id),
                profile=profile,
                profile_version=row.version,
                challenge=challenge,
                # The orchestrator re-runs validate on this version (scores from its step
                # cache) and judges the objection, so it needs the version's text.
                validate_input=ValidateInput(title=idea.title, text=version.text),
                idea_version_id=str(version.id),
                idea_version=version.version,
            )
        )
        return StartedRun(status, idea_id=idea.id, version=version.version)

    def start_whatif(
        self, user_id: uuid.UUID, idea_id: uuid.UUID, data: WhatIfRequest
    ) -> StartedRun:
        """Apply one change as a new idea version and re-validate it."""
        profile, row = self._profile(user_id)
        idea = self.ideas.get_owned(user_id, idea_id)
        base = self.ideas.version(idea_id, data.from_version) if idea else None
        if idea is None or base is None:
            raise IdeaNotFound(str(idea_id))
        change = self._resolve_change(base.id, data)
        text = f"{base.text}\n\nChange applied: {change}"
        if len(text) > MAX_IDEA_TEXT:
            raise InvalidChange(f"idea text would exceed {MAX_IDEA_TEXT} characters")
        new = self.ideas.add_version(idea, text, row.version)
        run_id = new_run_id()
        self.runs.add(run_id, user_id, RunKind.VALIDATE.value, idea_id=idea.id)
        status = self.orchestrator.start(
            StartRun(
                run_id=run_id,
                kind=RunKind.VALIDATE,
                user_id=str(user_id),
                profile=profile,
                profile_version=row.version,
                validate_input=ValidateInput(title=idea.title, text=text),
                idea_version_id=str(new.id),
                idea_version=new.version,
                parent_idea_version_id=str(base.id),
            )
        )
        return StartedRun(status, idea_id=idea.id, version=new.version)

    def _resolve_change(self, version_id: uuid.UUID, data: WhatIfRequest) -> str:
        if data.change is not None:
            return clean_text(data.change, "change")
        row = self.ideas.latest_verdicts([version_id]).get(version_id)
        if row is None:
            raise NoVerdictYet("no verdict to take a suggestion from")
        options = Verdict.model_validate(row.payload).what_would_make_go
        index = data.option if data.option is not None else -1  # schema guarantees one
        if not 0 <= index < len(options):
            raise InvalidChange(f"option {data.option} does not exist ({len(options)} given)")
        return options[index].change

    def owned(self, user_id: uuid.UUID, run_id: str) -> TraceIndex:
        row = self.runs.get_owned(run_id, user_id)
        if row is None:
            raise RunNotFound(run_id)
        return row

    def status(self, user_id: uuid.UUID, run_id: str) -> RunStatus:
        row = self.owned(user_id, run_id)
        status = self.orchestrator.status(run_id)
        self.runs.update_progress(row, index_status(status.state), status.spend_usd)
        if status.state == RunState.DONE and status.result:
            self._store_verdict(row, status.result)
            return status.model_copy(update={"result": public_result(status.result, row.idea_id)})
        return status

    def sync_unfinished(self, user_id: uuid.UUID, limit: int = 10) -> None:
        """Save verdicts of runs that finished while nobody polled them.

        A verdict was stored only when the run's status was fetched after it finished,
        so closing the tab mid-run lost it from history. Listing ideas calls this first.
        The orchestrator keeps run state for days, so a late check still finds it.
        """
        for row in self.runs.unfinished_with_idea(user_id, limit):
            try:
                status = self.orchestrator.status(row.run_id)
            except OrchestratorUnavailable:
                return  # history still loads; the next listing tries again
            except UpstreamRunNotFound:
                continue  # expired from the orchestrator: nothing left to save
            self.runs.update_progress(row, index_status(status.state), status.spend_usd)
            if status.state == RunState.DONE and status.result:
                self._store_verdict(row, status.result)

    def _store_verdict(self, row: TraceIndex, result: dict[str, Any]) -> None:
        """Save a finished run's verdict once, so history, compare and the verdict
        cache can serve it. Only for an idea version of this run's own idea.
        """
        if "verdict" not in result or self.runs.verdict_stored(row.run_id):
            return
        try:
            version_id = uuid.UUID(str(result["idea_version_id"]))
            profile_version = int(result["profile_version"])
            verdict = Verdict.model_validate(result["verdict"])
        except (KeyError, ValueError) as exc:
            logger.warning("unusable run result", extra={"run_id": row.run_id, "error": str(exc)})
            return
        version = self.runs.idea_version(version_id)
        if version is None or version.idea_id != row.idea_id:
            logger.warning("run result for a foreign idea version", extra={"run_id": row.run_id})
            return
        self.runs.add_verdict(version_id, row.run_id, profile_version, verdict)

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
