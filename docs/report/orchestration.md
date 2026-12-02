# Orchestrator, agents and guardrails (draft report section, Z29)

Owner: Zubair (M3, M8, M12 critic). Code: `services/orchestrator`, `services/ideation`,
`services/critic`, `services/gateway`.

## Orchestrator as a state machine

A workflow is a list of steps and parallel groups. The runner saves the run state to Redis after
every step, so a restarted pod resumes where it stopped (DDR-003). Steps have timeouts and
retries with backoff; budgets from `config/budgets.yaml` cap cost, model calls and steps per run
(`STOPPED_BUDGET`). Two pauses are part of the state: `WAITING_ANSWER` when a clarifying question
would change the verdict (U4) and `WAITING_APPROVAL` before an expensive deep search (U5); the
student's decision is stored. Every step is cached by a hash of its inputs and versions, so a
profile change re-runs only the feasibility scorer. Progress streams to the UI over SSE.

## Workflows

- **Validate:** input rail, evidence search (M6), injection screen, deep search only if evidence
  is thin, four scorers in parallel (M9), computed features, clarify, verdict (M11), challenge.
- **Discover:** gap analysis (M7), three debate rounds between the Ideator and the Skeptic, the
  survivors validated with the real verdict engine and ranked with reasons. Ideas citing unknown
  gaps or copying an existing product are dropped, each with a reason.

## Agents: the model proposes, code checks

The Ideator, Gap Analyst and Skeptic use versioned prompts (`prompts/*@v1.md`, pinned in the
registry). Code enforces the debate rules even when the model does not: an idea must cite known
gaps and their evidence and fit the student's hours and skills; an objection counts only if its
evidence ids were actually provided. Request data is fenced as untrusted text.

## Guardrails (critic)

`/rail` rejects over-long, off-topic and injection input before a run starts (the run ends
`BLOCKED`); `/screen` drops injected passages from fetched evidence before any scorer sees them
(normalised patterns catch obfuscated attacks at no model cost); `/check` marks a claim
supported only if the evidence exists, shares enough words with the claim and the LLM judge
agrees, so a wrong "yes" from the judge alone cannot pass. Benign-text tests guard against false
positives. Behaviour tests replay recorded model traffic for invalid JSON, timeouts, an empty
source and a poisoned page, offline and free.

## Gateway

The only entrance: argon2id passwords, JWT, per-IP and per-user rate limits, a 64 KB body cap,
idea history, versions, compare, challenge and what-if. A load test found that parallel logins
could exceed the pod memory limit (argon2 uses 64 MiB per hash); hashing is now capped at two
at a time per process.
