# AI-usage log

| Date | Tool | What we asked for | What we changed | Why |
|---|---|---|---|---|
| 2026-11-29 | Claude Code | Initial repository scaffold (folder layout, README, .gitignore, .env.example) | Chose repo name, reviewed layout against Guide §4.1 | Start from the layout the guide recommends |
| 2026-11-29 | Claude Code | Z02 shared Pydantic contracts, schema export script and tests | Added abstain rule, `missing` field for INSUFFICIENT_EVIDENCE, gate `not_run` status; reviewed every validator | Contracts are used by every module, so validation must be strict and explainable |
| 2026-11-30 | Claude Code | Z11 gateway service: SQLAlchemy models for the 9 Guide tables, Alembic migration, migration-on-start, Postgres readiness | Enum CHECKs built from contracts; abstained=(score IS NULL) check; FK and (user_id, created_at) indexes tested; advisory lock so replicas migrate once; found and fixed infinite connect hang by adding connect_timeout | Database must reject what the contracts reject, and pods must start safely in parallel |
