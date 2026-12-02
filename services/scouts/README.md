# M4 Scout agents (`services/scouts`)

Scouts bring in new data from public sources. They **never** open a connection to the
internet themselves: every request goes through the tool layer (M5, `POST /fetch`),
which applies the allow-list, robots.txt, rate limits, cache and sanitiser.

| Source | `--source` | Status |
|---|---|---|
| Hacker News (Show HN, Ask HN, Launch HN, comments) | `hn` | S06 |
| GitHub, YC directory | `github`, `yc` | S07 |

## Run a scout

```bash
TOOLS_URL=http://tools:8000 python -m src.cli --source hn
python -m src.cli --source hn --show 60 --ask 30 --launch 50 --comments 1 --run-id my-run
```

Writes one JSON line per item to `$RAW_DIR/<source>/<run_id>.jsonl`, prints a JSON
summary on stderr (stdout carries the trace records), and exits 1 if nothing was
collected. In Kubernetes this runs as a CronJob (S08) with `RAW_DIR` on a volume.

## Hacker News scout

| Step | Through M5 | Pages |
|---|---|---|
| Launch HN stories | one Algolia search page (`hn.algolia.com`, title must start with "Launch HN:") | 1 |
| Show HN / Ask HN ids | Firebase `showstories.json`, `askstories.json` | 2 |
| Each story | Firebase `item/<id>.json` | `--show` + `--ask` |
| First replies of Show HN stories (complaints, missing features) | Firebase `item/<id>.json` | until no page is left |

- Deleted, dead and unknown items are skipped; a failed fetch is counted and skipped.
- Comments fill the pages that are left and stop when M5 reports `pages_left: 0`. If the
  budget is used up earlier, the scout stops and keeps what it has
  (`stopped_by_budget: true`).
- Text is M5's sanitised `clean_text`; sanitiser `flags` are kept on each item.
- No usernames or other personal data are stored. Each item keeps its public URL.
- Every fetch writes a trace record (`libs/tracing`, agent `scout_hn`, kind `tool_call`).

A real run on 2026-12-01 through a local tool layer: **114 items** (60 Show HN, 26 Ask HN,
6 Launch HN, 22 comments) in 120 pages, 0 failures.

## Raw item (`src/raw.py`, read by ingestion S09)

```json
{ "source": "hackernews", "kind": "story", "external_id": "41234567",
  "url": "https://news.ycombinator.com/item?id=41234567", "link": "https://product.example.com",
  "title": "Show HN: ...", "text": "sanitised text", "tags": ["show_hn"],
  "score": 87, "comment_count": 12, "parent_id": null,
  "published_at": "2026-11-30T10:00:00Z", "fetched_at": "...", "run_id": "scout-hn-...",
  "flags": [] }
```

`kind` is one of `story`, `comment`, `repo`, `issue`, `company`.

## Configuration

| Env var | Default | Meaning |
|---|---|---|
| `TOOLS_URL` | none (required) | tool layer, e.g. `http://tools:8000` |
| `RAW_DIR` | `data/raw` (`/data/raw` in the image) | where raw items are written |
| `AGENTOPS_URL` | unset | M13 for trace records; unset = stdout only |

## Test

```bash
cd services/scouts && python -m pytest   # fake tool layer, no network
```
