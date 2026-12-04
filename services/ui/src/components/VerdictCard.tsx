import { animate, motion, useMotionValue, useReducedMotion, useTransform } from "motion/react";
import { useEffect, useState } from "react";
import { DIMENSIONS, type Dimension, type Evidence, GATES, type Verdict, type WhatIfIn } from "../api";
import { BAR_SPRING, QUIET_SPRING, staggerItemVariants, staggerListVariants } from "../motion";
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

const ACCENT_COLOR: Record<string, string> = {
  GO: "var(--go-text)",
  PIVOT: "var(--pivot-text)",
  "NO-GO": "var(--nogo-text)",
  INSUFFICIENT_EVIDENCE: "var(--insufficient-text)",
};

/** Only http(s) links: a javascript: or data: URL must never become a clickable link. */
export function isWebUrl(url: string): boolean {
  try {
    return ["http:", "https:"].includes(new URL(url).protocol);
  } catch {
    return false;
  }
}

type Lookup = (evidenceId: string) => Promise<Evidence | null>;

/** One evidence id; its source is looked up on click, then rendered as a verified external link chip. */
function EvidenceLink({ id, lookup }: { id: string; lookup?: Lookup }) {
  const [evidence, setEvidence] = useState<Evidence | null | undefined>(undefined);
  const [loading, setLoading] = useState(false);

  if (evidence && isWebUrl(evidence.url)) {
    return (
      <a
        href={evidence.url}
        target="_blank"
        rel="noopener noreferrer"
        title={evidence.quote}
        className="inline-flex items-center gap-1 rounded-md border border-[var(--border-strong)] bg-[var(--bg-subtle)] px-2 py-0.5 font-mono text-[0.72rem] text-[var(--accent)] hover:border-[var(--accent)] hover:no-underline"
      >
        {evidence.source}: {id}
        <span aria-hidden>↗</span>
      </a>
    );
  }

  if (!lookup || evidence === null) {
    return (
      <code className="inline-block rounded-md border border-[var(--border-subtle)] bg-[var(--bg-subtle)] px-2 py-0.5 text-[0.72rem] text-[var(--text-tertiary)]">
        {id}
      </code>
    );
  }

  return (
    <button
      type="button"
      disabled={loading}
      title="Click to resolve source URL"
      onClick={() => {
        setLoading(true);
        lookup(id)
          .then(setEvidence, () => setEvidence(null))
          .finally(() => setLoading(false));
      }}
      className="cursor-pointer rounded-md border border-[var(--border-subtle)] bg-[var(--bg-subtle)] px-2 py-0.5 font-mono text-[0.72rem] text-[var(--text-secondary)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] disabled:opacity-50"
    >
      {loading ? "Loading..." : id}
    </button>
  );
}

const pct = (x: number) => `${Math.round(x * 100)}%`;

/** Clean Apple-minimal horizontal score ruler with deterministic threshold markers. */
function ScoreRuler({ verdict }: { verdict: Verdict }) {
  const value = verdict.score ?? 0;
  const fill = ACCENT_COLOR[verdict.verdict] ?? "var(--accent)";
  return (
    <div className="grid gap-2" aria-hidden>
      <div className="relative h-2.5 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
        <motion.div
          className="h-full origin-left rounded-full"
          style={{ background: fill }}
          initial={{ scaleX: 0 }}
          animate={{ scaleX: verdict.score === null ? 0 : Math.max(0.02, Math.min(1, value / 100)) }}
          transition={BAR_SPRING}
        />
        <span
          className="absolute inset-y-0 w-px bg-[var(--border-strong)]"
          style={{ left: `${verdict.thresholds.T_no}%` }}
        />
        <span
          className="absolute inset-y-0 w-px bg-[var(--border-strong)]"
          style={{ left: `${verdict.thresholds.T_go}%` }}
        />
      </div>
      <div className="flex justify-between font-mono text-[0.68rem] text-[var(--text-tertiary)] tabular-nums">
        <span>0</span>
        <span>NO-GO &lt; {verdict.thresholds.T_no}</span>
        <span>GO ≥ {verdict.thresholds.T_go}</span>
        <span>100</span>
      </div>
    </div>
  );
}

/** Circular dial: the ring sweeps to the score while the number counts up. */
function ScoreDial({ verdict }: { verdict: Verdict }) {
  const reduce = useReducedMotion();
  const target = verdict.score ?? 0;
  const color = ACCENT_COLOR[verdict.verdict] ?? "var(--accent)";
  const value = useMotionValue(reduce ? target : 0);
  const label = useTransform(value, (v) => (verdict.score === null ? "—" : v.toFixed(1)));

  useEffect(() => {
    if (reduce || verdict.score === null) return;
    const controls = animate(value, target, { duration: 1.4, ease: [0.22, 1, 0.36, 1], delay: 0.15 });
    return () => controls.stop();
  }, [reduce, target, value, verdict.score]);

  const r = 46;
  return (
    <div className="relative grid h-32 w-32 shrink-0 place-items-center" aria-hidden>
      <svg viewBox="0 0 120 120" className="absolute inset-0 h-full w-full -rotate-90">
        <circle
          cx="60"
          cy="60"
          r={r}
          fill="none"
          stroke="var(--bg-subtle)"
          strokeWidth="9"
          strokeDasharray={verdict.score === null ? "3 7" : undefined}
        />
        {verdict.score !== null && (
        <motion.circle
          cx="60"
          cy="60"
          r={r}
          fill="none"
          stroke={color}
          strokeWidth="9"
          strokeLinecap="round"
          initial={{ pathLength: reduce ? target / 100 : 0 }}
          animate={{ pathLength: verdict.score === null ? 0 : Math.max(0.01, Math.min(1, target / 100)) }}
          transition={{ duration: 1.4, ease: [0.22, 1, 0.36, 1], delay: 0.15 }}
          style={{ filter: `drop-shadow(0 0 6px ${color})` }}
        />
        )}
      </svg>
      <div className="grid place-items-center leading-none">
        <motion.span
          className="font-mono text-[1.75rem] font-semibold tracking-tight tabular-nums"
          style={{ color }}
        >
          {label}
        </motion.span>
        <span className="mt-1 font-mono text-[0.6rem] tracking-widest text-[var(--text-tertiary)] uppercase">
          {verdict.score === null ? "no score" : "of 100"}
        </span>
      </div>
    </div>
  );
}

function barColor(value: number): string {
  if (value >= 3.5) return "var(--go-text)";
  if (value >= 2.5) return "var(--pivot-text)";
  return "var(--nogo-text)";
}

function DimensionBar({ value, delay = 0 }: { value: number; delay?: number }) {
  return (
    <span
      className="mt-1.5 block h-1.5 w-20 overflow-hidden rounded-full bg-[var(--bg-subtle)]"
      aria-hidden
    >
      <motion.span
        className="block h-full origin-left rounded-full"
        style={{ background: barColor(value) }}
        initial={{ scaleX: 0 }}
        animate={{ scaleX: Math.max(0.04, Math.min(1, value / 5)) }}
        transition={{ ...BAR_SPRING, delay }}
      />
    </span>
  );
}

interface Props {
  verdict: Verdict;
  lookup?: Lookup;
  onChallenge?: (dimension: Dimension, claim: string, evidenceIds: string[]) => Promise<void>;
  onWhatIf?: (change: WhatIfIn) => Promise<void>;
}

/** U6 verdict dossier; U10 when evidence was insufficient. */
export function VerdictCard({ verdict, lookup, onChallenge, onWhatIf }: Props) {
  const byDimension = new Map(verdict.scores.map((s) => [s.dimension, s]));
  const insufficient = verdict.verdict === "INSUFFICIENT_EVIDENCE";

  return (
    <motion.article
      aria-label="Verdict"
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={QUIET_SPRING}
      className="bezel-shell"
    >
      <div className="bezel-inner grid gap-7 p-6 sm:p-8">
      {/* Hero Verdict Summary */}
      <header className="grid gap-5 border-b border-[var(--border-subtle)] pb-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="grid gap-2.5">
            <p className="eyebrow">Verdict</p>
            <div className="flex flex-wrap items-center gap-2">
              <motion.span
                className="badge !px-3 !py-1 !text-sm"
                data-verdict={verdict.verdict}
                initial={{ scale: 0.6, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={{ type: "spring", stiffness: 420, damping: 18, delay: 0.25 }}
              >
                {insufficient ? "NOT ENOUGH EVIDENCE" : verdict.verdict}
              </motion.span>
              <motion.span
                className="badge"
                data-stability={verdict.stability}
                initial={{ opacity: 0, x: -6 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ ...QUIET_SPRING, delay: 0.4 }}
              >
                {verdict.stability === "BORDERLINE" ? "Borderline" : "Stable"}
              </motion.span>
            </div>
            <p className="text-sm text-[var(--text-secondary)]">
              Score:{" "}
              <strong className="font-mono font-semibold tabular-nums text-[var(--text-primary)]">
                {verdict.score === null ? "none (a gate failed)" : `${verdict.score.toFixed(1)} / 100`}
              </strong>
              {" · "}Confidence:{" "}
              <span className="font-mono tabular-nums text-[var(--text-primary)]">
                {pct(verdict.confidence)}
              </span>
              {" · "}GO from {verdict.thresholds.T_go}, NO-GO below {verdict.thresholds.T_no}
            </p>
          </div>

          <ScoreDial verdict={verdict} />
        </div>

        <ScoreRuler verdict={verdict} />
      </header>

      {/* Missing Evidence (U10) */}
      {insufficient && (
        <section
          aria-label="Missing evidence"
          className="grid gap-3 rounded-xl border border-[var(--insufficient-border)] bg-[var(--insufficient-bg)] p-5"
        >
          <h3>What was missing</h3>
          <ul className="m-0 grid gap-1.5 pl-4 text-sm text-[var(--text-secondary)]">
            {(verdict.missing.length ? verdict.missing : verdict.reasons).map((m, idx) => (
              <li key={`${idx}-${m}`}>{m}</li>
            ))}
          </ul>
          <p className="text-xs text-[var(--text-tertiary)]">
            Add these details to the idea, or try again after the knowledge base updates.
          </p>
        </section>
      )}

      {/* Key Reasons */}
      {verdict.reasons.length > 0 && (
        <section aria-label="Reasons" className="grid gap-2.5">
          <h3>Why</h3>
          <motion.ol
            variants={staggerListVariants}
            initial="initial"
            animate="animate"
            className="m-0 grid gap-1.5 pl-5 text-sm leading-relaxed text-[var(--text-secondary)]"
          >
            {verdict.reasons.map((r, idx) => (
              <motion.li key={`${idx}-${r}`} variants={staggerItemVariants}>
                {r}
              </motion.li>
            ))}
          </motion.ol>
        </section>
      )}

      {/* Deterministic Gates */}
      <section aria-label="Gates" className="grid gap-3">
        <h3>Gates</h3>
        <motion.ul
          variants={staggerListVariants}
          initial="initial"
          animate="animate"
          className="m-0 flex flex-wrap gap-2 p-0"
        >
          {GATES.map((g) => (
            <motion.li
              key={g}
              variants={staggerItemVariants}
              className="gate-chip"
              data-gate={g}
              data-status={verdict.gates[g]}
            >
              {g}: {GATE_TEXT[verdict.gates[g]]}
            </motion.li>
          ))}
        </motion.ul>
      </section>

      {/* Six-Dimension Breakdown Table */}
      <section className="grid gap-3">
        <h3>Dimension scores</h3>
        <div className="scrollbar-thin -mx-2 overflow-x-auto px-2">
          <table aria-label="Scores" className="w-full min-w-[700px]">
            <thead>
              <tr>
                <th scope="col">Dimension</th>
                <th scope="col">Score (0-5)</th>
                <th scope="col">Weight</th>
                <th scope="col">Confidence</th>
                <th scope="col">Why</th>
                <th scope="col">Evidence</th>
                {onChallenge && <th scope="col">Disagree?</th>}
              </tr>
            </thead>
            <tbody>
              {DIMENSIONS.map((d, row) => {
                const s = byDimension.get(d);
                const weakest = verdict.weakest_dimension === d;
                return (
                  <motion.tr
                    key={d}
                    data-dimension={d}
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ ...QUIET_SPRING, delay: 0.35 + row * 0.06 }}
                  >
                    <td className="font-medium whitespace-nowrap">
                      {LABEL[d]}
                      {weakest && (
                        <span className="ml-1.5 text-xs font-normal text-[var(--pivot-text)]">
                          (weakest)
                        </span>
                      )}
                    </td>
                    <td className="font-mono whitespace-nowrap tabular-nums">
                      {!s ? "not scored" : s.abstained ? "abstained" : s.score?.toFixed(1)}
                      {s && !s.abstained && s.score !== null && (
                        <DimensionBar value={s.score} delay={0.45 + row * 0.06} />
                      )}
                    </td>
                    <td className="font-mono tabular-nums text-[var(--text-secondary)]">
                      {verdict.weights[d]}%
                    </td>
                    <td className="font-mono tabular-nums text-[var(--text-secondary)]">
                      {s ? pct(s.confidence) : ""}
                    </td>
                    <td className="min-w-[12rem] text-sm leading-relaxed text-[var(--text-secondary)]">
                      {s?.reason}
                    </td>
                    <td>
                      <div className="flex flex-col items-start gap-1">
                        {s?.evidence_ids.map((id) => (
                          <EvidenceLink key={id} id={id} lookup={lookup} />
                        ))}
                      </div>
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
                  </motion.tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* What-If Path to GO */}
      {onWhatIf && verdict.verdict !== "GO" && (
        <WhatIfList options={verdict.what_would_make_go} onApply={onWhatIf} />
      )}

      {/* Sensitivity & Audit Provenance */}
      {verdict.sensitivity.runs > 0 && (
        <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
          Sensitivity: the verdict flipped in {verdict.sensitivity.flipped} of{" "}
          {verdict.sensitivity.runs} perturbed runs
          {verdict.sensitivity.flips.length > 0 && ` (${verdict.sensitivity.flips.join("; ")})`}.
        </p>
      )}

      <footer className="border-t border-[var(--border-subtle)] pt-4 font-mono text-[0.72rem] text-[var(--text-tertiary)]">
        <small>
          Idea {verdict.idea_id} v{verdict.version} · engine {verdict.versions.engine} · rubrics{" "}
          {verdict.versions.rubrics} · weights {verdict.versions.profile_weights}
        </small>
      </footer>
      </div>
    </motion.article>
  );
}
