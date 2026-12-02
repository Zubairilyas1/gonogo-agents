/** Test data shared by the component tests. */
import type { Verdict } from "./api";

const SCORE = { confidence: 0.8, reason: "", rubric_version: "x@v1", model: "m", abstained: false };

export const GO: Verdict = {
  idea_id: "idea_1",
  version: 1,
  run_id: "run_1",
  verdict: "GO",
  stability: "BORDERLINE",
  score: 72.4,
  confidence: 0.81,
  gates: { evidence: "pass", feasibility: "pass", risk: "pass", duplicate: "pass" },
  reasons: ["score 72.4 is at least T_go 70"],
  missing: [],
  weights: { demand_pain: 25, competition: 15, differentiation: 15, feasibility: 20, risk: 10,
             learning: 15 },  // prettier-ignore
  thresholds: { T_go: 70, T_no: 50, floor: 1.5 },
  scores: [
    { ...SCORE, dimension: "demand_pain", score: 4.2, evidence_ids: ["card_aaaaaaaaaaaa#c0"],
      reason: "students ask for it" },
    { ...SCORE, dimension: "competition", score: 2.5, evidence_ids: ["card_bbbbbbbbbbbb#c1"] },
    { ...SCORE, dimension: "differentiation", score: 3.0, evidence_ids: ["card_bbbbbbbbbbbb#c1"] },
    { ...SCORE, dimension: "feasibility", score: 4.0, evidence_ids: ["card_cccccccccccc#c0"] },
    { ...SCORE, dimension: "risk", score: 4.5, evidence_ids: ["card_cccccccccccc#c0"] },
    { ...SCORE, dimension: "learning", score: null, evidence_ids: [], abstained: true },
  ],
  weakest_dimension: "competition",
  what_would_make_go: [],
  sensitivity: { runs: 20, flipped: 3, flips: ["competition -0.5"] },
  versions: { engine: "m11@v1", rubrics: "r1", profile_weights: "w1" },
};
