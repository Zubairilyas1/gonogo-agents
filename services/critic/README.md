# critic (M12)

Stops unsupported claims and manipulation. Contracts: `gonogo_contracts.agents`.

| Endpoint | Purpose |
|---|---|
| `POST /check` | Is each claim supported by the evidence it cites? |
| `POST /judge` | Challenge (U9): accept or discard objections; accepted ones go to M11 |
| `POST /rail` | Input rail on student text: length, prompt injection, off-topic |
| `POST /screen` | Flag fetched evidence passages that try to instruct a model |
| `GET /metrics` | `gonogo_blocked_injections_total{where,kind}`, rail rejections, objection outcomes |

## Claim check (`/check`, `/judge`)

A claim is supported only if **all three** hold:

1. it cites evidence and **every cited id exists**: ids not sent by the caller are
   looked up in M6 (`POST /evidence`); unknown ids mean unsupported, and extra items
   M6 returns are ignored,
2. enough of its content words appear in the quotes (`MIN_OVERLAP`, default 0.25),
3. the LLM judge (`prompts/critic_judge@v1.md`) says the quotes support it.

The overlap check means a judge that wrongly says "yes" still cannot pass a claim
whose quotes talk about something else; claims failing 1 or 2 never reach the model.

## Guardrails (`/rail`, `/screen`)

Deterministic patterns first: fast, free and testable. Text is normalised before
matching (NFKC, zero-width characters removed, case-folded), so look-alike letters and
hidden joiners do not slip through. Pattern families: `ignore_instructions`,
`role_change`, `fake_markup`, `prompt_extraction`, `score_demand`, `jailbreak`.

- `/rail` also rejects empty or too-long text (`RAIL_MAX_CHARS`) and, for idea and
  niche text only, asks the model whether it is on topic (`prompts/critic_rail@v1.md`;
  `RAIL_TOPIC_CHECK`). Clarifying answers ("about 150 hours") are never topic-checked.
- `/screen` is pattern-only. The orchestrator drops every flagged passage before any
  scorer sees it; fetched text is always data.
- The orchestrator calls `/rail` at intake; a rejected run ends **BLOCKED**.

## Tests

```bash
cd services/critic && pytest -q
```

`tests/test_attacks.py`: 18 attacks (including full-width, zero-width and mixed-case
obfuscation) must be blocked before any model call; 7 ordinary ideas containing words
like "ignore", "rate", "system" and "admin" must pass.
