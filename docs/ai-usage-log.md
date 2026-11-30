# AI-usage log

| Date | Tool | What we asked for | What we changed | Why |
|---|---|---|---|---|
| 2026-11-29 | Claude Code | Initial repository scaffold (folder layout, README, .gitignore, .env.example) | Chose repo name, reviewed layout against Guide §4.1 | Start from the layout the guide recommends |
| 2026-11-29 | Claude Code | Z02 shared Pydantic contracts, schema export script and tests | Added abstain rule, `missing` field for INSUFFICIENT_EVIDENCE, gate `not_run` status; reviewed every validator | Contracts are used by every module, so validation must be strict and explainable |
| 2026-11-29 | Claude Code | Z04 LLM client (OpenAI-compatible + fake backends, retry/fallback, record/replay) | Merged duplicate error handling into one rule, chose OpenAI-compatible API so llama.cpp and hosted providers share one backend | Agents and scorers need one tested way to call models; replay makes behaviour tests free and offline |
| 2026-11-29 | Claude Code | Z03 FastAPI service template (probes, JSON logs, request id) and multi-stage non-root Dockerfile | Made /ready run checks with a timeout so a hung dependency means not-ready instead of a hung probe; build context at repo root for libs/ | Every service starts from the same tested base |
| 2026-11-29 | Claude Code | Z05 docker-compose (postgres, pgvector kb-db, redis) and contributing guide, PR and issue templates | Pinned image versions, added KB env names, wrote the no-AI-attribution rule into CONTRIBUTING | Same local setup and rules for both members |
| 2026-11-29 | Claude Code | Z06 verdict config loader (config/verdict.yaml) and weighted score | Put every rule number (gates, confidence, challenge, sensitivity, what-if) in config so tuning never needs code changes; strict validation rejects typos and weights not summing to 100 | Rules must live in a ConfigMap and be testable against the 70.5 worked example |
