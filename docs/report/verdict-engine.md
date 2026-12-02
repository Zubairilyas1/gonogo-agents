# Verdict engine (draft report section, Z29)

Owner: Zubair (M11). Code: `services/verdict`, rules: `config/verdict.yaml`.

## Why deterministic

The models score; code decides. Each scorer returns a 0-5 score per dimension with evidence
ids and a confidence, and the verdict engine turns those six scores into GO, PIVOT, NO-GO or
INSUFFICIENT EVIDENCE with plain arithmetic. The same input always gives the same, byte-identical
verdict (sorted-key JSON), every rule is a number in one YAML file that is also mounted as a
ConfigMap, and the reasoning can be read back line by line (DDR-001).

## The rules, in order

1. **Gates.** Evidence: at least 3 sources from at least 2 different platforms (counted by site,
   so ten Hacker News posts are one platform). Then feasibility, risk and duplicate. A duplicate
   still passes if differentiation is at least 3.0. The first failed gate decides the verdict;
   later gates are recorded as `not_run`.
2. **Weighted score.** Six dimensions weighted by the student's goal (presets for startup,
   portfolio and course project; each sums to 100), scaled to 0-100.
3. **Confidence.** 0.7 x mean dimension confidence + 0.3 x min(1, sources / 5). Below 0.5 the
   verdict is INSUFFICIENT EVIDENCE, with the missing evidence listed.
4. **Label.** GO at 70 or above, NO-GO below 50, PIVOT between. A GO also needs every one of the
   first five dimensions at 1.5 or more (the floor), so one terrible dimension cannot hide behind
   good ones. Values are rounded to 6 decimals before comparing, so float noise never flips an
   exact 70.0 or 50.0.
5. **Challenge.** A supported objection costs 0.5 on its dimension (at most 1.0 per dimension) and
   0.1 confidence; the critic decides which objections are supported.
6. **Stability.** 14 re-runs: each weight +/- 20 % and the least confident score +/- 1. The verdict
   is stable when none of them changes the label; otherwise the card lists what flips it.
7. **What would make it GO.** Raising one or two dimensions in steps of 0.5 (at most +2.0), the
   engine returns up to three changes that give a stable GO, smallest first.

## Testing

93 tests at 98 % coverage, including the worked example from the guide (70.5 weighted score;
69.87 and 73.5/73.07 in the stability and what-if cases) and every threshold edge (70.0, 50.0,
1.5, 0.5). Two bugs were caught this way: rounding before the thresholds turned 3.4995 into 3.5,
and the container could not find its config path (found by the smoke test).

## Caching

The gateway caches verdicts in Redis under a key built from the idea version, the profile
version and the rubric and engine versions, so changing the profile or a rubric is a cache miss
and a stale verdict is never served (`X-Cache: HIT/MISS` shows which).
