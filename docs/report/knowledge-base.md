# Knowledge base (draft report section, S35)

Owner: Samiullah (M5 to M7). For Zubair to assemble into the final report.
Figures are from the ingestion run of 2026-12-02 (snapshot `kb-snapshot-2026-12-02.tar.gz`).

## Sources

| Source | Scout | Schedule | What becomes a card |
|---|---|---|---|
| Y Combinator companies | `scout-yc` (yc-oss public JSON on GitHub Pages) | weekly | each company |
| GitHub | `scout-github` (search API by topic, feature-request issues) | daily | each repository; issues become feedback |
| Hacker News | `scout-hn` (official Firebase API, Show HN / Ask HN) | every 6 h | each story; comments become feedback |

All fetching goes through the tools service: an allow-list of hosts (checked again on every
redirect), robots.txt (RFC 9309, wildcards included), a token bucket per domain, a page budget
per run, a Redis cache, and a sanitiser that strips hidden text and instructions aimed at
models before anything is stored. yc-oss replaced scraping the YC site, which its robots
rules and terms do not allow.

## Pipeline

raw JSON lines → normalise (one card schema, canonical URLs, stage from tags) → dedupe
(RapidFuzz name similarity above 90 joins records of one product) → chunk (220 words,
40 overlap, id `card_id#cN`) → embed (bge-small-en-v1.5 via fastembed, 384 dimensions,
DDR-004) → Postgres with pgvector (HNSW) and a full-text index (GIN). Each run is logged in
`ingestion_runs`; the whole base exports to a checksummed snapshot for CI and recovery.

## Counts (2026-12-02)

| | Count |
|---|---|
| Source records | 1,917 |
| Cards | 1,865 (Y Combinator 1,590, GitHub 183, Hacker News 92) |
| Feedback attached to cards | 52 (GitHub issues 30, Hacker News comments 22) |
| Stage | seed 1,596, launched 243, idea 26 |
| Published 2025-2026 | 1,600 of 1,865 (86%) |
| Median card length | 63 words |

Coverage is uneven: most cards are recent YC companies, and feedback (what users ask for) is
thin, which limits gap finding (M7). More GitHub issue and HN comment fetching is the
cheapest fix.

## Retrieval

Search fuses vector and full-text results with Reciprocal Rank Fusion, then a cross-encoder
(ms-marco-MiniLM-L-6-v2) reranks the best 30. Every result is an evidence id that resolves to
its quote and source URL, which is what lets scorers cite evidence.

| Pipeline | Recall@5 | MRR@10 |
|---|---|---|
| Vector only | 0.354 | 0.379 |
| Hybrid (RRF) | 0.379 | 0.450 |
| **Hybrid + rerank** | **0.480** | **0.595** |

20 hand-labelled questions (63 relevant cards) on the 2026-12-02 knowledge base. Reranking
gives the largest gains on detailed and market questions; problems described in other
words stay weak (MRR 0.28). Full analysis and limits: `docs/decisions/DDR-002-hybrid-search.md`.

## Niches, trends, gaps (M7)

KMeans on card embeddings (k from the card count, 5 to 40) named by class-based TF-IDF
keywords; the run on this snapshot gave 31 niches, some with overlapping names (several
around "agents"), which an optional LLM label would tidy. Trends: a 12-month series per niche
with a relative slope (rising at +0.05, saturated at -0.05 with at least 20 launches). Gaps:
themes repeated in feedback that no product in the niche claims to solve.

## Freshness and drift

`GET /stats` reports card age per source and niche coverage; the drift report (S29) adds
the week-over-week shift of verdicts on the labelled ideas and is shown on the dashboard.
