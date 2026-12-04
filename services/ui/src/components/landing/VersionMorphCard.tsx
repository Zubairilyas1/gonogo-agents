import { motion } from "motion/react";
import { useState } from "react";
import { BAR_SPRING, TACTILE_SPRING } from "../../motion";

type Mode = "v1" | "v2" | "diff";

const ROWS = [
  { label: "Demand / pain", v1: 3.9, v2: 4.1 },
  { label: "Competition", v1: 2.5, v2: 3.5 },
  { label: "Differentiation", v1: 3.0, v2: 3.8 },
  { label: "Feasibility", v1: 4.0, v2: 4.0 },
  { label: "Risk", v1: 3.6, v2: 4.1 },
];

/** Interactive v1 ↔ v2 ↔ Diff comparison card with live morphing score bars. */
export function VersionMorphCard() {
  const [mode, setMode] = useState<Mode>("diff");

  const activeScore = mode === "v1" ? 61 : 71;
  const activeVerdict = mode === "v1" ? "PIVOT" : "GO";

  return (
    <div className="rounded-[1.6rem] border border-[var(--border-subtle)] bg-[var(--bg-sidebar)]/80 p-1.5 shadow-[var(--shadow-card)]">
    <div className="relative grid gap-5 overflow-hidden rounded-[1.25rem] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-6">
      <div
        aria-hidden
        className="pointer-events-none absolute top-0 left-1/2 h-px w-2/3 -translate-x-1/2 bg-gradient-to-r from-transparent via-[var(--accent)] to-transparent opacity-70"
      />
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-4">
        <div className="grid gap-1">
          <span className="text-sm font-semibold text-[var(--text-primary)]">
            Version comparison
          </span>
          <span className="font-mono text-xs text-[var(--go-text)]">
            {mode === "v1"
              ? "v1 · Broad SaaS (baseline)"
              : mode === "v2"
                ? "v2 · CS101 Niche (+10 pts)"
                : "v1 → v2 (+10 pts · PIVOT → GO)"}
          </span>
        </div>

        <div
          role="tablist"
          aria-label="Version view mode"
          className="inline-grid grid-cols-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-0.5"
        >
          {(
            [
              ["v1", "v1"],
              ["v2", "v2"],
              ["diff", "Diff"],
            ] as const
          ).map(([id, label]) => {
            const active = mode === id;
            return (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setMode(id)}
                className={`relative z-0 cursor-pointer rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                  active
                    ? "text-[var(--text-primary)]"
                    : "text-[var(--text-tertiary)] hover:text-[var(--text-secondary)]"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="morph-tab"
                    transition={TACTILE_SPRING}
                    className="absolute inset-0 -z-10 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] shadow-xs"
                  />
                )}
                {label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Verdict & Score Summary Row */}
      <div className="grid gap-2.5 sm:grid-cols-2">
        <div
          className={`surface-inset flex items-center justify-between px-3.5 py-2.5 transition-colors ${
            mode === "v1" ? "border-[var(--accent)]" : ""
          }`}
        >
          <span className="text-xs font-medium text-[var(--text-primary)]">v1 · Broad SaaS</span>
          <span className="badge" data-verdict="PIVOT">
            PIVOT 61
          </span>
        </div>
        <div
          className={`surface-inset flex items-center justify-between px-3.5 py-2.5 transition-colors ${
            mode === "v2" || mode === "diff" ? "border-[var(--go-border)]" : ""
          }`}
        >
          <span className="text-xs font-medium text-[var(--text-primary)]">v2 · CS101 Niche</span>
          <span className="badge" data-verdict="GO">
            GO 71
          </span>
        </div>
      </div>

      {/* Morphing Dimension Bars */}
      <div className="grid gap-3">
        {ROWS.map((row) => {
          const delta = row.v2 - row.v1;
          const shown = mode === "v1" ? row.v1 : row.v2;
          return (
            <div key={row.label} className="grid gap-1.5">
              <div className="flex items-center justify-between text-xs">
                <span className="text-[var(--text-secondary)]">{row.label}</span>
                <span className="font-mono tabular-nums">
                  {mode === "diff" ? (
                    <span className={delta > 0 ? "text-[var(--go-text)]" : "text-[var(--text-secondary)]"}>
                      {row.v1.toFixed(1)} → {row.v2.toFixed(1)}{" "}
                      ({delta > 0 ? `+${delta.toFixed(1)}` : delta.toFixed(1)})
                    </span>
                  ) : (
                    <span className="font-semibold text-[var(--text-primary)]">
                      {shown.toFixed(1)} / 5.0
                    </span>
                  )}
                </span>
              </div>
              <div className="relative h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
                {/* Ghost baseline marker in Diff mode */}
                {mode === "diff" && (
                  <span
                    className="absolute inset-y-0 left-0 rounded-full bg-[var(--border-strong)] opacity-60"
                    style={{ width: `${(row.v1 / 5) * 100}%` }}
                  />
                )}
                <motion.span
                  className="relative block h-full origin-left rounded-full"
                  style={{
                    background:
                      mode === "diff" && delta > 0
                        ? "var(--go-text)"
                        : activeVerdict === "PIVOT"
                          ? "var(--pivot-text)"
                          : "var(--accent)",
                  }}
                  animate={{ scaleX: shown / 5 }}
                  transition={BAR_SPRING}
                />
              </div>
            </div>
          );
        })}
      </div>

      <div className="flex items-center justify-between border-t border-[var(--border-subtle)] pt-3 text-xs text-[var(--text-tertiary)]">
        <span>Active composite</span>
        <span className="font-mono font-semibold tabular-nums text-[var(--text-primary)]">
          {activeScore} / 100 · {activeVerdict}
        </span>
      </div>
    </div>
    </div>
  );
}
