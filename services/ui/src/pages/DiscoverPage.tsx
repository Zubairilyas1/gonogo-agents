import { type FormEvent, useState } from "react";
import type { DiscoverResult, RunsApi } from "../api";
import { ApprovalModal } from "../components/ApprovalModal";
import { LiveProgress } from "../components/LiveProgress";
import { RankedIdeas } from "../components/RankedIdeas";
import { RunEnded } from "../components/RunEnded";
import { type Stream, useRun } from "../useRun";

export type { Stream } from "../useRun";

interface Props {
  runs: RunsApi;
  stream?: Stream;
  pollMs?: number;
}

/** Discover (U2) with live progress (U3) and the approval prompt (U4). */
export function DiscoverPage({ runs, stream, pollMs }: Props) {
  const [niche, setNiche] = useState("");
  const [count, setCount] = useState("5");
  const [formError, setFormError] = useState<string | null>(null);
  const run = useRun(runs, stream, pollMs);

  async function submit(event: FormEvent) {
    event.preventDefault();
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
    <section aria-label="Discover" className="grid gap-6">
      <form
        onSubmit={submit}
        aria-label="Discover ideas"
        className="glass panel grid !p-7 sm:grid-cols-[1fr_180px] sm:items-end"
      >
        <h2 className="sm:col-span-2">Discover ideas</h2>
        <label>
          Niche (optional)
          <input
            value={niche}
            maxLength={200}
            placeholder="e.g. edtech for students"
            onChange={(e) => setNiche(e.target.value)}
          />
        </label>
        <label>
          Number of ideas
          <input type="number" value={count} onChange={(e) => setCount(e.target.value)} />
        </label>
        <button type="submit" disabled={run.running} className="justify-self-start px-6 sm:col-span-2">
          {run.running ? "Running..." : "Discover"}
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      {run.runId && <LiveProgress progress={run.progress} />}
      {run.status?.approval && <ApprovalModal approval={run.status.approval} onDecide={run.decide} />}
      {run.ended && <RunEnded status={run.ended} />}
      {result && (
        <>
          {result.message && <p className="text-[var(--color-muted)]">{result.message}</p>}
          <RankedIdeas ideas={result.ideas} />
        </>
      )}
    </section>
  );
}
