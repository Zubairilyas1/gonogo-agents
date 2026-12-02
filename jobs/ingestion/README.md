# M6i Ingestion (`jobs/ingestion`)

Turns the scouts' raw items into **idea cards** (`gonogo_contracts.IdeaCard`) and
removes duplicates. Runs as a job after the scouts (CronJob, S08).

```bash
python -m src.cli --raw-dir data/raw --cards-dir data/cards   # or RAW_DIR / CARDS_DIR
```

Prints a JSON report: raw items read, bad lines, cards before/after, cards added,
sources added, comments attached, merged near-duplicates, dropped items by reason.

## Raw item -> card (`src/normalise.py`)

| Card field | From |
|---|---|
| `id` | `card_` + first 12 hex of sha1(canonical URL) |
| `url` | canonical product URL (`link`), else the item's own page |
| `name`, `summary` | title without "Show HN:" / "Launch HN:" / "(YC W26)", split at " - " or ": "; summary falls back to the Ask HN question, then the first sentence |
| `problem` | the question of an Ask HN; otherwise empty (not guessed) |
| `stage` | `launch_hn`, `yc` -> seed; `show_hn`, `repo` -> launched; `ask_hn` -> idea; else unknown |
| `niche_tags`, `customer` | empty: niches come from M7 (S16) |
| `text` | title + sanitised text, plus `Feedback: ...` for each comment |
| dates | `published_at`, `fetched_at` as dates |

**Feedback is not a card.** Hacker News comments and GitHub feature-request issues
(`FEEDBACK_KINDS`) are added to their parent's card as `Feedback: ...` text (complaints,
missing features) and listed as one more source. Feedback whose parent was never
collected is dropped (`comment_without_parent`, `issue_without_parent`).

**Canonical URL** (`src/urls.py`): https, lower-case host without `www.`, no trailing
slash, no fragment, no tracking parameters (`utm_*`, `ref`, `fbclid`, `gclid` ...),
remaining parameters sorted. So `http://www.StudyFlow.app/?utm_source=hn` and
`https://studyflow.app` are the same card.

## Dedupe

1. **Same canonical URL** -> same card id: the sources are combined.
2. **Near-identical name + summary** (`src/dedupe.py`): rapidfuzz `token_sort_ratio`
   above 90 (word order ignored). Keys under 15 characters never merge. Groups are
   built with union-find. The kept card: product URL first, then earliest published,
   then smallest id. The others' sources and text move to it.

## Output (`src/store.py`)

`cards.jsonl` and `card_sources.jsonl`, one line per row, sorted by card id: the
`cards` and `card_sources` tables of the knowledge base (S10/S12 load them into
kb-db). Files are replaced atomically (temporary file, then rename).

## Idempotent

Every run combines the existing store with **all** raw files. A story already
recorded (even if merged into another card) is skipped and a source is never added
twice, so running again over the same files changes nothing (tested byte for byte).

A real run on 114 Hacker News items (2026-12-01): 92 cards, 114 sources, 22 comments
attached; the second run added nothing and produced identical files.
With all three sources (2026-12-02): 1,543 raw items -> **1,464 cards** (1,189 YC,
183 GitHub, 92 Hacker News) and 52 feedback items (22 comments, 30 issues); the second
run again added nothing (same file checksums).

## Into kb-db: chunk, embed, index (S10)

With `KB_DATABASE_URL` set, the run also writes the store into kb-db (tables from
`services/kb`), in **one transaction**:

1. **cards**: new rows inserted, changed rows updated, identical rows not touched.
2. **card_sources**: new listings inserted (`(platform, kind, external_id)` is unique);
   a listing merged into another card moves to it.
3. Cards no longer in the store (merged away by dedupe) are deleted, with their chunks.
4. **chunks** (`src/chunk.py`): about 300 tokens each (220 words), 40 words of overlap,
   `chunk_id = <card_id>#c<N>` = the **evidence id**. Only new or changed chunk texts are
   embedded and written (`plan_chunks`); chunks a shorter text no longer has are deleted.
5. **ingestion_runs**: one row (run id, cards added, items dropped, start/finish).

Embeddings: BAAI/bge-small-en-v1.5 (384 numbers, CPU) through **fastembed** (ONNX
Runtime, no PyTorch, see `docs/decisions/DDR-004`). The model is built into the image,
because in Kubernetes only the tool layer may reach the internet.

Rerunning with the same store embeds nothing and adds nothing.

| Env var | Meaning |
|---|---|
| `KB_DATABASE_URL` | kb-db; unset = card files only |
| `MODEL_CACHE_DIR` | where the model lives (`/models` in the image) |

## Snapshot (S11)

The card store in one file, so the system never depends on a website being up:

```bash
scripts/kb_snapshot.sh export data/cards kb-snapshot-2026-12-02.tar.gz
scripts/kb_snapshot.sh import kb-snapshot-2026-12-02.tar.gz data/cards [--force]
gh release upload <tag> kb-snapshot-2026-12-02.tar.gz     # publish; never commit it
```

The archive holds `cards.jsonl`, `card_sources.jsonl` and `manifest.json` (counts per
source, SHA-256 per file). Import reads only those three names (no path tricks), checks
every checksum, validates every row against the contracts, and refuses to replace an
existing store without `--force`. Then run ingestion with `KB_DATABASE_URL` to chunk,
embed and index the restored cards.

Snapshot of 2026-12-02: **1,865 cards from 3 sources** (1,590 YC, 183 GitHub, 92 Hacker
News), 1,917 sources, 540 KB; restoring it gives byte-identical files.

## Test

```bash
cd jobs/ingestion && python -m pytest       # FakeEmbedder: no model download, no network
TEST_KB_DATABASE_URL=postgresql+psycopg://kb:kb@localhost:55433/kb_test python -m pytest
```

The `db` tests migrate an empty kb-db with `services/kb`'s own migrations first.
