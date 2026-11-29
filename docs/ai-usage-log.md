# AI-usage log

| Date | Tool | What we asked for | What we changed | Why |
|---|---|---|---|---|
| 2026-11-29 | Claude Code | Initial repository scaffold (folder layout, README, .gitignore, .env.example) | Chose repo name, reviewed layout against Guide §4.1 | Start from the layout the guide recommends |
| 2026-11-29 | Claude Code | Z02 shared Pydantic contracts, schema export script and tests | Added abstain rule, `missing` field for INSUFFICIENT_EVIDENCE, gate `not_run` status; reviewed every validator | Contracts are used by every module, so validation must be strict and explainable |
| 2026-11-29 | Claude Code | Z06 verdict config loader (config/verdict.yaml) and weighted score | Put every rule number (gates, confidence, challenge, sensitivity, what-if) in config so tuning never needs code changes; strict validation rejects typos and weights not summing to 100 | Rules must live in a ConfigMap and be testable against the 70.5 worked example |
| 2026-11-29 | Claude Code | Z07 hard gates (evidence, feasibility, risk, duplicate) and tests | Count independent sources by site, not by card; abstained Differentiation never overrides a duplicate; later gates recorded as not_run | Gate failures must be explainable and the first failure must decide the verdict |
| 2026-11-29 | Claude Code | Z08 confidence formula, abstain rule, GO/PIVOT/NO-GO mapping with floor check | Round to 6 decimals before comparing so float noise never flips an exact threshold; floor applies to first five dimensions only; weakest dimension ties go to the earlier dimension | Verdicts on the exact edges (70.0, 50.0, 1.5, 0.5) must be deterministic |
