# M7 Niche and trend analyst (`services/analyst`)

S16 (this): group the cards in kb-db into **named niches**. S17 adds monthly trends and the
gap list (`POST /gaps`, Zubair's `GapsRequest` / `GapsResponse`).

## Run

```bash
KB_DATABASE_URL=postgresql+psycopg://kb:...@kb-db:5432/kb python -m src.cli   # a job after ingestion
GET /niches        # [{name, keywords, size, trend_slope, trend_label}], largest first
```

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

## Configuration

Same as the kb service: `KB_DATABASE_URL`, or `KB_POSTGRES_HOST` (default `kb-db`) /
`_PORT` / `_DB` / `_USER` / `_PASSWORD`.

## Test

```bash
cd services/analyst && python -m pytest   # TEST_KB_DATABASE_URL for the db tests (CI)
```

Five synthetic topics must come back as exactly five niches named with their own words;
in kb-db, niches are written, every card is linked, and a rerun keeps the same niches.
