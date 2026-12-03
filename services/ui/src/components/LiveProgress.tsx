import { AnimatePresence, motion } from "motion/react";
import type { Progress } from "../events";
import type { NetworkNode } from "../three/scenes";
import { AgentNetwork3D } from "./Scene3D";

/** Agents shown around the orchestrator hub; any other agent that starts is added. */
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

export function networkNodes(progress: Progress): NetworkNode[] {
  const extra = progress.agents.filter((a) => a !== "supervisor" && !BASE_AGENTS.includes(a));
  return [...BASE_AGENTS, ...extra].map((id) => ({
    id,
    state: progress.agent === id ? "active" : progress.agents.includes(id) ? "done" : "pending",
  }));
}

/** U3: which agent is running, the tool calls so far and the money spent. */
export function LiveProgress({ progress }: { progress: Progress }) {
  const nodes = networkNodes(progress);
  const status = progress.finished
    ? "Finished."
    : progress.agent
      ? `Running: ${progress.agent}`
      : "Waiting to start...";
  return (
    <motion.section
      aria-label="Live progress"
      className="glass grid overflow-hidden lg:grid-cols-[1.1fr_1fr]"
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, ease: "easeOut" }}
    >
      <div className="relative min-h-[300px] border-b border-[var(--color-line)] lg:border-r lg:border-b-0">
        <div className="absolute inset-0">
          <AgentNetwork3D nodes={nodes} finished={progress.finished} />
        </div>
        <div className="pointer-events-none absolute inset-x-0 bottom-0 flex flex-wrap gap-1.5 p-4">
          {nodes.map((n) => (
            <span
              key={n.id}
              className={`rounded-full border px-2.5 py-1 text-[0.7rem] font-medium backdrop-blur ${
                n.state === "active"
                  ? "border-cyan-400/50 bg-cyan-400/10 text-cyan-200"
                  : n.state === "done"
                    ? "border-violet-400/40 bg-violet-400/10 text-violet-200"
                    : "border-white/10 bg-white/5 text-[var(--color-faint)]"
              }`}
            >
              {AGENT_LABEL[n.id] ?? n.id}
            </span>
          ))}
        </div>
      </div>

      <div className="flex max-h-[420px] flex-col gap-4 p-6">
        <div className="flex items-center justify-between gap-3">
          <h3 className="flex items-center gap-2">
            <span className="relative flex h-2.5 w-2.5">
              {!progress.finished && (
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-cyan-400 opacity-60" />
              )}
              <span
                className={`relative inline-flex h-2.5 w-2.5 rounded-full ${progress.finished ? "bg-emerald-400" : "bg-cyan-400"}`}
              />
            </span>
            Live progress
          </h3>
          <p className="rounded-full border border-[var(--color-line)] bg-white/5 px-3 py-1 font-mono text-xs text-[var(--color-muted)]">
            Spend so far: ${progress.spendUsd.toFixed(4)}
          </p>
        </div>
        <p className="text-sm font-medium text-[var(--color-text)]">{status}</p>
        {progress.error && <p role="alert">{progress.error}</p>}
        {progress.agents.length > 0 && (
          <p className="text-xs text-[var(--color-muted)]">Agents: {progress.agents.join(" → ")}</p>
        )}
        <ol
          aria-label="Tool calls"
          className="scrollbar-thin -mr-2 grid list-none gap-2 overflow-y-auto pr-2 pl-0"
        >
          <AnimatePresence initial={false}>
            {progress.toolCalls.map((call, i) => (
              <motion.li
                key={i}
                initial={{ opacity: 0, x: -8 }}
                animate={{ opacity: 1, x: 0 }}
                className="rounded-lg border border-[var(--color-line)] bg-white/[0.02] px-3 py-2 font-mono text-xs text-[var(--color-muted)]"
              >
                {call.agent ? `${call.agent}: ` : ""}
                {call.message}
              </motion.li>
            ))}
          </AnimatePresence>
        </ol>
      </div>
    </motion.section>
  );
}
