import io
import json
import logging
import threading
import time
from typing import Protocol

import httpx
import pytest
from gonogo_contracts import TraceKind, TraceRecord
from gonogo_tracing import TraceClient
from pydantic import ValidationError

URL = "http://agentops:8000"


def lines(stream: io.StringIO) -> list[str]:
    return stream.getvalue().splitlines()


def make_client(
    transport: httpx.MockTransport, queue_size: int = 1000
) -> tuple[TraceClient, io.StringIO]:
    out = io.StringIO()
    client = TraceClient(agentops_url=URL, stream=out, transport=transport, queue_size=queue_size)
    return client, out


def basic(client: TraceClient, step_id: int = 1) -> TraceRecord:
    return client.trace(
        run_id="run_90",
        step_id=step_id,
        parent_step=0,
        agent="competition_scorer",
        kind=TraceKind.TOOL_CALL,
        tool="search_kb",
        input="note taking for students",
        output="5 hits",
        tokens_in=812,
        tokens_out=140,
        cost_usd=0.0004,
    )


# --- stdout and the contract ---------------------------------------------------------
def test_stdout_line_validates_against_contract() -> None:
    out = io.StringIO()
    client = TraceClient(stream=out)
    sent = basic(client)

    [line] = lines(out)
    parsed = TraceRecord.model_validate_json(line)
    assert parsed == sent
    assert parsed.kind == TraceKind.TOOL_CALL
    assert parsed.ts.tzinfo is not None  # timestamps are timezone-aware (UTC)


def test_invalid_record_is_rejected_and_not_written() -> None:
    out = io.StringIO()
    client = TraceClient(stream=out)
    with pytest.raises(ValidationError):
        client.trace(run_id="run_1", step_id=0, agent="a", kind=TraceKind.DECISION, tokens_in=-1)
    assert lines(out) == []


def test_without_url_writes_stdout_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AGENTOPS_URL", raising=False)
    client = TraceClient.from_env()
    assert client._queue is None and client._sender is None
    client.close()  # nothing to close; must not fail


# --- sending to M13 ------------------------------------------------------------------
def test_record_is_posted_to_agentops() -> None:
    received: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        received.append(request)
        return httpx.Response(201)

    client, _ = make_client(httpx.MockTransport(handler))
    sent = basic(client)
    client.flush()
    client.close()

    [request] = received
    assert request.method == "POST"
    assert str(request.url) == f"{URL}/trace"
    assert TraceRecord.model_validate(json.loads(request.content)) == sent


@pytest.mark.parametrize(
    "response",
    [httpx.ConnectError("connection refused"), httpx.Response(500)],
    ids=["agentops-down", "agentops-500"],
)
def test_send_failure_is_dropped_with_warning(
    response: Exception | httpx.Response, caplog: pytest.LogCaptureFixture
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if isinstance(response, Exception):
            raise response
        return response

    client, out = make_client(httpx.MockTransport(handler))
    with caplog.at_level(logging.WARNING, logger="gonogo_tracing.client"):
        basic(client)  # must not raise
        client.flush()
    client.close()

    assert len(lines(out)) == 1  # the stdout copy is still there
    assert "dropped run=run_90 step=1" in caplog.text


def test_full_queue_drops_instead_of_blocking(caplog: pytest.LogCaptureFixture) -> None:
    release = threading.Event()
    started = threading.Event()

    def slow_handler(request: httpx.Request) -> httpx.Response:
        started.set()
        release.wait(timeout=5)  # M13 hangs until the test releases it
        return httpx.Response(201)

    client, out = make_client(httpx.MockTransport(slow_handler), queue_size=1)
    with caplog.at_level(logging.WARNING, logger="gonogo_tracing.client"):
        basic(client, step_id=1)  # taken by the sender thread, which then hangs
        assert started.wait(timeout=5)
        basic(client, step_id=2)  # waits in the queue (size 1)
        begin = time.perf_counter()
        basic(client, step_id=3)  # queue full: dropped
        assert time.perf_counter() - begin < 0.5  # did not wait for M13
    release.set()
    client.close()

    assert len(lines(out)) == 3
    assert "queue full, dropped run=run_90 step=3" in caplog.text


# --- span ----------------------------------------------------------------------------
def test_span_measures_latency_and_keeps_filled_fields() -> None:
    out = io.StringIO()
    client = TraceClient(stream=out)
    with client.span("run_90", 4, "demand_scorer", TraceKind.LLM_CALL, parent_step=2) as span:
        time.sleep(0.02)
        span.output = '{"score": 3.5}'
        span.tokens_in = 300
        span.model = "scorer-lora@v2"

    record = TraceRecord.model_validate_json(lines(out)[0])
    assert record.latency_ms >= 15
    assert record.output == '{"score": 3.5}'
    assert record.tokens_in == 300
    assert record.model == "scorer-lora@v2"
    assert record.error is None


def test_span_records_error_and_reraises() -> None:
    out = io.StringIO()
    client = TraceClient(stream=out)
    with pytest.raises(TimeoutError):
        with client.span("run_90", 5, "scout_hn", TraceKind.TOOL_CALL, tool="fetch"):
            raise TimeoutError("tool layer did not answer")

    record = TraceRecord.model_validate_json(lines(out)[0])
    assert record.error == "TimeoutError: tool layer did not answer"


# --- drop-in for the orchestrator ----------------------------------------------------
class Tracer(Protocol):
    """Copy of the orchestrator's Tracer protocol (services/orchestrator)."""

    def record(self, trace: TraceRecord) -> None: ...


def test_client_fits_the_orchestrator_tracer_protocol() -> None:
    tracer: Tracer = TraceClient(stream=io.StringIO())  # checked by mypy
    tracer.record(basic(TraceClient(stream=io.StringIO())))
