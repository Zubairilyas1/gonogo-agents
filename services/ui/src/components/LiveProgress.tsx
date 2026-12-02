import type { Progress } from "../events";

/** U3: which agent is running, the tool calls so far and the money spent. */
export function LiveProgress({ progress }: { progress: Progress }) {
  return (
    <section aria-label="Live progress">
      <h3>Live progress</h3>
      <p>
        {progress.finished
          ? "Finished."
          : progress.agent
            ? `Running: ${progress.agent}`
            : "Waiting to start..."}
      </p>
      <p>Spend so far: ${progress.spendUsd.toFixed(4)}</p>
      {progress.error && <p role="alert">{progress.error}</p>}
      {progress.agents.length > 0 && <p>Agents: {progress.agents.join(" → ")}</p>}
      <ol aria-label="Tool calls">
        {progress.toolCalls.map((call, i) => (
          <li key={i}>
            {call.agent ? `${call.agent}: ` : ""}
            {call.message}
          </li>
        ))}
      </ol>
    </section>
  );
}
