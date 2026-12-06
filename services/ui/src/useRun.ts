import { useEffect, useRef, useState } from "react";
import { FINISHED, isAuthError, type RunStatus, type RunsApi } from "./api";
import { applyEvent, type Progress, type RunEvent, START, streamRunEvents } from "./events";

export type Stream = (
  runId: string,
  token: string | null,
  onEvent: (event: RunEvent) => void,
  signal: AbortSignal,
) => Promise<void>;

/** Follow one run: live events for the panel, polled status for questions, approvals and
 * the result (polling stays correct even if the stream drops). */
export function useRun(runs: RunsApi, stream: Stream = streamRunEvents, pollMs = 2000) {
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
      () => undefined,
    );
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const current = await runs.getRun(runId);
        setError(null);
        setStatus(current);
        if (FINISHED.has(current.state)) {
          abort.abort();
          return;
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : "Lost the run.");
        if (isAuthError(e)) {
          abort.abort(); // logged out or not allowed: polling again cannot help
          return;
        }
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

  function start(id: string) {
    setStatus(null);
    setProgress(START);
    setError(null);
    setRunId(id);
  }

  function reset() {
    setRunId(null);
    setStatus(null);
    setProgress(START);
    setError(null);
  }

  async function decide(approve: boolean) {
    if (!runId) return;
    await runs.approve(runId, approve);
    setStatus((s) => (s ? { ...s, approval: null, state: "running" } : s));
  }

  async function answer(text: string) {
    if (!runId) return;
    await runs.answer(runId, text);
    setStatus((s) => (s ? { ...s, question: null, state: "running" } : s));
  }

  const running = runId !== null && (status === null || !FINISHED.has(status.state));
  const ended =
    status !== null && status.state !== "done" && FINISHED.has(status.state) ? status : null;
  return { runId, status, progress, error, running, ended, start, reset, decide, answer };
}
