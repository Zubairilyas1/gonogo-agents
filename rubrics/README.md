# Scoring rubrics (M9)

One versioned file per dimension: `<dimension>@v<N>.yaml`. The tag (`demand_pain@v1`) is
the `rubric_version` every `DimensionScore` carries and part of the verdict cache key, so
**changing a rubric means a new file with the next version**, never editing an old one
(`config/registry.lock.json` and the registry test in `services/agentops` enforce this:
make `<dimension>@v2.yaml`, then `python -m src.registry update` in `services/agentops`).

| File | Score 5 means |
|---|---|
| `demand_pain@v1` | five or more independent sources, two or more platforms, the same recurring problem, growing |
| `competition@v1` | no direct competitor in the knowledge base (higher = less competition) |
| `differentiation@v1` | users ask existing products for exactly this and none offers it |
| `feasibility@v1` | at most half of THIS student's hours, known skills, fits their compute |
| `risk@v1` | no personal data, no regulated area, no platform dependency (higher = less risk) |
| `learning@v1` | several wanted skills, matches interests, impressive result (scored by the feasibility scorer) |

Each file has:

- `anchors`: what every score 0-5 means, in checkable words
- `features`: the computed numbers (S19) the scorer may use; only names in
  `gonogo_rubrics.FEATURES`
- `output_schema`: `[score, confidence, evidence_ids, reason]`
- `abstain`: when to abstain instead of guessing (every score cites evidence ids)
- `examples`: at least one worked example per score 0-5, each citing evidence ids

`libs/rubrics` (`gonogo_rubrics`) loads and validates them; its tests refuse a missing
anchor or example level, an unknown feature, a bad or missing evidence id, a wrong output
schema, an unknown key, a file name that does not match, and a missing dimension.

```python
from gonogo_rubrics import latest_rubrics
rubrics = latest_rubrics()        # {Dimension: Rubric}, newest version each
rubrics[Dimension.RISK].tag       # "risk@v1"
```

`RUBRICS_DIR` overrides where the files are read from (in an image, copy `rubrics/`).
