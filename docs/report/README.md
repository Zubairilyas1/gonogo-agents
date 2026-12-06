# Report master (Z29)

The submission checklist from the project description (Section 6), mapped to what exists in the
repository. The final PDF (at most 10 pages, screenshots not counted) is assembled from the files
listed here. Update the status column as items land.

## 1. Report sections

| Required section | Source | Status |
|---|---|---|
| Summary and changes from the architecture | this file, section 4 below | draft below |
| Modules and architecture figure | `README.md` (module table), figure: export from the architecture in the description | figure to export |
| Verdict design: gates, weights, thresholds, rubrics | `docs/report/verdict-engine.md`, `config/verdict.yaml`, `rubrics/` | done |
| Verdict design: tuning results, before/after confusion matrix | Z28: `eval/labelled/verdicts.jsonl` + harness (S28) | waiting: Sami's labels, then the eval run; needs #123 fixed so scorers do not abstain |
| Verdict design: one worked example | description Section 5 example (70.5 → GO, stability 69.87, what-if 73.5); reproduced by `services/verdict` tests | done (cite the test) |
| Knowledge base: sources, card counts, retrieval results | `docs/report/knowledge-base.md` (S35) | done; add the cluster run (1,610 raw items → 1,547 cards, 1,678 chunks) |
| Fine-tuning: data, settings, comparison table, one case where it did not help | S21-S24 (`report.html` Section 5) | done (S35): measured S22 run, S23 CPU serving, S24 comparison, failure case, weak risk/competition, unmeasured feasibility/learning, local-only deviations |
| AgenticOps results | `docs/report/agentops.md` (S35) | done; add one trace and the dashboard from a cluster run |
| Platform: pipeline, Kubernetes design, measured requests and limits | `docs/report/platform.md`, `docs/measurements.md`, `docs/deploy.md` | done (measurements in PR after #124) |
| Orchestrator, agents, guardrails | `docs/report/orchestration.md` | done |
| Known limits and next steps | section 5 below | draft below |

## 2. Screenshots (one-line caption each)

| # | Screenshot | File | Status |
|---|---|---|---|
| 1 | Protected `main` and a PR with required checks | | needs Z31 (required checks) first |
| 2 | The merge-conflict PR | `docs/screenshots/z30-1..3.jpg` | done |
| 3 | A green and a failing GitHub Actions run | | green exists (any PR); failing: ask Sami (work plan) |
| 4 | A green and a failing Jenkins run | | needs Jenkins running (needs your OK, about 500 MB download) |
| 5 | All pods running | | take from the cluster (`kubectl get pods`) |
| 6 | A rollout and a rollback | | `scripts/rollback.sh gateway` + `kubectl rollout history` |
| 7 | The NetworkPolicy test | | `bash scripts/netpol_test.sh` (all 6 rules pass) |
| 8 | Interface: profile | `docs/screenshots/ui-08-profile.jpg` | done (shows profile version 2) |
| 9 | Interface: Discover results | | needs a discover run with results (KB is filled; needs #123) |
| 10 | Interface: verdict card | | needs a real verdict (needs #123) |
| 11 | Interface: challenge | | after 10 |
| 12 | Interface: what-if version 2 | | after 10 |
| 13 | Interface: INSUFFICIENT EVIDENCE | | can take now (empty-evidence idea) |
| 14 | A trace, the dashboard and a drift report | | agentops is deployed; Grafana not yet |
| 15 | The retrieval result | | `eval/retrieval` gate output (S14) |
| 16 | The fine-tuning comparison | `docs/screenshots/report/40-finetune-comparison-results.png`, `41-scorer-model-release.png` | done |

Extra: the live 3D agent network during a run (`docs/screenshots/ui-live-agent-network.jpg`) and a finished discover run (`docs/screenshots/ui-discover-run-finished.jpg`).

All screenshots are taken in the signed-in browser and saved under `docs/screenshots/`.

## 3. Contribution table (Guide Section 11.2)

Numbers from the repository on 2026-12-02 (`git shortlog -sn --no-merges origin/dev`, GitHub PRs).
Recount just before submission; the table must match the git history.

| Area | Member 1: Zubair (full name, roll no. [ ]) | Member 2: Samiullah (full name, roll no. [ ]) |
|---|---|---|
| Modules owned | M1 gateway and M2 persistence, M3 orchestrator, M8 ideation, M11 verdict engine, M12 critic, M14 platform (Kubernetes, NetworkPolicy, Jenkins, measurements), shared contracts and LLM client, end-to-end integration; UI redesign (agreed, in M1) | M4 scouts, M5 tool layer, M6 knowledge base and ingestion, M7 analyst, M9 validators, M10 fine-tuning and scorer, M13 AgenticOps, M1 UI (S30-S33), CI checks (S02) |
| Pull requests authored / reviewed | 32 authored (30 merged) / 32 reviewed | 32 authored (32 merged) / 32 reviewed |
| Commits on dev (no merges) | 104 | 78 |
| Approximate hours | [ ] | [ ] |
| Signature | | |

## 4. Summary and changes from the architecture (draft)

GoNoGo helps a student choose a project: Discover proposes ideas that fit their profile after
an Ideator and a Skeptic debate gaps found in public data; Validate returns an evidence-backed
GO, PIVOT, NO-GO or INSUFFICIENT EVIDENCE. Agents score each of six dimensions with cited
evidence; a deterministic, unit-tested engine (M11) applies the gates, weights and thresholds,
so no language model decides the verdict.

Changes from the architecture in the description:

- **Model serving for development.** Until the fine-tuned scorer (M10, S22-S24) is ready, a local
  Qwen2.5-Coder-7B served by Ollama on the laptop GPU stands in, behind the same in-cluster
  `scorer` Service, so no code changes when M10 lands (`scripts/kind_local_llm.sh`). The LLM client
  sends each reply's JSON schema so servers that support it constrain the output.
- **Run results.** The orchestrator returns the verdict together with the bookkeeping the gateway
  needs to store it; the gateway serves students the Verdict itself, as the run contract says
  (found in the end-to-end test).
- **Deep search.** Scouts fetch new pages during a run, but those pages become evidence only after
  the next ingestion run (#121); the design choice between synchronous indexing and waiting is open.
- **Input screening.** Besides the input rail, the critic screens fetched evidence for injected
  instructions before any scorer sees it (added after the poisoned-page behaviour test).

## 5. Known limits and next steps (draft)

- One laptop and a kind cluster: numbers are for sizing, not a benchmark; the agent services must
  be measured again with the fine-tuned scorer (Z26 notes).
- The stand-in local model often breaks the scorer format (confidence ranges, missing evidence
  ids); fixed partly by schema-constrained output, and by the prompt fix in #123.
- Deep search cannot use what it just scouted in the same run (#121).
- Open robustness items from review: ingestion empty-store guard (#106), fine-tune leakage and
  eval error handling (#107), tool layer streaming caps and sanitiser speed (#108), UI 401
  handling and security headers (#109).
- Next: fine-tuned scorer (S22-S24), tuning thresholds from the labelled set (Z28), required
  checks on main and dev (Z31), and the phase releases (Z32).
