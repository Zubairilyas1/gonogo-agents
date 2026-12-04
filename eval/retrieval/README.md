# Retrieval quality gate (S14)

The 20 human-labelled queries and reranked baseline belong to the 2026-12-02 KB:
1,865 cards, 2,019 chunks, embedded with BAAI/bge-small-en-v1.5. See
[DDR-002](../../docs/decisions/DDR-002-hybrid-search.md) for the three-mode results.

## CI behavior

The `retrieval gate (S14)` job in `.github/workflows/pr-checks.yml` runs on every
pull request, alongside the ordinary package tests:

1. Downloads `kb-snapshot-2026-12-02.tar.gz` from the existing
   `kb-snapshot-2026-12-02` release. The snapshot importer verifies its manifest.
2. Restores its cards and sources, migrates a dedicated Postgres 16/pgvector 0.8.0
   database, and indexes all cards with real embeddings. It uses its own service,
   separate from the ordinary tests that repeatedly drop their database schema.
3. Runs the retrieval CLI against the committed baseline and prints metrics for
   vector, hybrid and reranked search. Missing inputs, database/model errors and
   regressions fail the job; the CLI cannot silently skip.
4. Repeats the evaluation against a deliberately stricter **temporary** baseline
   with both metrics set to 1.0. It requires exit code 1 and a `GATE FAILED` report,
   proving that a failed comparison is detected. The committed baseline is untouched.

The reranked pipeline must not fall more than **0.02** below Recall@5 **0.4800**
or MRR@10 **0.5946**. The separate pytest gate remains optional for local runs
without a populated KB.

The existing required status **`tests`** waits for both `Python package tests`
and `retrieval gate (S14)`. It fails if either suite fails, is cancelled or skips,
so branch protection includes the retrieval gate without renaming required checks.

The first real snapshot job indexed all 1,865 cards and 2,019 chunks and passed
the real-KB pytest check in [Actions run 47286028966](https://github.com/Zubairilyas1/gonogo-agents/actions/runs/47286028966/job/144882793394).
Indexing took approximately four minutes; the complete job took about 5.5 minutes.
That run also exposed obsolete dump-download steps in the ordinary `tests` job;
those steps have been removed. Check [PR #146](https://github.com/Zubairilyas1/gonogo-agents/pull/146)
for the latest run; both the CLI and negative-check steps must pass.

No additional release assets are needed. Database dumps and model files stay
outside git. `scripts/export_retrieval_snapshot.py` remains an optional local
backup utility, rather than a prerequisite for CI.

## Run locally

For the measured local database in `s14-kb` on port 5433, in PowerShell:

```powershell
$env:KB_DATABASE_URL = 'postgresql+psycopg://kb:kb@localhost:5433/kb'
Set-Location services/kb
..\..\.venv\Scripts\python.exe -m src.retrieval_gate --queries ../../eval/retrieval/queries.yaml --baseline ../../eval/retrieval/baseline.json
```

To rebuild from the release archive, download it with `gh release download`, run
`python -m src.snapshot import` in `jobs/ingestion`, migrate with
`python -m alembic upgrade head` in `services/kb`, and run the ingestion CLI with
`KB_DATABASE_URL` pointing at a new evaluation database. The workflow contains
the exact commands. The snapshot holds cards and sources; ingestion generates
the embeddings instead of relying on a separately published database dump.

Only use `--write-baseline` when intentionally recording a reviewed new baseline;
CI must compare with the committed baseline without rewriting it.
