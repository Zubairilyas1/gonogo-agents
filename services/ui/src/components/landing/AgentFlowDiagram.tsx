import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { drawerVariants, TACTILE_SPRING } from "../../motion";

type StageId = "kb" | "scouts" | "critic" | "scorers" | "m11";

interface StageSpec {
  id: StageId;
  short: string;
  title: string;
  tag: string;
  detail: string;
  log: string;
}

const STAGES: StageSpec[] = [
  {
    id: "kb",
    short: "Hybrid RAG KB",
    title: "Knowledge Base (M6)",
    tag: "2,044+ cards",
    detail:
      "Retrieves grounded cards from Hacker News, GitHub, and Y Combinator using pgvector + full-text BM25 fused with Reciprocal Rank Fusion and cross-encoder reranking.",
    log: "kb_search: retrieved 14 matching HN & GitHub cards (RRF + rerank)",
  },
  {
    id: "scouts",
    short: "Scouts",
    title: "Public Source Scouts (M4 / M5)",
    tag: "Controlled exit",
    detail:
      "When KB coverage is thin, Scout agents fetch fresh public pages through the single sanitized Tool Layer (M5), stripping prompt injections before storage.",
    log: "scouts: fetched 6 fresh YC & GitHub pages through M5 sanitizer",
  },
  {
    id: "critic",
    short: "Critic",
    title: "Critic & Guardrails (M12)",
    tag: "Safety gate",
    detail:
      "Audits retrieved snippets and model rationales for ungrounded claims, hallucinated URLs, or injected instructions before scores reach the engine.",
    log: "critic: verified 100% evidence IDs resolve to valid source URLs",
  },
  {
    id: "scorers",
    short: "4 Parallel Scorers",
    title: "Parallel Rubric Scorers (M9 / M10)",
    tag: "6 dimensions",
    detail:
      "Four specialist agents score Demand, Competition, Differentiation, Feasibility (against your profile), Risk, and Learning Value on versioned 0–5 rubrics.",
    log: "feasibility_scorer: 2 devs × 12 hrs/wk × 12 wks fits MVP scope (4.2/5)",
  },
  {
    id: "m11",
    short: "M11 Engine",
    title: "Deterministic Verdict Engine (M11)",
    tag: "0 LLM verdicts",
    detail:
      "Pure unit-tested math: evaluates 4 hard gates, computes weighted composite score, runs 14 perturbation stability checks, and computes What-Would-Make-GO.",
    log: "verdict_engine: 4/4 gates passed · 78.4/100 · STABLE (14/14) → GO",
  },
];

/** Architectural multi-agent data-flow schematic with animated signal pulses & clickable stages. */
export function AgentFlowDiagram() {
  const reduce = useReducedMotion();
  const [selected, setSelected] = useState<StageId>("scorers");
  const current = STAGES.find((s) => s.id === selected) ?? STAGES[3];
  const activeIndex = STAGES.findIndex((s) => s.id === selected);

  return (
    <div className="rounded-[1.6rem] border border-[var(--border-subtle)] bg-[var(--bg-sidebar)]/80 p-1.5 shadow-[var(--shadow-card)]">
    <div className="relative grid gap-5 overflow-hidden rounded-[1.25rem] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-6">
      <div
        aria-hidden
        className="pointer-events-none absolute top-0 left-1/2 h-px w-2/3 -translate-x-1/2 bg-gradient-to-r from-transparent via-[var(--accent)] to-transparent opacity-70"
      />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-[var(--accent)]" aria-hidden />
          <span className="text-sm font-semibold text-[var(--text-primary)]">
            Interactive architecture flow
          </span>
        </div>
        <span className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-subtle)] px-2.5 py-1 font-mono text-xs text-[var(--text-secondary)]">
          Click any stage
        </span>
      </div>

      {/* Crisp SVG Signal Bus */}
      <div className="surface-inset relative overflow-hidden px-3 py-5">
        <svg
          viewBox="0 0 560 92"
          className="h-auto w-full"
          role="img"
          aria-label="Multi-agent data flow from Knowledge Base through Scouts, Critic, Scorers to M11 Verdict Engine"
        >
          {/* Base architectural rails */}
          <path
            d="M 48 46 H 512"
            stroke="var(--border-strong)"
            strokeWidth="2"
            fill="none"
          />
          {/* Parallel branches around Scorers node (x=390) */}
          <path
            d="M 326 46 C 344 46, 344 20, 368 20 H 412 C 436 20, 436 46, 454 46"
            stroke="var(--border-subtle)"
            strokeWidth="1.5"
            fill="none"
          />
          <path
            d="M 326 46 C 344 46, 344 72, 368 72 H 412 C 436 72, 436 46, 454 46"
            stroke="var(--border-subtle)"
            strokeWidth="1.5"
            fill="none"
          />

          {/* Active illuminated rail up to selected node */}
          <motion.path
            d="M 48 46 H 512"
            stroke="var(--accent)"
            strokeWidth="2.2"
            fill="none"
            strokeLinecap="round"
            initial={false}
            animate={{ pathLength: (activeIndex + 0.15) / (STAGES.length - 0.85) }}
            transition={TACTILE_SPRING}
          />

          {/* Traveling data pulse along main signal bus */}
          {!reduce && (
            <motion.circle
              r="3.5"
              cy="46"
              fill="var(--accent)"
              initial={{ cx: 48, opacity: 0 }}
              animate={{ cx: [48, 512], opacity: [0, 1, 1, 0] }}
              transition={{ duration: 2.8, repeat: Infinity, ease: "easeInOut", repeatDelay: 0.4 }}
            />
          )}

          {/* 5 Interactive Stage Nodes */}
          {STAGES.map((stage, i) => {
            const cx = 48 + i * 116;
            const isSelected = stage.id === selected;
            const isPast = i < activeIndex;
            return (
              <g
                key={stage.id}
                onClick={() => setSelected(stage.id)}
                className="cursor-pointer"
              >
                {isSelected && !reduce && (
                  <motion.circle
                    cx={cx}
                    cy={46}
                    r={18}
                    fill="none"
                    stroke="var(--accent)"
                    strokeWidth="1.5"
                    initial={{ scale: 0.85, opacity: 0.7 }}
                    animate={{ scale: 1.25, opacity: 0 }}
                    transition={{ duration: 1.6, repeat: Infinity, ease: "easeOut" }}
                    style={{ transformOrigin: `${cx}px 46px` }}
                  />
                )}
                <circle
                  cx={cx}
                  cy={46}
                  r={14}
                  fill={isSelected ? "var(--accent)" : isPast ? "var(--go-bg)" : "var(--bg-surface)"}
                  stroke={isSelected ? "var(--accent)" : isPast ? "var(--go-border)" : "var(--border-strong)"}
                  strokeWidth="2"
                />
                <text
                  x={cx}
                  y={50}
                  textAnchor="middle"
                  fontSize="10"
                  fontFamily="var(--font-mono)"
                  fontWeight="600"
                  fill={isSelected ? "var(--accent-ink)" : isPast ? "var(--go-text)" : "var(--text-secondary)"}
                >
                  {i + 1}
                </text>
                <text
                  x={cx}
                  y={84}
                  textAnchor="middle"
                  fontSize="9.5"
                  fontFamily="var(--font-sans)"
                  fontWeight={isSelected ? "600" : "500"}
                  fill={isSelected ? "var(--text-primary)" : "var(--text-tertiary)"}
                >
                  {stage.short}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Interactive Stage Buttons (accessible keyboard equivalent) */}
      <div role="tablist" aria-label="Architecture stages" className="flex flex-wrap gap-1.5">
        {STAGES.map((stage) => {
          const active = stage.id === selected;
          return (
            <button
              key={stage.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setSelected(stage.id)}
              className={`cursor-pointer rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors ${
                active
                  ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--text-primary)]"
                  : "border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {stage.short}
            </button>
          );
        })}
      </div>

      {/* Selected Stage Engineering Spec + Trace Line */}
      <AnimatePresence mode="wait">
        <motion.div
          key={current.id}
          variants={drawerVariants}
          initial="initial"
          animate="animate"
          exit="exit"
          className="grid gap-2.5 border-t border-[var(--border-subtle)] pt-4"
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-semibold text-[var(--text-primary)]">{current.title}</span>
            <span className="badge">{current.tag}</span>
          </div>
          <p className="text-xs leading-relaxed text-[var(--text-secondary)]">{current.detail}</p>
          <div className="surface-inset px-3 py-2 font-mono text-[0.72rem] text-[var(--text-secondary)]">
            {current.log}
          </div>
        </motion.div>
      </AnimatePresence>
    </div>
    </div>
  );
}
