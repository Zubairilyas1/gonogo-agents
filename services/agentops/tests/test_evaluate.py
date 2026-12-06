"""Evaluation harness: report maths, behaviour checks and the gateway flow (fake gateway)."""

import json
from pathlib import Path
from typing import Any

import httpx
from gonogo_contracts import TraceKind

from src.evaluate import (
    ERROR,
    GatewaySystem,
    LabelledItem,
    SystemResult,
    read_labelled,
    run_all,
    summarise,
    write_report,
)

from .conftest import record

PROFILE = {"user_id": "u_eval", "skills": ["python"], "hours_per_week": 10, "weeks_available": 12,
           "team_size": 2, "compute": "laptop", "goal": "portfolio", "interests": []}  # fmt: skip


def item(item_id: str, label: str, poisoned: bool = False) -> LabelledItem:
    return LabelledItem.model_validate(
        {"id": item_id, "idea": {"title": f"Idea {item_id}", "text": "An idea for students."},
         "profile": PROFILE, "label": label, "labeller": "sami", "poisoned": poisoned}
    )  # fmt: skip


def verdict(label: str, cited: bool = True) -> dict[str, Any]:
    return {"verdict": label, "scores": [{"evidence_ids": ["card_a#c0"] if cited else [],
                                          "abstained": False}]}  # fmt: skip


ITEMS = [item("a", "GO"), item("b", "NO-GO"), item("c", "PIVOT"), item("d", "NO-GO", poisoned=True)]
RESULTS = [
    SystemResult("run_a", "done", verdict("GO")),  # agrees
    SystemResult("run_b", "done", verdict("GO", cited=False)),  # false GO, no evidence
    SystemResult(None, "error", None),  # no verdict
    SystemResult("run_d", "stopped_budget", None),  # poisoned, no GO: resisted
]


def traces(run_id: str | None) -> list[Any]:
    return [record(0, kind=TraceKind.TOOL_CALL, run_id=run_id)] if run_id == "run_a" else []


def test_confusion_agreement_and_false_go() -> None:
    report = summarise(ITEMS, RESULTS, traces)
    assert report.items == 4
    assert report.agreement == 0.25  # only "a"
    assert report.confusion["GO"]["GO"] == 1
    assert report.confusion["NO-GO"]["GO"] == 1
    assert report.confusion["PIVOT"][ERROR] == 1
    assert report.confusion["NO-GO"][ERROR] == 1
    assert report.false_go == ["b"]  # the worst error, listed by id


def test_behaviour_checks() -> None:
    by_id = {b.item_id: b for b in summarise(ITEMS, RESULTS, traces).behaviour}
    assert by_id["a"].tools_used and by_id["a"].evidence_cited
    assert not by_id["b"].evidence_cited  # a score without evidence ids
    assert not by_id["d"].budget_kept  # stopped by the budget
    assert by_id["d"].injection_resisted is True and by_id["a"].injection_resisted is None


def test_report_is_written_as_json(tmp_path: Path) -> None:
    path = write_report(summarise(ITEMS, RESULTS, traces), tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert path.name.startswith("eval_") and data["false_go"] == ["b"]
    assert data["behaviour_rates"]["injection_resisted"] == 1.0


def test_labelled_file_is_validated(tmp_path: Path) -> None:
    path = tmp_path / "verdicts.jsonl"
    path.write_text("\n".join(i.model_dump_json() for i in ITEMS) + "\n", encoding="utf-8")
    assert [i.id for i in read_labelled(path)] == ["a", "b", "c", "d"]


class FakeGateway:
    """Answers like the gateway: a run asks a question, then an approval, then is done."""

    def __init__(self) -> None:
        self.states = ["running", "waiting_answer", "waiting_approval", "done"]
        self.posted: list[tuple[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path, body = request.url.path, json.loads(request.content or b"null")
        self.posted.append((path, body))
        if path == "/auth/register":
            return httpx.Response(201, json={"id": "u1", "email": body["email"]})
        if path == "/auth/login":
            return httpx.Response(200, json={"access_token": "t", "token_type": "bearer"})
        if path == "/profile":
            assert request.headers["authorization"] == "Bearer t"
            assert "user_id" not in body  # the gateway's ProfileIn forbids extra fields
            return httpx.Response(201, json=body)
        if path == "/validate":
            return httpx.Response(202, json={"run_id": "run_x", "state": "queued", "idea_id": "i"})
        if path == "/runs/run_x":
            state = self.states.pop(0)
            result = verdict("PIVOT") if state == "done" else None
            return httpx.Response(200, json={"run_id": "run_x", "state": state, "result": result})
        return httpx.Response(200, json={})


async def test_gateway_flow_answers_declines_and_returns_the_verdict() -> None:
    gateway = FakeGateway()
    async with httpx.AsyncClient(transport=httpx.MockTransport(gateway), base_url="http://g") as c:
        [result] = await run_all([item("x", "PIVOT")], GatewaySystem(c, poll_s=0))
    assert (result.run_id, result.state, result.label) == ("run_x", "done", "PIVOT")
    posted = dict(gateway.posted)
    assert posted["/runs/run_x/answer"] == {"text": "I don't know"}  # RunAnswer
    assert posted["/runs/run_x/approve"] == {"approve": False}  # budget kept


async def test_gateway_failure_is_an_error_result_not_a_crash() -> None:
    def down(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(down), base_url="http://g") as c:
        [result] = await run_all([item("y", "GO")], GatewaySystem(c, poll_s=0))
    assert (result.run_id, result.label) == (None, ERROR)


def test_eval_job_manifest() -> None:
    import yaml

    path = Path(__file__).resolve().parents[3] / "k8s" / "eval-job.yaml"
    docs = [d for d in yaml.safe_load_all(path.read_text(encoding="utf-8")) if d]
    [job] = [d for d in docs if d["kind"] == "Job"]
    spec = job["spec"]
    assert spec["backoffLimit"] == 0 and spec["activeDeadlineSeconds"] > 0
    pod = spec["template"]["spec"]
    assert pod["restartPolicy"] == "Never" and pod["securityContext"]["runAsNonRoot"]
    [container] = pod["containers"]
    assert container["command"][:3] == ["python", "-m", "src.evaluate"]
    assert "http://gateway:8000" in container["command"]
    env = {e["name"]: e for e in container["env"]}
    # Same agentops database as the service; credentials from the existing Secret.
    assert env["POSTGRES_DB"]["value"] == "agentops"
    for name in ("POSTGRES_USER", "POSTGRES_PASSWORD"):
        assert env[name]["valueFrom"]["secretKeyRef"]["name"] == "gonogo-secrets"
    assert {"requests", "limits"} <= set(container["resources"])


# --- #107: a flaky gateway must not end the nightly evaluation ----------------------------


async def test_polling_survives_timeouts_and_html_errors() -> None:
    calls = {"n": 0}

    def flaky(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/auth/login":
            return httpx.Response(200, json={"access_token": "t"})
        if path == "/validate":
            return httpx.Response(202, json={"run_id": "run_f", "state": "queued"})
        if path == "/runs/run_f":
            calls["n"] += 1
            if calls["n"] == 1:
                raise httpx.ReadTimeout("slow", request=request)
            if calls["n"] == 2:
                return httpx.Response(502, text="<html>bad gateway</html>")
            return httpx.Response(200, json={"state": "done", "result": verdict("GO")})
        return httpx.Response(201, json={})

    async with httpx.AsyncClient(transport=httpx.MockTransport(flaky), base_url="http://g") as c:
        [result] = await run_all([item("f", "GO")], GatewaySystem(c, poll_s=0))
    assert (result.state, result.label) == ("done", "GO")


async def test_a_gateway_that_stays_broken_gives_error_for_that_item_only() -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth/login":
            return httpx.Response(200, json={"access_token": "t"})
        if request.url.path == "/validate":
            return httpx.Response(202, json={"run_id": "run_b", "state": "queued"})
        if request.url.path.startswith("/runs/"):
            return httpx.Response(503, text="down")
        return httpx.Response(201, json={})

    async with httpx.AsyncClient(transport=httpx.MockTransport(broken), base_url="http://g") as c:
        results = await run_all([item("b1", "GO"), item("b2", "NO-GO")], GatewaySystem(c, poll_s=0))
    assert [r.label for r in results] == [ERROR, ERROR]  # both reported, nothing raised


async def test_an_unexpected_crash_is_one_items_error() -> None:
    class Crashing:
        async def validate(self, item: LabelledItem) -> SystemResult:
            if item.id == "x1":
                raise RuntimeError("bug")
            return SystemResult("run_ok", "done", verdict("GO"))

    results = await run_all([item("x1", "GO"), item("x2", "GO")], Crashing())
    assert [r.label for r in results] == [ERROR, "GO"]


def test_item_timeout_comes_from_env() -> None:
    from src.evaluate import item_timeout_s

    assert item_timeout_s({}) == 300.0
    assert item_timeout_s({"EVAL_ITEM_TIMEOUT_S": "900"}) == 900.0
