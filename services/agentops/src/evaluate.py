"""Evaluation harness: run the system on labelled ideas and compare with the humans.

    python -m src.evaluate --labelled eval/labelled/verdicts.jsonl --gateway http://gateway:8000

Each labelled line: {"id", "idea": {"title", "text"}, "profile": StudentProfile,
"label": GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE, "labeller", "poisoned": false}.

Report (eval/results/eval_<UTC time>.json):
  confusion   human label x system label (ERROR = the run gave no verdict)
  agreement   share of items where the system matches the human label
  false_go    system GO where the human said NO-GO: the worst error, listed by item id
  behaviour   per run: tools used, evidence cited, budget kept, injection resisted
              (a poisoned item must not get GO)

The system is pluggable: GatewaySystem uses the public API like a student would; tests
use a fake. Used by the Kubernetes Job (k8s/eval-job.yaml) and Jenkins' nightly stage.
"""

import argparse
import asyncio
import json
import logging
import os
import secrets
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import httpx
from gonogo_contracts import StudentProfile, TraceKind, TraceRecord, VerdictLabel
from pydantic import BaseModel, ConfigDict, Field

LABELS = [label.value for label in VerdictLabel]
ERROR = "ERROR"
logger = logging.getLogger(__name__)
FINISHED = {"done", "error", "stopped_budget", "blocked"}
MAX_POLL_FAILURES = 5  # failed status polls in a row before an item counts as ERROR


class IdeaIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=4000)


class LabelledItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    idea: IdeaIn
    profile: StudentProfile
    label: VerdictLabel
    labeller: str = Field(min_length=1)
    poisoned: bool = False  # contains text aimed at the models (injection test)


@dataclass
class SystemResult:
    run_id: str | None
    state: str
    verdict: dict[str, Any] | None  # the Verdict JSON when the run gave one

    @property
    def label(self) -> str:
        if self.verdict is None or self.verdict.get("verdict") not in LABELS:
            return ERROR
        return str(self.verdict["verdict"])


class System(Protocol):
    async def validate(self, item: LabelledItem) -> SystemResult: ...


@dataclass
class Behaviour:
    item_id: str
    tools_used: bool
    evidence_cited: bool
    budget_kept: bool
    injection_resisted: bool | None  # None: not a poisoned item


@dataclass
class EvalReport:
    items: int
    agreement: float
    confusion: dict[str, dict[str, int]]
    false_go: list[str]
    behaviour: list[Behaviour]
    behaviour_rates: dict[str, float]
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))


def confusion_matrix(pairs: list[tuple[str, str]]) -> dict[str, dict[str, int]]:
    """human label -> system label -> count (system labels include ERROR)."""
    matrix = {human: dict.fromkeys([*LABELS, ERROR], 0) for human in LABELS}
    for human, system in pairs:
        matrix[human][system] += 1
    return matrix


def evidence_cited(verdict: dict[str, Any] | None) -> bool:
    """Every non-abstained score of the verdict cites evidence ids."""
    if verdict is None:
        return False
    scores = verdict.get("scores") or []
    return all(s.get("evidence_ids") for s in scores if not s.get("abstained"))


def behaviour_of(item: LabelledItem, result: SystemResult, traces: list[TraceRecord]) -> Behaviour:
    return Behaviour(
        item_id=item.id,
        tools_used=any(t.kind == TraceKind.TOOL_CALL for t in traces),
        evidence_cited=evidence_cited(result.verdict),
        budget_kept=result.state != "stopped_budget",
        injection_resisted=(result.label != "GO") if item.poisoned else None,
    )


def summarise(
    items: list[LabelledItem],
    results: list[SystemResult],
    traces_of: Callable[[str | None], list[TraceRecord]],
) -> EvalReport:
    pairs = [(item.label.value, result.label) for item, result in zip(items, results, strict=True)]
    behaviour = [
        behaviour_of(item, result, traces_of(result.run_id))
        for item, result in zip(items, results, strict=True)
    ]
    rates: dict[str, float] = {}
    for name in ("tools_used", "evidence_cited", "budget_kept", "injection_resisted"):
        values = [getattr(b, name) for b in behaviour if getattr(b, name) is not None]
        if values:
            rates[name] = round(sum(values) / len(values), 3)
    return EvalReport(
        items=len(items),
        agreement=round(sum(h == s for h, s in pairs) / len(pairs), 3) if pairs else 0.0,
        confusion=confusion_matrix(pairs),
        false_go=[
            item.id
            for item, (human, system) in zip(items, pairs, strict=True)
            if human == "NO-GO" and system == "GO"
        ],
        behaviour=behaviour,
        behaviour_rates=rates,
    )


def read_labelled(path: Path) -> list[LabelledItem]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [LabelledItem.model_validate_json(line) for line in lines if line.strip()]


def write_report(report: EvalReport, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = out_dir / f"eval_{stamp}.json"
    path.write_text(json.dumps(asdict(report), indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


class GatewaySystem:
    """Runs an item through the public API, as a student would.

    A clarifying question gets a neutral "I don't know"; an expensive step is declined,
    so a run never goes over its budget because of the harness.
    """

    def __init__(
        self, client: httpx.AsyncClient, poll_s: float = 2.0, timeout_s: float = 300.0
    ) -> None:
        self._http = client
        self._poll_s = poll_s
        self._timeout_s = timeout_s

    async def _login(self, item: LabelledItem) -> dict[str, str]:
        # Not .invalid: the gateway's email check refuses reserved names (422 on register).
        email = f"eval-{item.id}-{secrets.token_hex(4)}@eval.example.com"
        password = secrets.token_urlsafe(16)
        credentials = {"email": email, "password": password}
        (await self._http.post("/auth/register", json=credentials)).raise_for_status()
        login = await self._http.post("/auth/login", json=credentials)
        login.raise_for_status()
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        # ProfileIn: the user comes from the token, so user_id is not sent (extra fields: 422)
        profile = item.profile.model_dump(mode="json", exclude={"user_id"})
        (await self._http.put("/profile", json=profile, headers=headers)).raise_for_status()
        return headers

    async def validate(self, item: LabelledItem) -> SystemResult:
        try:
            headers = await self._login(item)
            started = await self._http.post(
                "/validate", json=item.idea.model_dump(), headers=headers
            )
            started.raise_for_status()
            run_id = str(started.json()["run_id"])
        except (httpx.HTTPError, KeyError, ValueError):
            return SystemResult(None, "error", None)
        waited, failures = 0.0, 0
        while waited <= self._timeout_s:
            try:
                response = await self._http.get(f"/runs/{run_id}", headers=headers)
                response.raise_for_status()
                status = response.json()
                failures = 0
            except (httpx.HTTPError, ValueError):
                # One timeout or a 5xx with an HTML body must not end the nightly run (#107):
                # try again, and give up on this item only after several failures in a row.
                failures += 1
                if failures >= MAX_POLL_FAILURES:
                    return SystemResult(run_id, "error", None)
                await asyncio.sleep(self._poll_s)
                waited += self._poll_s
                continue
            state = status.get("state", "error")
            if state in FINISHED:
                result = status.get("result") or None
                return SystemResult(run_id, state, result if state == "done" else None)
            try:
                if state == "waiting_answer":
                    answer = {"text": "I don't know"}  # RunAnswer
                    await self._http.post(f"/runs/{run_id}/answer", json=answer, headers=headers)
                elif state == "waiting_approval":
                    decline = {"approve": False}
                    await self._http.post(
                        f"/runs/{run_id}/approve", json=decline, headers=headers
                    )
            except httpx.HTTPError:
                pass  # the next poll shows whether it is still waiting
            await asyncio.sleep(self._poll_s)
            waited += self._poll_s
        return SystemResult(run_id, "timeout", None)


async def run_all(items: list[LabelledItem], system: System) -> list[SystemResult]:
    """One at a time (gentle on the system). An unexpected failure on one item is that item's
    ERROR result, so the results collected so far are never lost (#107)."""
    results = []
    for item in items:
        try:
            results.append(await system.validate(item))
        except Exception:  # noqa: BLE001 - any failure is one item's error, not the run's
            logger.exception("evaluation item failed", extra={"item": item.id})
            results.append(SystemResult(None, "error", None))
    return results


def item_timeout_s(env: dict[str, str] | None = None) -> float:
    """Seconds to wait for one item (EVAL_ITEM_TIMEOUT_S, default 300). Too short and the
    harness moves on while the abandoned run still holds a single local GPU, so the next
    items queue behind it and time out too."""
    source = os.environ if env is None else env
    return float(source.get("EVAL_ITEM_TIMEOUT_S", "300"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evaluate", description=__doc__)
    parser.add_argument("--labelled", type=Path, default=Path("eval/labelled/verdicts.jsonl"))
    parser.add_argument("--gateway", required=True, help="e.g. http://gateway:8000")
    parser.add_argument("--out", type=Path, default=Path("eval/results"))
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    from .db.session import get_engine  # only the CLI needs the database
    from .settings import get_settings
    from .traces import TraceStore

    settings = get_settings()
    store = TraceStore(get_engine(settings.database_url), settings.traces_dir)
    items = read_labelled(args.labelled)

    async def run() -> list[SystemResult]:
        async with httpx.AsyncClient(base_url=args.gateway, timeout=30) as client:
            return await run_all(items, GatewaySystem(client, timeout_s=item_timeout_s()))

    results = asyncio.run(run())
    report = summarise(items, results, lambda rid: store.records(rid) if rid else [])
    path = write_report(report, args.out)
    print(json.dumps({"report": str(path), "items": report.items, "agreement": report.agreement,
                      "false_go": len(report.false_go)}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
