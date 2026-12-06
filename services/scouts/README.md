# M4 Scout agents (`services/scouts`)

Scouts bring in new data from public sources. They **never** open a connection to the
internet themselves: every request goes through the tool layer (M5, `POST /fetch`),
which applies the allow-list, robots.txt, rate limits, cache and sanitiser.

| Source | `--source` | Status |
|---|---|---|
| Hacker News (Show HN, Ask HN, Launch HN, comments) | `hn` | S06 |
| GitHub (repositories by topic, feature-request issues) | `github` | S07 |
| Y Combinator companies (open yc-oss API) | `yc` | S07 |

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

## On demand: `POST /scout` (S08, the orchestrator's deep search)

```json
{ "query": "offline lecture notes", "max_pages": 40 }
-> { "pages_fetched": 2, "cards_added": 37, "usage": { "cost_usd": 0.0, ... } }
```

Request and response mirror Zubair's `ScoutRequest` / `ScoutResponse` contracts.
Only sources that can be searched by a question run: Hacker News (Algolia relevance
search) and GitHub (repository search), one page each, while `max_pages` lasts. YC is
read in whole batches, so it stays on the schedule.

- **A failing source is logged and skipped; the others still run** (malformed answer,
  tool layer unreachable ...). Refused pages are counted inside each scout.
- New items go to `$RAW_DIR/<source>/scout-ondemand-...jsonl` and become searchable after
  the next ingestion run (see "Known limits").
- Without `TOOLS_URL` the endpoint answers 503.

## Schedule (`k8s/cronjobs.yaml`)

| CronJob | Schedule | Command |
|---|---|---|
| `scout-hn` | every 6 hours | `python -m src.cli --source hn` |
| `scout-github` | daily 02:30 | `--source github` |
| `scout-yc` | Mondays 03:00 | `--source yc` |
| `ingestion` (jobs/ingestion) | every 6 hours at :45 | raw items -> cards -> kb-db |

All: `concurrencyPolicy: Forbid`, a deadline, non-root, no privilege escalation,
requests and limits, the shared volume `scout-data`. Scout pods have `TOOLS_URL` and no
other way out (NetworkPolicy). Ingestion reads `KB_DATABASE_URL` from the Secret
`kb-db` (key `database-url`). `tests/test_cronjobs.py` checks all of this.

## Known limits

- On-demand items are searchable only after ingestion runs (the CronJob, every 6 hours).
  For the deep search to see them at once, ingestion needs to run right after
  `/scout` (integration, Z27).
- The schedules are first guesses; measure and adjust (Z26).

## GitHub scout (`--source github [--topics a,b] [--issue-repos 10]`)

| Step | Through M5 | Searches |
|---|---|---|
| Repositories per topic | `search/repositories?q=topic:<t> stars:>=50`, by stars, 50 per page | one per topic |
| Feature requests | `search/issues` for the most-starred repositories, 5 per query, open issues labelled `enhancement,"feature request",feature-request,feature,"type: feature"` (comma = OR in GitHub search) | one per 5 repositories |

- Forks and archived repositories are skipped. `link` is the repository's homepage, so
  ingestion can match it with the same product from another source.
- Issues are `kind: issue` with `parent_id = owner/repo`: missing-feature evidence.
- The GitHub token is **not** in the scout: the tool layer adds it for `api.github.com`
  from its own Secret (`GITHUB_TOKEN`). Without a token GitHub allows 10 searches a
  minute; a refused search is counted in `failed` and the run continues.

## YC scout (`--source yc [--batches 8]`)

ycombinator.com's robots.txt disallows `/companies?*` (the directory search) and the
list is built by JavaScript, so the scout reads the open **yc-oss API**
(`yc-oss.github.io/api`, documented JSON, updated daily): `meta.json`, then the newest
batches that have companies (about 200 companies, 340 KB each; the all-in-one file is
11 MB, above the tool layer's limit). Title `Name - one-liner`, text the long
description, `link` the company website, `url` its YC page, tags batch / industry /
status / tags. YC partners' names are personal data and are not stored. yc-oss is a
community project, not run by YC.

Real runs through a local tool layer (2026-12-02): YC 8 batches **1,189 companies** in
9 pages; GitHub `note-taking,self-hosted` **95 repositories + 30 feature requests**
without a token; with Hacker News, **1,543 raw items from 3 sources**.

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
| `RAW_DIR` | `data/raw` (`/data/raw` in the image) | where raw items are written (CLI and `POST /scout`) |
| `AGENTOPS_URL` | unset | M13 for trace records; unset = stdout only |

## Test

```bash
cd services/scouts && python -m pytest   # fake tool layer, no network
```

## On-demand results are searchable at once (#121)

With `KB_URL` set (e.g. `http://kb:8000`), `POST /scout` writes its raw file as before and
then sends the new items to kb `POST /ingest`; `cards_added` in the answer is kb's count of
new searchable cards. If kb cannot be reached the scout still succeeds, the raw file is
picked up by the next scheduled ingestion, and `cards_added` is 0. Without `KB_URL` (local
development) `cards_added` counts raw items.
