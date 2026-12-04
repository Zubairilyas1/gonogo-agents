# DDR-002: Hybrid search with reranking for evidence retrieval

| | |
|---|---|
| **Status** | Accepted (measured) |
| **Date** | 2026-12-04 |
| **Task** | S13 (hybrid search), measured by S14 (retrieval quality gate) |

**Context.** Every score must cite evidence from the knowledge base, so the evidence a
search returns decides what the scorers can see. Three pipelines were possible with the
same data and model (BAAI/bge-small-en-v1.5 via fastembed, DDR-004):

1. **Vector only**: pgvector HNSW, cosine distance to the embedded question.
2. **Hybrid**: vector top 50 and Postgres full-text top 50 (`websearch_to_tsquery`,
   `ts_rank_cd`), fused with Reciprocal Rank Fusion (k = 60).
3. **Hybrid + rerank**: the fused top 30 reordered by a cross-encoder
   (ms-marco-MiniLM-L-6-v2, ONNX), which reads question and passage together.

**How it was measured.** 20 questions in `eval/retrieval/queries.yaml`; for each, the cards
that answer it were **chosen by hand** by Samiullah, reading the cards (63 relevant cards in
total, 1-6 per question; never copied from search results). The questions cover 12 topics
and five kinds: A exact name (2), B problem in other words (5), C specific need (5),
D market (7), E user feedback (1). Run on the real knowledge base (snapshot 2026-12-02:
1,865 cards, 2,019 chunks) restored into pgvector 0.8 and indexed by the ingestion job,
with `python -m src.retrieval_gate` (services/kb). A chunk counts for its card, each card
once. **Recall@5**: share of a question's relevant cards in the first five. **MRR@10**:
1 / rank of the first relevant card in the first ten, 0 if none.

**Results.**

| Pipeline | Recall@5 | MRR@10 |
|---|---|---|
| Vector only | 0.354 | 0.379 |
| Hybrid (RRF) | 0.379 | 0.450 |
| **Hybrid + rerank** | **0.480** | **0.595** |

MRR@10 by kind of question:

| Kind | n | Vector | Hybrid | Hybrid + rerank |
|---|---|---|---|---|
| A exact name | 2 | 1.00 | 1.00 | 1.00 |
| B problem in other words | 5 | 0.13 | 0.13 | 0.28 |
| C specific need | 5 | 0.49 | 0.62 | 0.80 |
| D market | 7 | 0.36 | 0.46 | 0.64 |
| E user feedback | 1 | 0.00 | 0.00 | 0.00 |

**Decision.** Keep **hybrid + rerank** as the pipeline `/search` serves. It is the best on
both metrics: against vector only, Recall@5 +0.13 and MRR@10 +0.22; the first relevant
card moves on average from about rank 3 to rank 2. Full text adds exact terms the small
embedding model blurs (legal contracts: MRR 0.25 -> 1.0); the cross-encoder gives the
largest gain on questions with several details (specific need 0.49 -> 0.80, market
0.36 -> 0.64). Its cost is one CPU pass over 30 passages per search.

**The gate.** `eval/retrieval/baseline.json` holds the hybrid + rerank numbers; the gate
fails if a change lowers Recall@5 or MRR@10 by more than 0.02.

**Limits (honest).**
- Problems described **in other words** stay weak (MRR 0.28): five questions find no
  relevant card in the top ten with any pipeline (forgetting lecture content, patient
  paperwork, doctors typing notes, finding code vulnerabilities, the PDF feature request).
  Likely causes: short YC one-line summaries, a small embedding model, and only 52
  feedback items in the base.
- Reranking is not better everywhere: for "AI phone agent that answers customer calls"
  hybrid ranks a relevant card first and rerank second (MRR 1.0 -> 0.5).
- 20 questions labelled by one person: the numbers show direction and size, not a
  precise score; a second labeller would make them firmer.

**Next.** More feedback data (GitHub issues, HN comments) for the feedback and
problem-wording questions; try a larger embedding model only if the gate shows it pays.
