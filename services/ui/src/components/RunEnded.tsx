import type { RunStatus } from "../api";

const WHY: Record<string, string> = {
  error: "the run failed",
  stopped_budget: "stopped budget: the run reached its spending limit",
  blocked: "blocked by a safety guardrail",
};

/** A run that finished without a result: say why instead of showing nothing. */
export function RunEnded({ status }: { status: RunStatus }) {
  return (
    <p role="alert">
      Run ended: {WHY[status.state] ?? status.state}
      {status.error ? ` (${status.error})` : ""}
    </p>
  );
}
