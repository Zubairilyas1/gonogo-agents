# gonogo-llm

The one way services call a language model. It asks for JSON, validates it against a Pydantic schema, retries once, then falls back to the hosted model (Guide 6.2). Used by M8 agents, M9 scorers and M12 critic.

```python
from gonogo_llm import client_from_env
from gonogo_contracts import DimensionScore

llm = client_from_env()
result = await llm.complete_json(system=rubric_prompt, user=idea_and_evidence, schema=DimensionScore)
result.value          # validated DimensionScore
result.fallback       # True if the hosted model had to answer
result.retries, result.tokens_in, result.tokens_out, result.cost_usd, result.latency_ms
result.attempts       # every attempt, for trace records
```

## Flow

`primary` → invalid JSON / schema mismatch / error → `primary` again → still bad → `fallback` (hosted) → still bad → `LLMOutputError`.

## Modes (`LLM_MODE`)

| Mode | Primary | Fallback | Use |
|---|---|---|---|
| `local` (default) | fine-tuned model (M10) | hosted, if configured | cluster |
| `hosted` | hosted | none | before M10 is ready |
| `record` | like `local`, and writes every reply to `LLM_RECORDING_PATH` | | create test fixtures |
| `replay` | replies from `LLM_RECORDING_PATH` | none | behaviour tests, no network, no cost |

## Environment variables

| Variable | Meaning |
|---|---|
| `LOCAL_MODEL_BASE_URL` | OpenAI-compatible URL of M10, default `http://scorer:8000/v1` |
| `LOCAL_MODEL_NAME` | default `scorer-lora` |
| `HOSTED_MODEL_BASE_URL` | OpenAI-compatible URL of the hosted provider |
| `HOSTED_MODEL_NAME`, `HOSTED_MODEL_API_KEY` | hosted model and key (Kubernetes Secret) |
| `HOSTED_PRICE_IN_PER_M`, `HOSTED_PRICE_OUT_PER_M` | USD per million tokens, for cost tracking |
| `LLM_RECORDING_PATH` | JSONL file for record / replay |

## Tests with recordings

Record once against a real model (`LLM_MODE=record`), commit the JSONL under `tests/recordings/`, then run tests with `LLM_MODE=replay`. The same prompt always replays the same reply; an unrecorded prompt raises `ReplayMissError`. In unit tests you can also use `FakeBackend([...])` directly.
