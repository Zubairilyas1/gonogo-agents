import { motion } from "motion/react";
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

/** Only http(s) links: a javascript: or data: URL must never become a clickable link. */
export function isWebUrl(url: string): boolean {
  try {
    return ["http:", "https:"].includes(new URL(url).protocol);
  } catch {
    return false;
  }
}

type Lookup = (evidenceId: string) => Promise<Evidence | null>;

/** One evidence id; its source is looked up when clicked, then shown as a link. */
function EvidenceLink({ id, lookup }: { id: string; lookup?: Lookup }) {
  const [evidence, setEvidence] = useState<Evidence | null | undefined>(undefined);
  if (evidence && isWebUrl(evidence.url))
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

const RING: Record<string, string> = {
  GO: "var(--color-go)",
  PIVOT: "var(--color-pivot)",
  "NO-GO": "var(--color-nogo)",
  INSUFFICIENT_EVIDENCE: "var(--color-insufficient)",
};

/** Score out of 100 as an animated ring; the GO and NO-GO thresholds are tick marks. */
function ScoreRing({ verdict }: { verdict: Verdict }) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const value = verdict.score ?? 0;
  const tick = (t: number) => {
    const a = (t / 100) * 2 * Math.PI - Math.PI / 2;
    return { x1: 60 + Math.cos(a) * 44, y1: 60 + Math.sin(a) * 44, x2: 60 + Math.cos(a) * 60, y2: 60 + Math.sin(a) * 60 };
  };
  return (
    <div className="relative h-[136px] w-[136px] shrink-0" aria-hidden>
      <svg viewBox="0 0 120 120" className="h-full w-full -rotate-0">
        <circle cx="60" cy="60" r={r} fill="none" stroke="rgb(255 255 255 / 0.07)" strokeWidth="9" />
        <motion.circle
          cx="60"
          cy="60"
          r={r}
          fill="none"
          stroke={RING[verdict.verdict]}
          strokeWidth="9"
          strokeLinecap="round"
          strokeDasharray={c}
          transform="rotate(-90 60 60)"
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: c * (1 - value / 100) }}
          transition={{ duration: 1.2, ease: [0.22, 1, 0.36, 1] }}
          style={{ filter: `drop-shadow(0 0 8px ${RING[verdict.verdict]})` }}
        />
        {[verdict.thresholds.T_no, verdict.thresholds.T_go].map((t) => (
          <line key={t} {...tick(t)} stroke="rgb(255 255 255 / 0.35)" strokeWidth="1.5" />
        ))}
      </svg>
      <div className="absolute inset-0 grid place-content-center text-center">
        <span className="text-3xl font-semibold tracking-tight tabular-nums">
          {verdict.score === null ? "—" : Math.round(verdict.score)}
        </span>
        <span className="text-[0.65rem] tracking-widest text-[var(--color-faint)] uppercase">of 100</span>
      </div>
    </div>
  );
}

function Bar({ value }: { value: number }) {
  return (
    <span className="mt-1.5 block h-1.5 w-24 overflow-hidden rounded-full bg-white/[0.07]">
      <motion.span
        className="block h-full rounded-full bg-gradient-to-r from-[#8b7cff] to-[#22d3ee]"
        initial={{ width: 0 }}
        animate={{ width: `${(value / 5) * 100}%` }}
        transition={{ duration: 0.9, ease: "easeOut" }}
      />
    </span>
  );
}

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
    <motion.article
      aria-label="Verdict"
      className="glass panel grid gap-7 !p-7"
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, ease: "easeOut" }}
    >
      <header className="flex flex-wrap items-center gap-6">
        <ScoreRing verdict={verdict} />
        <div className="grid flex-1 gap-3">
          <div className="flex flex-wrap items-center gap-2">
        <span className="badge" data-verdict={verdict.verdict}>
          {insufficient ? "NOT ENOUGH EVIDENCE" : verdict.verdict}
        </span>{" "}
        <span className="badge" data-stability={verdict.stability}>
          {verdict.stability === "BORDERLINE" ? "Borderline" : "Stable"}
        </span>
          </div>
        <p className="text-sm text-[var(--color-muted)]">
          Score: {verdict.score === null ? "none (a gate failed)" : `${verdict.score.toFixed(1)} / 100`}
          {" · "}Confidence: {pct(verdict.confidence)}
          {" · "}GO from {verdict.thresholds.T_go}, NO-GO below {verdict.thresholds.T_no}
        </p>
        </div>
      </header>

      {insufficient && (
        <section aria-label="Missing evidence" className="grid gap-3 rounded-2xl border border-[var(--color-line)] bg-white/[0.02] p-5">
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
        <section aria-label="Reasons" className="grid gap-3">
          <h3>Why</h3>
          <ol>
            {verdict.reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ol>
        </section>
      )}

      <section aria-label="Gates" className="grid gap-3">
        <h3>Gates</h3>
        <ul className="!flex flex-wrap !gap-2 !pl-0">
          {GATES.map((g) => (
            <li key={g} data-gate={g} data-status={verdict.gates[g]}>
              {g}: {GATE_TEXT[verdict.gates[g]]}
            </li>
          ))}
        </ul>
      </section>

      <div className="scrollbar-thin -mx-2 overflow-x-auto px-2">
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
                <td className="whitespace-nowrap tabular-nums">
                  {!s ? "not scored" : s.abstained ? "abstained" : s.score?.toFixed(1)}
                  {s && !s.abstained && s.score !== null && <Bar value={s.score} />}
                </td>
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
      </div>

      {onWhatIf && verdict.verdict !== "GO" && (
        <WhatIfList options={verdict.what_would_make_go} onApply={onWhatIf} />
      )}

      {verdict.sensitivity.runs > 0 && (
        <p className="text-sm text-[var(--color-muted)]">
          Sensitivity: the verdict flipped in {verdict.sensitivity.flipped} of{" "}
          {verdict.sensitivity.runs} perturbed runs
          {verdict.sensitivity.flips.length > 0 && ` (${verdict.sensitivity.flips.join("; ")})`}.
        </p>
      )}
      <footer className="border-t border-[var(--color-line)] pt-4 text-[var(--color-faint)]">
        <small>
          Idea {verdict.idea_id} v{verdict.version} · engine {verdict.versions.engine} · rubrics{" "}
          {verdict.versions.rubrics} · weights {verdict.versions.profile_weights}
        </small>
      </footer>
    </motion.article>
  );
}
