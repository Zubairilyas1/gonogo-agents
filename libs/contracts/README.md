# gonogo-contracts

Shared data contracts for every gonogo-agents service. All modules exchange JSON that must validate against these Pydantic models (Guide Section 2).

| Model | Produced by | Used by |
|---|---|---|
| `IdeaCard` | M6i ingestion | M6, M7 |
| `StudentProfile` | M2 gateway | M3, M9, M11 |
| `EvidenceItem` | M6 `/search` | M8, M9, M12 |
| `DimensionScore` | M9 scorers (via M10) | M11 |
| `Verdict` | M11 `/verdict` | M1, M3, UI |
| `TraceRecord` | every service (libs/tracing) | M13 |
| `StartRun` · `RunStatus`, `RunEvent` | M1 gateway · M3 orchestrator | M3 · M1, UI (live progress) |

## Rules enforced

- Unknown fields are rejected (`extra="forbid"`).
- Evidence ids look like `card_<id>#c<n>` and must belong to their card.
- A `DimensionScore` must cite evidence ids, otherwise it must abstain (`abstained=true`, `score=null`).
- `rubric_version` belongs to the same dimension (`demand_pain@v3`).
- Weights add up to 100, `T_no < T_go`, `INSUFFICIENT_EVIDENCE` must say what was missing.

## Use

```bash
pip install -e libs/contracts            # in a service: add the path to requirements
```

```python
from gonogo_contracts import DimensionScore, Verdict
score = DimensionScore.model_validate_json(raw_json)
```

## JSON Schema files

`schemas/*.json` are generated. After changing a model run:

```bash
python scripts/export_schemas.py          # regenerate
python scripts/export_schemas.py --check  # CI: fails if out of date
```

Changing a contract affects other modules: open an issue and tag the other member first.
