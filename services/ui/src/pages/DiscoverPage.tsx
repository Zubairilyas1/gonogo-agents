import { AnimatePresence, motion } from "motion/react";
import { type FormEvent, useState } from "react";
import type { DiscoverResult, RunsApi } from "../api";
import { ApprovalModal } from "../components/ApprovalModal";
import { LiveProgress } from "../components/LiveProgress";
import { RevealGroup, RevealItem } from "../components/Motion";
import { RankedIdeas } from "../components/RankedIdeas";
import { RunEnded } from "../components/RunEnded";
import { type Stream, useRun } from "../useRun";

export type { Stream } from "../useRun";

const NICHE_PRESETS = ["developer tools", "edtech for students", "campus workflows", "AI agents"];

interface Props {
  runs: RunsApi;
  stream?: Stream;
  pollMs?: number;
  onOpenProfile?: () => void;
}

function RankedSkeleton() {
  return (
    <div aria-label="Loading ranked ideas" className="grid gap-3.5">
      {[0, 1, 2].map((i) => (
        <div key={i} className="bezel-shell">
          <div className="bezel-inner grid gap-3 p-5">
            <div className="flex items-center justify-between">
              <div className="skeleton h-5 w-24 rounded-full" />
              <div className="skeleton h-4 w-16" />
            </div>
            <div className="skeleton h-5 w-2/3" />
            <div className="skeleton h-4 w-full" />
          </div>
        </div>
      ))}
    </div>
  );
}

/** Discover (U2) with live progress stepper (U3) and native approval dialog (U4). */
export function DiscoverPage({ runs, stream, pollMs, onOpenProfile }: Props) {
  const [niche, setNiche] = useState("");
  const [count, setCount] = useState("5");
  const [formError, setFormError] = useState<string | null>(null);
  const run = useRun(runs, stream, pollMs);

  async function submit(event: FormEvent) {
    event.preventDefault();
    await startDiscover();
  }

  async function startDiscover() {
    setFormError(null);
    const n = Number(count);
    if (!(Number.isInteger(n) && n >= 1 && n <= 20)) {
      setFormError("Number of ideas must be a whole number from 1 to 20.");
      return;
    }
    try {
      run.start((await runs.discover(niche.trim() || null, n)).run_id);
    } catch (e) {
      setFormError(e instanceof Error ? e.message : "Could not start.");
    }
  }

  const result = run.status?.state === "done" ? (run.status.result as DiscoverResult | null) : null;
  const error = formError ?? run.error;

  return (
    <section aria-label="Discover" className="grid gap-7">
      {/* Sculpted Double-Bezel Command Studio */}
      <div className="bezel-shell">
        <form
          onSubmit={submit}
          aria-label="Discover ideas"
          className="bezel-inner grid gap-5 p-6 sm:grid-cols-[1fr_180px] sm:p-8"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-4 sm:col-span-2">
            <h2>Discover ideas</h2>
            {onOpenProfile && (
              <button
                type="button"
                onClick={onOpenProfile}
                className="btn-secondary !px-3 !py-1.5 !text-xs"
              >
                Edit profile →
              </button>
            )}
          </div>

          <label>
            Niche (optional)
            <input
              value={niche}
              maxLength={200}
              placeholder="e.g. edtech for students"
              className="!h-11 !rounded-xl shadow-[inset_0_1px_2px_rgb(0_0_0/0.14)]"
              onChange={(e) => setNiche(e.target.value)}
            />
          </label>

          <label>
            Number of ideas
            <input
              type="number"
              min={1}
              max={20}
              step={1}
              value={count}
              className="!h-11 !rounded-xl font-mono tabular-nums shadow-[inset_0_1px_2px_rgb(0_0_0/0.14)]"
              onChange={(e) => setCount(e.target.value)}
            />
          </label>

          <div className="flex flex-wrap items-center gap-2 sm:col-span-2">
            <span className="font-mono text-[0.7rem] tracking-wider text-[var(--text-tertiary)] uppercase">
              Presets
            </span>
            {NICHE_PRESETS.map((preset) => {
              const active = niche.trim().toLowerCase() === preset.toLowerCase();
              return (
                <button
                  key={preset}
                  type="button"
                  disabled={run.running}
                  onClick={() => setNiche(active ? "" : preset)}
                  className={`cursor-pointer rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors disabled:opacity-45 ${
                    active
                      ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--text-primary)]"
                      : "border-[var(--border-subtle)] bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {preset}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-3 border-t border-[var(--border-subtle)] pt-5 sm:col-span-2">
            <motion.button
              type="submit"
              disabled={run.running}
              aria-busy={run.running}
              whileTap={{ scale: 0.985 }}
              className="btn-primary !h-11 !rounded-xl px-6"
            >
              {run.running ? "Running..." : "Discover"}
            </motion.button>
          </div>
        </form>
      </div>

      {error && <p role="alert">{error}</p>}

      {run.runId && <LiveProgress progress={run.progress} />}

      {/* Unified Architectural 3-Step Pipeline Strip when Idle */}
      {!run.runId && !error && (
        <div className="bezel-shell">
          <RevealGroup
            className="bezel-inner grid divide-y divide-[var(--border-subtle)] sm:grid-cols-3 sm:divide-x sm:divide-y-0"
            stagger={0.08}
          >
            {[
              {
                n: "01",
                t: "Map the gaps",
                d: "Scan 2,000+ HN, GitHub & YC cards for unmet needs.",
              },
              {
                n: "02",
                t: "Debate each idea",
                d: "Ideator and Skeptic filter out weak ideas early.",
              },
              {
                n: "03",
                t: "Rank for you",
                d: "Scored against your skills, hours, team & compute.",
              },
            ].map((s) => (
              <RevealItem key={s.n} className="grid gap-2 p-6">
                <span className="font-mono text-[0.7rem] tracking-widest text-[var(--accent)]">
                  {s.n}
                </span>
                <h3 className="text-[0.95rem]">{s.t}</h3>
                <p className="text-sm leading-relaxed text-[var(--text-secondary)]">{s.d}</p>
              </RevealItem>
            ))}
          </RevealGroup>
        </div>
      )}

      <AnimatePresence>
        {run.status?.approval && (
          <ApprovalModal approval={run.status.approval} onDecide={run.decide} />
        )}
      </AnimatePresence>

      {run.ended && <RunEnded status={run.ended} onRetry={startDiscover} />}

      {run.running && !result && !run.ended && <RankedSkeleton />}

      {result && (
        <div className="grid gap-4">
          {result.message && <p className="text-sm text-[var(--text-secondary)]">{result.message}</p>}
          <RankedIdeas ideas={result.ideas} />
        </div>
      )}
    </section>
  );
}
