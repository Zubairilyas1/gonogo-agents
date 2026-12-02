# gonogo-tracing (`libs/tracing`, M13)

Every agent step, tool call and model call writes one `TraceRecord` (Appendix B).
This client writes it to **stdout** as one JSON line (visible in `kubectl logs`) and
sends it to **M13 AgentOps** (`POST $AGENTOPS_URL/trace`) from a background thread.

- **Never blocks:** records wait in a bounded queue; the HTTP call happens in a thread.
- **Never breaks the caller:** if M13 is down, slow or answers an error, or the queue
  is full, the record is dropped with a warning. The stdout copy always exists.
- **Validated:** records are `gonogo_contracts.TraceRecord`, so bad values raise.

## Install

```bash
pip install -e libs/contracts -e libs/tracing
```

## Use

```python
from gonogo_tracing import TraceClient, TraceKind

tracer = TraceClient.from_env()   # $AGENTOPS_URL set -> stdout + M13, else stdout only

# 1. One call per event
tracer.trace(run_id="run_90", step_id=3, parent_step=1, agent="orchestrator",
             kind=TraceKind.DECISION, input="gate:evidence", output="pass")

# 2. Time a block: latency_ms is measured, an exception is stored in `error` and re-raised
with tracer.span("run_90", 12, "competition_scorer", TraceKind.TOOL_CALL,
                 parent_step=9, tool="search_kb", input=query) as span:
    hits = await kb.search(query)
    span.output = f"{len(hits)} hits"

# 3. Already have a TraceRecord? (the orchestrator's `Tracer` protocol)
tracer.record(trace_record)

tracer.close()   # on shutdown: send what is queued, stop the thread
```

`TraceClient` has the `record(TraceRecord) -> None` method of the orchestrator's
`Tracer` protocol, so it can replace the orchestrator's temporary `JsonlTracer`.

## Settings

| Env var | Default | Meaning |
|---|---|---|
| `AGENTOPS_URL` | unset | M13 base URL, e.g. `http://agentops:8000`. Unset: stdout only. |

Constructor options: `timeout_s` (2.0, per POST), `queue_size` (1000 records).

## Test

```bash
cd libs/tracing && python -m pytest
```
