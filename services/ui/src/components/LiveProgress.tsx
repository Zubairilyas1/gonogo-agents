import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useState } from "react";
import type { Progress } from "../events";
import { drawerVariants, FLUID_SPRING, QUIET_SPRING } from "../motion";
import { friendlyError } from "./RunEnded";

export interface PipelineNode {
  id: string;
  state: "pending" | "active" | "done" | "skipped";
}

/** The four parallel scorers roll up into the single "Scorers" stage. */
const SCORERS = new Set([
  "demand_pain_scorer",
  "competition_differentiation_scorer",
  "feasibility_scorer",
  "risk_scorer",
]);

const BASE_AGENTS = ["kb_search", "critic", "scouts", "validators", "verdict_engine"];

export const AGENT_LABEL: Record<string, string> = {
  supervisor: "Orchestrator",
  kb_search: "Knowledge base",
  critic: "Critic",
  scouts: "Scouts",
  validators: "Scorers",
  verdict_engine: "Verdict engine",
  ideator: "Ideator",
  skeptic: "Skeptic",
  niche_analyst: "Niche analyst",
  demand_pain_scorer: "Demand scorer",
  competition_differentiation_scorer: "Market scorer",
  feasibility_scorer: "Feasibility scorer",
  risk_scorer: "Risk scorer",
  gap_finder: "Gap finder",
};

/** What each stage is doing, shown under the active node. */
const AGENT_DOING: Record<string, string> = {
  kb_search: "Searching 2,000+ cards from Hacker News, GitHub and YC",
  critic: "Screening the evidence for injected instructions",
  scouts: "Fetching fresh pages from public sources",
  validators: "Four scorers rate demand, market, feasibility and risk",
  verdict_engine: "Applying gates, weights and thresholds",
  demand_pain_scorer: "Scoring demand and pain",
  competition_differentiation_scorer: "Scoring competition and differentiation",
  feasibility_scorer: "Checking feasibility against your profile",
  risk_scorer: "Scoring risk",
  ideator: "Proposing ideas from the gaps",
  skeptic: "Challenging each proposal",
  gap_finder: "Finding gaps in the market",
  niche_analyst: "Mapping niches",
};

export function pipelineNodes(progress: Progress): PipelineNode[] {
  const extra = progress.agents.filter(
    (a) => a !== "supervisor" && !BASE_AGENTS.includes(a) && !SCORERS.has(a),
  );
  const scorerSeen = progress.agents.some((a) => SCORERS.has(a));
  // Cached steps report only in the tool log ("kb_search: evidence: cached"): they still ran.
  const ran = new Set([...progress.agents, ...progress.toolCalls.map((c) => c.agent ?? "")]);
  const nodes: PipelineNode[] = [...BASE_AGENTS, ...extra].map((id) => {
    if (id === "validators") {
      const active = progress.agent === "validators" || SCORERS.has(progress.agent ?? "");
      const done = !active && (scorerSeen || progress.agents.includes("validators"));
      return { id, state: active ? "active" : done ? "done" : "pending" };
    }
    return {
      id,
      state: progress.agent === id ? "active" : ran.has(id) ? "done" : "pending",
    };
  });
  // A stage still pending before one that already ran was not needed this time (e.g. scouts
  // only run when the knowledge base has too little evidence).
  const furthest = nodes.reduce((last, n, i) => (n.state !== "pending" ? i : last), -1);
  return nodes.map((n, i) => (n.state === "pending" && i < furthest ? { ...n, state: "skipped" } : n));
}

function useElapsed(running: boolean) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    if (!running) return;
    const started = Date.now() - seconds * 1000;
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running]);
  return seconds;
}

function Node({ node, index }: { node: PipelineNode; index: number }) {
  const reduce = useReducedMotion();
  const active = node.state === "active";
  const done = node.state === "done";
  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ ...FLUID_SPRING, delay: index * 0.04 }}
      className="relative flex min-w-[5.5rem] flex-col items-center gap-2 text-center"
    >
      <div className="relative grid h-9 w-9 place-items-center">
        {active && !reduce && (
          <motion.span
            aria-hidden
            className="absolute inset-0 rounded-full border border-[var(--accent)]"
            initial={{ scale: 1, opacity: 0.7 }}
            animate={{ scale: 1.7, opacity: 0 }}
            transition={{ duration: 1.6, repeat: Infinity, ease: "easeOut" }}
          />
        )}
        <span
          aria-hidden
          className={`relative grid h-9 w-9 place-items-center rounded-full border transition-colors duration-300 ${
            done
              ? "border-[var(--go-border)] bg-[var(--go-bg)]"
              : active
                ? "border-[var(--accent)] bg-[var(--accent-soft)]"
                : "border-[var(--border-subtle)] bg-[var(--bg-subtle)]"
          }`}
        >
          {done ? (
            <motion.svg viewBox="0 0 24 24" className="h-4 w-4 text-[var(--go-text)]" fill="none" stroke="currentColor" strokeWidth="3">
              <motion.path
                d="M5 12.5 10 17 19 7"
                initial={{ pathLength: 0 }}
                animate={{ pathLength: 1 }}
                transition={{ duration: 0.4, ease: "easeOut" }}
              />
            </motion.svg>
          ) : active ? (
            <motion.span
              className="h-2.5 w-2.5 rounded-full bg-[var(--accent)]"
              animate={reduce ? undefined : { scale: [1, 0.7, 1] }}
              transition={{ duration: 1.1, repeat: Infinity, ease: "easeInOut" }}
            />
          ) : node.state === "skipped" ? (
            <span className="font-mono text-[0.75rem] text-[var(--text-tertiary)]">–</span>
          ) : (
            <span className="font-mono text-[0.68rem] text-[var(--text-tertiary)]">{index + 1}</span>
          )}
        </span>
      </div>
      <span
        className={`text-[0.74rem] leading-tight font-medium ${
          active ? "text-[var(--text-primary)]" : done ? "text-[var(--go-text)]" : "text-[var(--text-tertiary)]"
        }`}
      >
        {AGENT_LABEL[node.id] ?? node.id}
        {node.state === "skipped" && (
          <span className="block text-[0.65rem] font-normal text-[var(--text-tertiary)]">not needed</span>
        )}
      </span>
    </motion.div>
  );
}

/** Live agent pipeline: connected stepper, what the active agent is doing, tool log and spend. */
export function LiveProgress({ progress }: { progress: Progress }) {
  const [logOpen, setLogOpen] = useState(true);
  const reduce = useReducedMotion();
  const nodes = pipelineNodes(progress);
  const doneCount =
    nodes.filter((n) => n.state === "done" || n.state === "skipped").length + (progress.finished ? 1 : 0);
  const pct = progress.finished ? 1 : Math.min(0.95, doneCount / Math.max(nodes.length, 1));
  const elapsed = useElapsed(!progress.finished);
  const failed = Boolean(progress.error);

  const status = progress.finished
    ? "Finished."
    : progress.agent
      ? `Running: ${progress.agent}`
      : "Waiting to start...";
  const doing = progress.agent ? AGENT_DOING[progress.agent] : null;
  const mm = String(Math.floor(elapsed / 60)).padStart(2, "0");
  const ss = String(elapsed % 60).padStart(2, "0");

  return (
    <motion.section
      aria-label="Live progress"
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={QUIET_SPRING}
      className="bezel-shell"
    >
      <div className="bezel-inner relative grid gap-5 p-6">
      {/* Header row: status + timer + spend */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <span className="relative flex h-2.5 w-2.5" aria-hidden>
            {!progress.finished && !reduce && (
              <motion.span
                className="absolute inset-0 rounded-full bg-[var(--accent)]"
                animate={{ scale: [1, 2.2], opacity: [0.6, 0] }}
                transition={{ duration: 1.4, repeat: Infinity, ease: "easeOut" }}
              />
            )}
            <span
              className="relative h-2.5 w-2.5 rounded-full"
              style={{
                background: failed ? "var(--nogo-text)" : progress.finished ? "var(--go-text)" : "var(--accent)",
              }}
            />
          </span>
          <h3 className="text-sm font-semibold">Live progress</h3>
          <span aria-live="polite" className="text-sm text-[var(--text-secondary)]">
            {status}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <span className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-subtle)] px-2.5 py-1 font-mono text-xs tabular-nums text-[var(--text-secondary)]">
            {mm}:{ss}
          </span>
          <p className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-subtle)] px-2.5 py-1 font-mono text-xs tabular-nums text-[var(--text-secondary)]">
            Spend so far: ${progress.spendUsd.toFixed(4)}
          </p>
        </div>
      </div>

      {/* Progress track with a moving sheen while running */}
      <div className="relative h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]" aria-hidden>
        <motion.div
          className="h-full origin-left rounded-full"
          style={{
            background: failed ? "var(--nogo-text)" : progress.finished ? "var(--go-text)" : "var(--accent)",
          }}
          initial={{ scaleX: 0.04 }}
          animate={{ scaleX: Math.max(0.04, pct) }}
          transition={FLUID_SPRING}
        />
        {!progress.finished && !reduce && (
          <motion.div
            className="absolute inset-y-0 w-1/4 bg-gradient-to-r from-transparent via-white/25 to-transparent"
            animate={{ x: ["-100%", "400%"] }}
            transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}
          />
        )}
      </div>

      {/* Connected pipeline stepper */}
      <div className="scrollbar-thin -mx-1 overflow-x-auto px-1 pb-1">
        <div className="relative flex min-w-max items-start justify-between gap-2">
          <div className="absolute top-[1.125rem] right-10 left-10 h-px bg-[var(--border-subtle)]" aria-hidden />
          <motion.div
            className="absolute top-[1.125rem] left-10 h-px origin-left bg-[var(--go-text)]"
            style={{ right: "2.5rem" }}
            initial={{ scaleX: 0 }}
            animate={{ scaleX: Math.min(1, doneCount / Math.max(nodes.length - 1, 1)) }}
            transition={FLUID_SPRING}
            aria-hidden
          />
          {nodes.map((node, i) => (
            <Node key={node.id} node={node} index={i} />
          ))}
        </div>
      </div>

      <AnimatePresence mode="wait">
        {doing && !progress.finished && (
          <motion.p
            key={progress.agent}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.25 }}
            className="text-sm text-[var(--text-secondary)]"
          >
            <span className="text-[var(--accent)]">●</span> {doing}…
          </motion.p>
        )}
      </AnimatePresence>

      {progress.error && (
        <p role="status" className="text-sm text-[var(--nogo-text)]">
          {friendlyError(progress.error).title}.
        </p>
      )}

      {progress.agents.length > 0 && (
        <p className="font-mono text-[0.72rem] text-[var(--text-tertiary)]">
          Agents: {progress.agents.join(" → ")}
        </p>
      )}

      {/* Tool call activity log */}
      {progress.toolCalls.length > 0 && (
        <div className="grid gap-2 border-t border-[var(--border-subtle)] pt-4">
          <button
            type="button"
            aria-expanded={logOpen}
            onClick={() => setLogOpen((v) => !v)}
            className="flex w-fit cursor-pointer items-center gap-1.5 bg-transparent p-0 font-mono text-[0.72rem] font-medium tracking-wider text-[var(--text-tertiary)] uppercase hover:text-[var(--text-primary)]"
          >
            <span>Activity log ({progress.toolCalls.length})</span>
            <motion.span aria-hidden animate={{ rotate: logOpen ? 90 : 0 }} transition={FLUID_SPRING}>
              ▸
            </motion.span>
          </button>

          <AnimatePresence initial={false}>
            {logOpen && (
              <motion.ol
                aria-label="Tool calls"
                variants={drawerVariants}
                initial="initial"
                animate="animate"
                exit="exit"
                className="scrollbar-thin m-0 grid max-h-52 list-none gap-1.5 overflow-y-auto p-0"
              >
                {progress.toolCalls.map((call, i) => (
                  <motion.li
                    key={`${call.agent ?? "sys"}-${i}-${call.message.slice(0, 24)}`}
                    initial={{ opacity: 0, x: -6 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={FLUID_SPRING}
                    className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] px-3 py-2 font-mono text-xs text-[var(--text-secondary)]"
                  >
                    {call.agent ? `${call.agent}: ` : ""}
                    {call.message}
                  </motion.li>
                ))}
              </motion.ol>
            )}
          </AnimatePresence>
        </div>
      )}
      </div>
    </motion.section>
  );
}
