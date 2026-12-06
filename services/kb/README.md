# M6 Knowledge base (`services/kb`)

Searchable memory of ideas and the source of every piece of evidence. Its own database,
**kb-db**: Postgres 16 with **pgvector** (`pgvector/pgvector:0.8.0-pg16`).

S12: schema and migrations. S13: search and evidence API. S15: `GET /stats` (below).

## API (S13)

| Endpoint | In | Out |
|---|---|---|
| `POST /search` | `{query, k (1-50, default 12), filters {sources[], since, niches[]}}` | `{items: [EvidenceItem]}`, best first |
| `POST /evidence` | `{ids: [evidence ids]}` (max 200) | `{items: [EvidenceItem]}`; unknown ids are absent |
| `GET /evidence/{id}` | one evidence id, **`#` encoded as `%23`** (`card_8f21%23c2`) | `EvidenceItem` or 404 |
| `GET /cards/{id}` | card id | `IdeaCard` or 404 |

Request and response models mirror Zubair's `SearchRequest`, `SearchResponse`,
`EvidenceLookupRequest` and `EvidenceLookupResponse` (libs/contracts on his open branches),
so the orchestrator and critic call this service unchanged. Switch to importing them once
they are merged.

`#` starts a URL fragment and is never sent to the server, so a raw evidence id in a URL
path arrives cut off. Use `POST /evidence` (ids in the body) or encode `#` as `%23`.

### Freshness and coverage: `GET /stats[?as_of=YYYY-MM-DD]` (S15)

Used by the drift reports (S29). Age of a card = days since `published_at` (or
`fetched_at` if unknown), on `as_of` (default today).

| Field | Meaning |
|---|---|
| `overall`, `by_source[]` | cards, `median_age_days`, `pct_older_than_90_days`, newest, oldest |
| `by_niche[]`, `cards_without_niche` | coverage of the niche map (M7) |
| `chunks`, `chunks_without_embedding` | a non-zero second number means ingestion did not finish embedding |
| `last_ingestion` | latest `ingestion_runs` row: run id, finished, added, dropped |

### How search works (`src/search/`)

1. **Filters** (`sources`, `since`, `niches`) are applied first to both lists below. Only
   fixed SQL pieces are added and every value is a bound parameter (no SQL injection).
2. **Vector**: top 50 chunks by cosine distance to the question's embedding (HNSW index).
   bge-small-en-v1.5 via fastembed, `query_embed` (chunks were embedded as passages).
3. **Full text**: top 50 by `ts_rank_cd` for `websearch_to_tsquery` (GIN index).
4. **Reciprocal rank fusion**: `score = sum of 1 / (60 + rank)` over both lists. It uses
   positions, not raw scores, because cosine distance and ts_rank are on different scales.
5. **Rerank**: a cross-encoder (ms-marco-MiniLM-L-6-v2, ONNX via fastembed) reads the
   question and each of the 30 best fused chunks together and reorders them.
6. The best `k` become `EvidenceItem`s: `evidence_id` = chunk id, `quote` = chunk text,
   `url` = the card's URL. They always resolve through `/evidence`.

Both models are downloaded when the image is built (pods cannot reach the internet).
Tests use a fake embedder (hash vectors) and a word-overlap reranker, so they need no
model download; search tests run against a real kb-db in CI.

## Tables (`src/db/models.py`, migration `0001`)

| Table | Holds | Indexes |
|---|---|---|
| `cards` | one `IdeaCard` per row (+ `niche_id`, primary niche from M7) | btree `published_at`, `source`, `niche_id` |
| `card_sources` | where a card was seen (story, comment, repo ...) | **unique** `(platform, kind, external_id)`: a listing can never be stored twice |
| `chunks` | pieces of card text; **`chunk_id` = evidence id** (`card_8f21#c2`) | **HNSW** on `embedding vector(384)` (cosine); **GIN** on `tsv`; btree `published_at`, `source` |
| `niches` | niche name, keywords, size, trend slope and label | unique `name` |
| `niche_stats` | per niche and month: launches, mentions | PK `(niche_id, month)` |
| `ingestion_runs` | per run: source, added, dropped, start/finish | PK `run_id` |

- `vector(384)`: BAAI/bge-small-en-v1.5 gives 384 numbers per text.
- **HNSW** (`m=16, ef_construction=64`, `vector_cosine_ops`): approximate nearest-neighbour
  search, fast without comparing against every chunk.
- `tsv` is a **generated column** (`to_tsvector('english', text)`): Postgres keeps it in step
  with `text`, so full-text search can never be stale.
- Chunks copy `published_at` and `source` from their card: date and source filters need no join.
- Check constraints mirror `libs/contracts`: card id `card_[a-z0-9]+`, chunk id
  `card_...#cN`, trend label `rising | flat | saturated`, counts not negative.

## Migrations

Run on container start (`alembic upgrade head`, then uvicorn), behind a Postgres advisory
lock so replicas starting together migrate once (same pattern as the gateway). The first
migration enables the `vector` extension; downgrading removes the tables and leaves the
extension (harmless, and other users of the database may need it).

```bash
cd services/kb
alembic upgrade head                                   # uses KB_* env vars
alembic -x url=postgresql+psycopg://... downgrade base
alembic -x url=postgresql+psycopg://kb:kb@kb-db/kb upgrade head --sql   # print the SQL only
```

`tests/test_migrations.py::test_migrations_match_models` fails if a model changes
without a matching migration.

## Configuration

| Env var | Default | Meaning |
|---|---|---|
| `KB_DATABASE_URL` | unset | full URL; wins over the parts below |
| `KB_POSTGRES_HOST` | `kb-db` | the compose / Kubernetes service name, never localhost |
| `KB_POSTGRES_PORT` | `5432` | |
| `KB_POSTGRES_DB` / `KB_POSTGRES_USER` | `kb` / `kb` | |
| `KB_POSTGRES_PASSWORD` | empty | from a Secret in Kubernetes |
| `MODEL_CACHE_DIR` | `/models` in the image | embedding and reranking models |

`/ready` answers 200 only when kb-db answers.

## Tests

```bash
docker run -d --name gonogo-kbtest -e POSTGRES_USER=kb -e POSTGRES_PASSWORD=kb \
  -e POSTGRES_DB=kb_test -p 55433:5432 pgvector/pgvector:0.8.0-pg16
export TEST_KB_DATABASE_URL=postgresql+psycopg://kb:kb@localhost:55433/kb_test
cd services/kb && python -m pytest
```

Without `TEST_KB_DATABASE_URL` the `db` tests are skipped; the schema tests (models and
the migration's SQL, generated offline) still run. CI runs everything against a kb-db service.

## Retrieval quality gate (S14)

`eval/retrieval/queries.yaml`: at least 20 queries, each with the card ids **a person**
judged relevant (`labeller`). `src/retrieval_gate.py` measures, per pipeline:

| Mode | Pipeline |
|---|---|
| `vector` | pgvector only |
| `hybrid` | vector + full text, RRF |
| `rerank` | hybrid + cross-encoder (what `/search` serves; the gated one) |

- **Recall@5**: share of a query's relevant cards in the first 5 cards; **MRR@10**: 1/rank of
  the first relevant card in the first 10. A chunk counts for its card, each card once.
- Gate: fails if `rerank` drops more than **0.02** below `eval/retrieval/baseline.json`.

```bash
cd services/kb
python -m src.retrieval_gate --queries ../../eval/retrieval/queries.yaml     --write-baseline ../../eval/retrieval/baseline.json        # first time: set the baseline
python -m src.retrieval_gate --queries ../../eval/retrieval/queries.yaml     --baseline ../../eval/retrieval/baseline.json              # later: exit 1 if below
```

In pytest, `test_gate_against_the_real_knowledge_base` runs the same check when the queries
are labelled and `KB_EVAL_DATABASE_URL` points at a kb-db holding the real snapshot;
otherwise it skips and says what is missing. The three-way numbers go into DDR-002.

CI runs the CLI explicitly in the separate `retrieval gate (S14)` job, so the CI
gate cannot skip. It imports the already published card snapshot, builds a fresh
database with real embeddings, and checks the committed baseline. A second check
must reject a stricter temporary baseline. Snapshot setup and local commands are
documented in [`eval/retrieval/README.md`](../../eval/retrieval/README.md); no
additional database release assets are needed.

## On-demand ingest (#121)

`POST /ingest {"items": [RawItem, ...]}` (1-500) -> `{cards_added, cards_known, chunks_written, items_dropped}`.

The on-demand scout calls it after a deep search, so freshly scouted pages are searchable
before the validate workflow searches again. Same code as the scheduled job
(`libs/ingest`: normalise -> chunk -> passage embeddings with the kb model -> upsert), so
card and chunk ids match. Only **new** cards are written; cards already in kb-db are left
to the scheduled job (it has the whole store, these items may not). Nothing is deleted.
Embedding runs in a worker thread, so searches keep being answered.
