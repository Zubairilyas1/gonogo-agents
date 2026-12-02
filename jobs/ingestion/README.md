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
| `stage` | `launch_hn` -> seed, `show_hn` -> launched, `ask_hn` -> idea, else unknown |
| `niche_tags`, `customer` | empty: niches come from M7 (S16) |
| `text` | title + sanitised text, plus `Feedback: ...` for each comment |
| dates | `published_at`, `fetched_at` as dates |

**Comments** are not cards: each one's text is added to its story's card as feedback
(complaints, missing features) and it is listed as one more source. A comment whose
story was never collected is dropped (`comment_without_story`).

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

## Test

```bash
cd jobs/ingestion && python -m pytest
```
