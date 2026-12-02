"""TraceClient: write every TraceRecord to stdout and send it to M13 (AgentOps).

- stdout: one JSON line per record, written immediately (kubectl logs shows it).
- M13: POST /trace from a background thread, so callers never wait for the network.
  If M13 is down or slow, the record is dropped with a warning; tracing must never
  break or slow down the agent that is being traced.

`record()` matches the orchestrator's `Tracer` protocol, so this client can replace
its temporary JSON-lines tracer without other changes.
"""

import logging
import os
import queue
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TextIO

import httpx
from gonogo_contracts import TraceKind, TraceRecord

logger = logging.getLogger(__name__)

ENV_URL = "AGENTOPS_URL"  # service map, Appendix C
DEFAULT_TIMEOUT_S = 2.0
DEFAULT_QUEUE_SIZE = 1000


@dataclass
class Span:
    """What the caller fills in while a traced step runs (see TraceClient.span)."""

    output: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    retries: int = 0
    model: str | None = None
    cache_hit: bool = False
    fallback: bool = False
    error: str | None = None


class TraceClient:
    def __init__(
        self,
        agentops_url: str | None = None,
        stream: TextIO | None = None,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        queue_size: int = DEFAULT_QUEUE_SIZE,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._stream = stream if stream is not None else sys.stdout
        self._write_lock = threading.Lock()  # one whole line at a time, never interleaved
        self._queue: queue.Queue[TraceRecord | None] | None = None
        self._sender: threading.Thread | None = None
        self._http: httpx.Client | None = None
        if agentops_url:
            self._url = agentops_url.rstrip("/") + "/trace"
            self._http = httpx.Client(timeout=timeout_s, transport=transport)
            self._queue = queue.Queue(maxsize=queue_size)
            self._sender = threading.Thread(
                target=self._send_loop, name="trace-sender", daemon=True
            )
            self._sender.start()

    @classmethod
    def from_env(cls) -> "TraceClient":
        """Send to $AGENTOPS_URL if it is set, otherwise stdout only."""
        return cls(agentops_url=os.environ.get(ENV_URL) or None)

    # --- writing records ---------------------------------------------------------------
    def record(self, trace: TraceRecord) -> None:
        """Write one record to stdout and queue it for M13. Never blocks, never raises."""
        with self._write_lock:
            self._stream.write(trace.model_dump_json() + "\n")
            self._stream.flush()
        if self._queue is None:
            return
        try:
            self._queue.put_nowait(trace)
        except queue.Full:
            logger.warning("trace queue full, dropped run=%s step=%s", trace.run_id, trace.step_id)

    def trace(
        self,
        run_id: str,
        step_id: int,
        agent: str,
        kind: TraceKind,
        parent_step: int | None = None,
        tool: str | None = None,
        input: str = "",
        output: str = "",
        tokens_in: int = 0,
        tokens_out: int = 0,
        cost_usd: float = 0.0,
        latency_ms: float = 0.0,
        retries: int = 0,
        model: str | None = None,
        cache_hit: bool = False,
        fallback: bool = False,
        error: str | None = None,
    ) -> TraceRecord:
        """Build a TraceRecord (validated by the contract, ts = now) and record it."""
        trace = TraceRecord(
            run_id=run_id,
            step_id=step_id,
            parent_step=parent_step,
            agent=agent,
            kind=kind,
            tool=tool,
            input=input,
            output=output,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
            retries=retries,
            model=model,
            cache_hit=cache_hit,
            fallback=fallback,
            error=error,
            ts=datetime.now(UTC),
        )
        self.record(trace)
        return trace

    @contextmanager
    def span(
        self,
        run_id: str,
        step_id: int,
        agent: str,
        kind: TraceKind,
        parent_step: int | None = None,
        tool: str | None = None,
        input: str = "",
    ) -> Iterator[Span]:
        """Trace a block of code; latency_ms is measured, exceptions are recorded.

            with tracer.span("run_90", 12, "competition_scorer", TraceKind.TOOL_CALL,
                             tool="search_kb", input=query) as span:
                hits = search(query)
                span.output = f"{len(hits)} hits"

        An exception inside the block is written to the record's `error` and re-raised.
        """
        span = Span()
        start = time.perf_counter()  # monotonic: unaffected by clock changes
        try:
            yield span
        except Exception as exc:
            span.error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            latency_ms = (time.perf_counter() - start) * 1000
            self.trace(
                run_id=run_id,
                step_id=step_id,
                agent=agent,
                kind=kind,
                parent_step=parent_step,
                tool=tool,
                input=input,
                output=span.output,
                tokens_in=span.tokens_in,
                tokens_out=span.tokens_out,
                cost_usd=span.cost_usd,
                latency_ms=round(latency_ms, 3),
                retries=span.retries,
                model=span.model,
                cache_hit=span.cache_hit,
                fallback=span.fallback,
                error=span.error,
            )

    # --- sending to M13 ----------------------------------------------------------------
    def _send_loop(self) -> None:
        assert self._queue is not None and self._http is not None
        while True:
            trace = self._queue.get()
            try:
                if trace is None:  # sent by close(): stop the thread
                    return
                self._post(trace)
            finally:
                self._queue.task_done()

    def _post(self, trace: TraceRecord) -> None:
        assert self._http is not None
        try:
            response = self._http.post(self._url, json=trace.model_dump(mode="json"))
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.warning(
                "trace not sent to agentops, dropped run=%s step=%s: %s",
                trace.run_id,
                trace.step_id,
                exc,
            )

    def flush(self) -> None:
        """Wait until every queued record has been sent or dropped."""
        if self._queue is not None:
            self._queue.join()

    def close(self) -> None:
        """Send what is queued, then stop the sender thread. Safe to call twice."""
        if self._queue is None or self._sender is None or self._http is None:
            return
        self._queue.put(None)
        self._sender.join(timeout=5)
        self._http.close()
        self._queue = None
