# M7 Niche and trend analyst (`services/analyst`)

Groups the cards in kb-db into **named niches** (S16), follows each niche **month by
month** (S17) and lists **gaps**: needs users keep asking for that no product claims (S17).

## Run

```bash
KB_DATABASE_URL=postgresql+psycopg://kb:...@kb-db:5432/kb python -m src.cli   # a job after ingestion
GET /niches        # [{name, keywords, size, trend_slope, trend_label}], largest first
POST /gaps {"niche": null, "k": 10}   # -> {"gaps": [Gap], "usage": {...}}  (Zubair's contract)
```

The CLI runs clustering, then trends.

## How niches are found (`src/cluster.py`, `src/niches.py`)

1. **Card vector** = the average of the card's chunk embeddings (`avg(embedding)` in
   pgvector), normalised: cards are compared by meaning.
2. **KMeans** with k = sqrt(cards / 2), between 5 and 40 (1,865 cards -> 31 niches);
   fixed `random_state`, so the same cards always give the same niches.
3. **Keywords by c-TF-IDF** (as in BERTopic): all texts of a niche form one document; a word
   scores high if it is frequent in this niche and rare in the others. English stop words
   and words found in every niche are ignored.
4. **Name** = the top three keywords (`"notes, students, sync"`); a repeated name gets a
   number. Optional LLM labels can come later; keyword names need no model and are
   repeatable.
5. **Write** in one transaction: niches upserted by name, niches that no longer exist
   deleted (their cards' `niche_id` becomes NULL), every card gets `niche_id` and
   `niche_tags` (`["notes_students_sync"]`). Rerunning on the same cards changes nothing.

The kb service's `GET /stats` then shows cards per niche, and `POST /search` can filter by
niche name or tag.

## Trends (`src/trends.py`, S17)

Per niche, the last 12 months: **launches** (cards published in the month) and
**mentions** (their sources: listings and feedback), stored in `niche_stats`.
Slope = least-squares slope of monthly launches / mean launches (relative growth per month).

| Label | When |
|---|---|
| rising | slope >= +5 % a month |
| saturated | slope <= -5 % a month **and** at least 20 launches in the window (many launches, falling growth) |
| flat | otherwise, and with fewer than 5 launches in the window (too little data) |

## Gaps (`src/gaps.py`, `src/gaps_api.py`, S17)

Feedback (HN comments, GitHub feature requests) sits in chunk text as `Feedback: ...`.
A **gap** is a meaningful word (no stop words, no filler such as "please" or "feature",
not the niche's own name words) that at least **2 different feedback pieces** mention,
that **no product of the niche mentions in its name or summary**, and that is not just
part of a bigger gap ("mode" in "offline mode"). Each gap carries the chunk ids of its
feedback as `evidence_ids` (max 10), a real example quote and the niche's trend.
`gap_id` = `gap_<niche tag>_<word>`. No model is called: same data, same gaps.

Known limit: a generic word that appears in every one of the same feedback pieces (for
example the same template sentence) ties with the real need, and the tie is broken
alphabetically. Real feedback is phrased differently by different people, so this is
rare; a word-rarity weight across the whole knowledge base would fix it.

## Configuration

Same as the kb service: `KB_DATABASE_URL`, or `KB_POSTGRES_HOST` (default `kb-db`) /
`_PORT` / `_DB` / `_USER` / `_PASSWORD`.

## Test

```bash
cd services/analyst && python -m pytest   # TEST_KB_DATABASE_URL for the db tests (CI)
```

Five synthetic topics must come back as exactly five niches named with their own words;
in kb-db, niches are written, every card is linked, and a rerun keeps the same niches.
