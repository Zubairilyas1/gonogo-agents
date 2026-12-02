# DDR-003: Run agent workflows as a step-based state machine

| | |
|---|---|
| **Title** | Orchestrate Discover / Validate as explicit steps with saved state, not one agent loop |
| **Status** | Accepted |
| **Context** | A run calls many agents and services (search, four scorers, M11, Skeptic, critic), can take minutes, must stop at budget and ask the student (U4, U5), must survive a pod restart, and must be testable without a model. |
| **Options** | (1) one LLM "supervisor" agent that decides what to call next; (2) a workflow framework or job queue (e.g. Celery, Temporal); (3) our own small engine: a workflow is a list of named steps and parallel groups, run by a runner that saves state after every step. |
| **Decision** | Option 3 (`services/orchestrator/src/engine`). Steps have timeouts, retries with backoff (never for fatal errors), optional cost estimates and conditions; parallel groups use `TaskGroup`. The run record is saved to Redis after every step. Pauses (`WAITING_ANSWER`, `WAITING_APPROVAL`) and stops (`STOPPED_BUDGET`, `BLOCKED`) are explicit states. A step cache keyed by hash(inputs + versions) re-runs only what changed. |
| **Why** | Every path is a unit test: retry then success, timeout, budget pause / approve / decline, question and answer, resume after a crash (even mid-parallel-group), all without a model (84+ tests, 94% coverage). "Debate stops at round 3" holds by construction: three round steps, no fourth. A profile edit re-runs only the feasibility scorer and the verdict. A live run surfaced a race (final SSE events lost between saving the state and appending the events), fixed with a regression test that fails without the fix. |
| **Cost** | We maintain the engine ourselves (about 450 lines). Runs execute inside the orchestrator process, so it runs as one replica until runs move to a shared queue. New behaviour means new code, not a prompt change. |
| **AI use** | Design and code drafted with an AI assistant; we chose the step/state model over an agent loop, reviewed every state transition, and verified the live runs ourselves. |
