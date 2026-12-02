import { useState } from "react";
import { DIMENSIONS, type Dimension, type Evidence, GATES, type Verdict, type WhatIfIn } from "../api";
import { ChallengeButton } from "./ChallengeButton";
import { WhatIfList } from "./WhatIfList";

const LABEL: Record<string, string> = {
  demand_pain: "Demand / pain",
  competition: "Competition",
  differentiation: "Differentiation",
  feasibility: "Feasibility",
  risk: "Risk",
  learning: "Learning value",
};
const GATE_TEXT = { pass: "passed", fail: "FAILED", not_run: "not run" } as const;

type Lookup = (evidenceId: string) => Promise<Evidence | null>;

/** One evidence id; its source is looked up when clicked, then shown as a link. */
function EvidenceLink({ id, lookup }: { id: string; lookup?: Lookup }) {
  const [evidence, setEvidence] = useState<Evidence | null | undefined>(undefined);
  if (evidence)
    return (
      <a href={evidence.url} target="_blank" rel="noopener noreferrer" title={evidence.quote}>
        {evidence.source}: {id}
      </a>
    );
  if (!lookup || evidence === null) return <code>{id}</code>;
  return (
    <button type="button" onClick={() => lookup(id).then(setEvidence)}>
      {id}
    </button>
  );
}

const pct = (x: number) => `${Math.round(x * 100)}%`;

/** U6 verdict card; U10 when the evidence was not enough. */
interface Props {
  verdict: Verdict;
  lookup?: Lookup;
  /** U8: given, each scored dimension gets a Challenge button. */
  onChallenge?: (dimension: Dimension, claim: string, evidenceIds: string[]) => Promise<void>;
  /** U7: given, the what-would-make-GO list can be applied as a new version. */
  onWhatIf?: (change: WhatIfIn) => Promise<void>;
}

export function VerdictCard({ verdict, lookup, onChallenge, onWhatIf }: Props) {
  const byDimension = new Map(verdict.scores.map((s) => [s.dimension, s]));
  const insufficient = verdict.verdict === "INSUFFICIENT_EVIDENCE";
  return (
    <article aria-label="Verdict">
      <header>
        <span className="badge" data-verdict={verdict.verdict}>
          {insufficient ? "NOT ENOUGH EVIDENCE" : verdict.verdict}
        </span>{" "}
        <span className="badge" data-stability={verdict.stability}>
          {verdict.stability === "BORDERLINE" ? "Borderline" : "Stable"}
        </span>
        <p>
          Score: {verdict.score === null ? "none (a gate failed)" : `${verdict.score.toFixed(1)} / 100`}
          {" · "}Confidence: {pct(verdict.confidence)}
          {" · "}GO from {verdict.thresholds.T_go}, NO-GO below {verdict.thresholds.T_no}
        </p>
      </header>

      {insufficient && (
        <section aria-label="Missing evidence">
          <h3>What was missing</h3>
          <ul>
            {(verdict.missing.length ? verdict.missing : verdict.reasons).map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
          <p>Add these details to the idea, or try again after the knowledge base updates.</p>
        </section>
      )}

      {verdict.reasons.length > 0 && (
        <section aria-label="Reasons">
          <h3>Why</h3>
          <ol>
            {verdict.reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ol>
        </section>
      )}

      <section aria-label="Gates">
        <h3>Gates</h3>
        <ul>
          {GATES.map((g) => (
            <li key={g} data-gate={g} data-status={verdict.gates[g]}>
              {g}: {GATE_TEXT[verdict.gates[g]]}
            </li>
          ))}
        </ul>
      </section>

      <table aria-label="Scores">
        <thead>
          <tr>
            <th>Dimension</th>
            <th>Score (0-5)</th>
            <th>Weight</th>
            <th>Confidence</th>
            <th>Why</th>
            <th>Evidence</th>
            {onChallenge && <th>Disagree?</th>}
          </tr>
        </thead>
        <tbody>
          {DIMENSIONS.map((d) => {
            const s = byDimension.get(d);
            const weakest = verdict.weakest_dimension === d;
            return (
              <tr key={d} data-dimension={d}>
                <td>
                  {LABEL[d]}
                  {weakest && " (weakest)"}
                </td>
                <td>{!s ? "not scored" : s.abstained ? "abstained" : s.score?.toFixed(1)}</td>
                <td>{verdict.weights[d]}%</td>
                <td>{s ? pct(s.confidence) : ""}</td>
                <td>{s?.reason}</td>
                <td>
                  {s?.evidence_ids.map((id) => (
                    <EvidenceLink key={id} id={id} lookup={lookup} />
                  ))}
                </td>
                {onChallenge && (
                  <td>
                    {s && !s.abstained && (
                      <ChallengeButton
                        score={s}
                        onChallenge={(claim) => onChallenge(d, claim, s.evidence_ids)}
                      />
                    )}
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>

      {onWhatIf && verdict.verdict !== "GO" && (
        <WhatIfList options={verdict.what_would_make_go} onApply={onWhatIf} />
      )}

      {verdict.sensitivity.runs > 0 && (
        <p>
          Sensitivity: the verdict flipped in {verdict.sensitivity.flipped} of{" "}
          {verdict.sensitivity.runs} perturbed runs
          {verdict.sensitivity.flips.length > 0 && ` (${verdict.sensitivity.flips.join("; ")})`}.
        </p>
      )}
      <footer>
        <small>
          Idea {verdict.idea_id} v{verdict.version} · engine {verdict.versions.engine} · rubrics{" "}
          {verdict.versions.rubrics} · weights {verdict.versions.profile_weights}
        </small>
      </footer>
    </article>
  );
}
