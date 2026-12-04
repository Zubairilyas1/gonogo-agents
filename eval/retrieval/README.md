# Retrieval quality gate (S14)

The 20 human-labelled queries and reranked baseline belong to the 2026-12-02 KB:
1,865 cards, 2,019 chunks, all embedded with BAAI/bge-small-en-v1.5. See
[DDR-002](../../docs/decisions/DDR-002-hybrid-search.md) for the three-mode results.

The ordinary S11 `kb-snapshot-2026-12-02.tar.gz` contains cards and sources, not
the indexed database. CI needs a separate Postgres custom-format dump containing
the schema, card/chunk data, embeddings and indexes used for those measurements.
Neither database dumps nor model files belong in git.

## Prepare the release assets

With Docker Desktop running and the measured `s14-kb` container available, run
from the repository root (works in PowerShell):

```powershell
.venv\Scripts\python.exe scripts/export_retrieval_snapshot.py --out ../handoff-data/kb-retrieval-2026-12-02.dump
```

The helper checks the measured card/chunk counts and that no embeddings are
missing. It writes a binary dump and a SHA256 sidecar outside the repo, refuses
to overwrite existing files, and never uploads anything. Use Postgres 16 with
pgvector 0.8.0, matching the baseline and the CI service.

After explicit permission to upload, attach both files to the **existing**
`kb-snapshot-2026-12-02` release:

```powershell
gh release upload kb-snapshot-2026-12-02 ../handoff-data/kb-retrieval-2026-12-02.dump ../handoff-data/kb-retrieval-2026-12-02.dump.sha256 --repo Zubairilyas1/gonogo-agents
```

Do not replace existing assets. If the measured dataset changes, publish assets
under a new name/tag and update the baseline, documentation and workflow together.
Inspect the KB dump before publishing: it must contain only the project KB, not
application user tables or credentials.

## CI behavior

The required `tests` job in `.github/workflows/pr-checks.yml`:

1. Runs ordinary package tests against disposable test databases.
2. Downloads the two named release assets and verifies the dump's SHA256.
3. Creates `kb_eval` in the Postgres 16/pgvector 0.8.0 service and restores the dump,
   failing on restore errors. This database is separate from `kb_test`, whose
   schema the ordinary tests repeatedly delete.
4. Sets `KB_EVAL_DATABASE_URL`, passes it as the CLI's `KB_DATABASE_URL`, downloads
   the real embedding/reranking models, and runs all three retrieval modes.
5. Fails if the reranked Recall@5 or MRR@10 is more than 0.02 below baseline.

The CI command uses the CLI explicitly, so missing assets, queries, database
access or models fail the job rather than skip the evaluation. The separate
pytest gate remains optional for local runs without the snapshot.

Until both assets have been uploaded and a PR run passes this step, **S14's CI
definition of done is pending**. A local unit-test pass does not establish it.

## Run locally

For the measured local database on port 5433, in PowerShell:

```powershell
$env:KB_DATABASE_URL = 'postgresql+psycopg://kb:kb@localhost:5433/kb'
Set-Location services/kb
..\..\.venv\Scripts\python.exe -m src.retrieval_gate --queries ../../eval/retrieval/queries.yaml --baseline ../../eval/retrieval/baseline.json
```

Only use `--write-baseline` when intentionally recording a reviewed new baseline;
CI must compare with the committed baseline without rewriting it.
