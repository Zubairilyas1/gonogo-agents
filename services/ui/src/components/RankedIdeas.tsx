import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import type { RankedIdea, VerdictLabel } from "../api";
import { BAR_SPRING, drawerVariants, staggerItemVariants, staggerListVariants } from "../motion";

const BADGE: Record<VerdictLabel, string> = {
  GO: "GO",
  PIVOT: "PIVOT",
  "NO-GO": "NO-GO",
  INSUFFICIENT_EVIDENCE: "NOT ENOUGH EVIDENCE",
};

const BAR_COLOR: Record<VerdictLabel, string> = {
  GO: "var(--go-text)",
  PIVOT: "var(--pivot-text)",
  "NO-GO": "var(--nogo-text)",
  INSUFFICIENT_EVIDENCE: "var(--insufficient-text)",
};

/** U2: discovered ideas, ranked best first, with double-bezel cards, score bar, stability, and expandable text. */
export function RankedIdeas({ ideas }: { ideas: RankedIdea[] }) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  if (ideas.length === 0) {
    return (
      <div className="bezel-shell">
        <div className="bezel-inner p-6 text-sm text-[var(--text-secondary)]">
          No ideas came out of this run. Try broadening your niche or updating your profile constraints.
        </div>
      </div>
    );
  }

  return (
    <motion.ol
      aria-label="Ranked ideas"
      variants={staggerListVariants}
      initial="initial"
      animate="animate"
      className="m-0 grid list-none gap-3.5 p-0"
    >
      {ideas.map((idea, index) => {
        const isOpen = Boolean(expanded[idea.idea_id]);
        const normalized = idea.score === null ? 0 : idea.score <= 5 ? idea.score / 5 : idea.score / 100;
        return (
          <motion.li key={idea.idea_id} variants={staggerItemVariants} className="bezel-shell">
            <div className="bezel-inner grid gap-3.5 p-5 sm:p-6">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex min-w-0 items-start gap-3.5">
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] font-mono text-xs font-semibold tabular-nums text-[var(--text-secondary)]">
                    {String(idea.rank || index + 1).padStart(2, "0")}
                  </span>
                  <div className="grid gap-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`badge badge-${idea.verdict.toLowerCase()}`}
                        data-verdict={idea.verdict}
                      >
                        {BADGE[idea.verdict]}
                      </span>
                      {idea.stability && (
                        <span className="badge" data-stability={idea.stability}>
                          {idea.stability === "BORDERLINE" ? "Borderline" : "Stable"}
                        </span>
                      )}
                    </div>
                    <strong className="font-[var(--font-display)] text-base font-semibold tracking-tight text-[var(--text-primary)]">
                      {idea.title}
                    </strong>
                  </div>
                </div>

                {idea.score !== null && (
                  <div className="grid justify-items-end gap-1.5">
                    <span className="font-mono text-sm font-semibold tabular-nums text-[var(--text-primary)]">
                      ({idea.score.toFixed(0)} / 100)
                    </span>
                    <span className="block h-1.5 w-24 overflow-hidden rounded-full bg-[var(--bg-subtle)]" aria-hidden>
                      <motion.span
                        className="block h-full origin-left rounded-full"
                        style={{ background: BAR_COLOR[idea.verdict] }}
                        initial={{ scaleX: 0 }}
                        animate={{ scaleX: Math.max(0.03, Math.min(1, normalized)) }}
                        transition={BAR_SPRING}
                      />
                    </span>
                  </div>
                )}
              </div>

              <p className="text-sm leading-relaxed text-[var(--text-secondary)]">{idea.reason}</p>

              {idea.text.trim().length > 0 && (
                <div className="border-t border-[var(--border-subtle)] pt-2.5">
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    onClick={() => setExpanded((prev) => ({ ...prev, [idea.idea_id]: !prev[idea.idea_id] }))}
                    className="btn-ghost !px-0 !py-1 !text-xs text-[var(--accent)] hover:!bg-transparent"
                  >
                    {isOpen ? "Hide full description ▴" : "Read full description ▾"}
                  </button>
                  <AnimatePresence initial={false}>
                    {isOpen && (
                      <motion.p
                        variants={drawerVariants}
                        initial="initial"
                        animate="animate"
                        exit="exit"
                        className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]"
                      >
                        {idea.text}
                      </motion.p>
                    )}
                  </AnimatePresence>
                </div>
              )}
            </div>
          </motion.li>
        );
      })}
    </motion.ol>
  );
}
