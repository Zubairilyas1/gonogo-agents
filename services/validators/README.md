# M9 Validation agents (`services/validators`)

S19 (this): **computed features**, the numbers each scorer combines with the model's
judgment under its rubric (Description 5.1). S20 adds the four parallel scorers and
`POST /score_all`.

## Features (`src/features.py`)

Pure functions of their inputs: a fixed knowledge-base snapshot always gives the same
features (and the same key order). Unknown inputs leave features out instead of guessing.
`tests/test_features.py` checks that **every feature named in the rubrics**
(`gonogo_rubrics.FEATURES`) is computed.

| Feature | From | Meaning |
|---|---|---|
| `n_sources` | evidence | distinct cards cited |
| `n_platforms` | evidence | distinct platforms (hackernews, github, yc ...) |
| `complaint_count` | evidence | quotes with complaint words (slow, broken, missing, can't, please add ...) |
| `missing_feature_count` | evidence | GitHub feature-request issues among the evidence |
| `competitor_count` | product similarities | products at least 0.75 similar to the idea |
| `top_competitor_similarity` | product similarities | the closest product |
| `gap_count` | analyst `/gaps` | open gaps the idea answers |
| `trend_growth`, `niche_trend`, `niche_launches_12m` | analyst niche | relative launch growth per month, label, launches in 12 months |
| `available_hours` | profile | hours/week x weeks x team size |
| `estimated_hours`, `hours_ratio` | idea estimate | only when an estimate exists |
| `skill_overlap`, `new_skill_count` | idea skills vs profile | share of needed skills the student has; skills to learn |
| `interest_overlap` | idea tags vs profile interests | share of the student's interests the idea touches |
| `compute_fit` | idea compute vs profile | laptop < free_gpu < paid |
| `goal` | profile | startup, portfolio or course_project |
| `risk_flags` | idea text | sensitive topics: health, children, finance, scraping, legal |
| `personal_data` | idea text | personal data such as messages, location, contacts |
| `platform_dependency` | idea text | platforms the idea depends on (Instagram, Slack, app stores ...) |

## Test

```bash
cd services/validators && python -m pytest
```
