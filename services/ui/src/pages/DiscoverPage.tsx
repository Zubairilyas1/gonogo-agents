import { type FormEvent, useEffect, useRef, useState } from "react";
import { type DiscoverResult, FINISHED, type RunStatus, type RunsApi } from "../api";
import { ApprovalModal } from "../components/ApprovalModal";
import { LiveProgress } from "../components/LiveProgress";
import { RankedIdeas } from "../components/RankedIdeas";
import { applyEvent, type Progress, type RunEvent, START, streamRunEvents } from "../events";

export type Stream = (
  runId: string,
  token: string | null,
  onEvent: (event: RunEvent) => void,
  signal: AbortSignal,
) => Promise<void>;

interface Props {
  runs: RunsApi;
  stream?: Stream;
  pollMs?: number;
}

/** Discover (U2) with live progress (U3) and the approval prompt (U4).
 *
 * Events drive the live panel; the run's state (question, approval, result) comes from
 * polling GET /runs/{id}, which stays correct even if the stream drops.
 */
export function DiscoverPage({ runs, stream = streamRunEvents, pollMs = 2000 }: Props) {
  const [niche, setNiche] = useState("");
  const [count, setCount] = useState("5");
  const [runId, setRunId] = useState<string | null>(null);
  const [status, setStatus] = useState<RunStatus | null>(null);
  const [progress, setProgress] = useState<Progress>(START);
  const [error, setError] = useState<string | null>(null);
  const stopped = useRef(false);

  useEffect(() => {
    if (!runId) return;
    const abort = new AbortController();
    stopped.current = false;
    stream(runId, runs.token, (e) => setProgress((p) => applyEvent(p, e)), abort.signal).catch(
      () => undefined, // polling still reports the outcome
    );
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const current = await runs.getRun(runId);
        setStatus(current);
        if (FINISHED.has(current.state)) {
          abort.abort();
          return;
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : "Lost the run.");
      }
      if (!stopped.current) timer = setTimeout(poll, pollMs);
    };
    void poll();
    return () => {
      stopped.current = true;
      clearTimeout(timer);
      abort.abort();
    };
  }, [runId, runs, stream, pollMs]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const n = Number(count);
    if (!(Number.isInteger(n) && n >= 1 && n <= 20)) {
      setError("Number of ideas must be a whole number from 1 to 20.");
      return;
    }
    try {
      setStatus(null);
      setProgress(START);
      setRunId((await runs.discover(niche.trim() || null, n)).run_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start.");
    }
  }

  async function decide(approve: boolean) {
    if (!runId) return;
    await runs.approve(runId, approve);
    setStatus((s) => (s ? { ...s, approval: null, state: "running" } : s));
  }

  const running = runId !== null && (status === null || !FINISHED.has(status.state));
  const result = status?.state === "done" ? (status.result as DiscoverResult | null) : null;

  return (
    <section aria-label="Discover">
      <form onSubmit={submit} aria-label="Discover ideas">
        <h2>Discover ideas</h2>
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
        <button type="submit" disabled={running}>
          {running ? "Running..." : "Discover"}
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      {runId && <LiveProgress progress={progress} />}
      {status?.approval && <ApprovalModal approval={status.approval} onDecide={decide} />}
      {status && status.state !== "done" && FINISHED.has(status.state) && (
        <p role="alert">
          Run ended: {status.state.replace("_", " ")}
          {status.error ? ` (${status.error})` : ""}
        </p>
      )}
      {result && (
        <>
          {result.message && <p>{result.message}</p>}
          <RankedIdeas ideas={result.ideas} />
        </>
      )}
    </section>
  );
}
