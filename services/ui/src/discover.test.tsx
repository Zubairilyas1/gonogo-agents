import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { RunStatus, RunsApi, Started } from "./api";
import { applyEvent, type RunEvent, START } from "./events";
import { DiscoverPage, type Stream } from "./pages/DiscoverPage";

function event(seq: number, type: RunEvent["type"], extra: Partial<RunEvent> = {}): RunEvent {
  return {
    run_id: "run_1",
    seq,
    type,
    agent: null,
    message: "",
    data: {},
    spend_usd_total: 0,
    ts: "2026-12-02T00:00:00Z",
    ...extra,
  };
}

test("events fold into the live panel; repeats after a reconnect change nothing", () => {
  let p = START;
  p = applyEvent(p, event(0, "agent_started", { agent: "scout" }));
  p = applyEvent(p, event(1, "tool_call", { agent: "scout", message: "fetch hn", spend_usd_total: 0.01 }));
  const again = applyEvent(p, event(1, "tool_call", { agent: "scout", message: "fetch hn" }));
  expect(again).toBe(p);
  p = applyEvent(p, event(2, "agent_started", { agent: "critic", spend_usd_total: 0.02 }));
  expect(p.agent).toBe("critic");
  expect(p.agents).toEqual(["scout", "critic"]);
  expect(p.toolCalls).toEqual([{ agent: "scout", message: "fetch hn" }]);
  expect(p.spendUsd).toBe(0.02);
  p = applyEvent(p, event(3, "done"));
  expect(p.finished && p.agent === null).toBe(true);
});

const IDEAS = {
  ideas: [
    { rank: 1, idea_id: "i1", title: "Study planner", text: "", verdict: "GO", score: 3.9,
      stability: "STABLE", reason: "GO at 3.9; weakest: competition" },
    { rank: 2, idea_id: "i2", title: "Lab notebook", text: "", verdict: "NO-GO", score: 1.2,
      stability: "STABLE", reason: "feasibility gate failed" },
  ],
  rounds: 1,
};

function status(state: RunStatus["state"], extra: Partial<RunStatus> = {}): RunStatus {
  return { run_id: "run_1", kind: "discover", state, spend_usd: 0, question: null,
           approval: null, result: null, error: null, ...extra };
}

class FakeRuns implements RunsApi {
  token = "tok";
  statuses: RunStatus[] = [
    status("running"),
    status("waiting_approval", { approval: { action: "deep search: 40 more pages", estimated_cost_usd: 0.3 } }),
    status("done", { result: IDEAS }),
  ];
  started: [string | null, number][] = [];
  decisions: boolean[] = [];

  async discover(niche: string | null, count: number): Promise<Started> {
    this.started.push([niche, count]);
    return { run_id: "run_1", state: "queued" };
  }
  async getRun(): Promise<RunStatus> {
    const waiting = this.statuses[0].state === "waiting_approval" && this.decisions.length === 0;
    if (waiting || this.statuses.length === 1) return this.statuses[0]; // a real run waits too
    return this.statuses.shift() as RunStatus;
  }
  async approve(_runId: string, approve: boolean): Promise<void> {
    this.decisions.push(approve);
  }
  async answer(): Promise<void> {}
}

test("discover shows live events, asks for approval and lists ranked ideas", async () => {
  const runs = new FakeRuns();
  const stream: Stream = async (_id, token, onEvent) => {
    expect(token).toBe("tok");
    onEvent(event(0, "agent_started", { agent: "gap_finder" }));
    onEvent(event(1, "tool_call", { agent: "gap_finder", message: "kb search", spend_usd_total: 0.05 }));
  };
  render(<DiscoverPage runs={runs} stream={stream} pollMs={5} />);
  fireEvent.change(screen.getByLabelText(/Niche/), { target: { value: " edtech " } });
  fireEvent.click(screen.getByText("Discover"));

  await waitFor(() => expect(screen.getByText("Running: gap_finder")).toBeTruthy());
  expect(screen.getByText("gap_finder: kb search")).toBeTruthy();
  expect(screen.getByText("Spend so far: $0.0500")).toBeTruthy();

  await waitFor(() => expect(screen.getByRole("dialog")).toBeTruthy());
  expect(screen.getByText("$0.30")).toBeTruthy();
  fireEvent.click(screen.getByText("Decline"));

  await waitFor(() => expect(screen.getByLabelText("Ranked ideas")).toBeTruthy());
  expect(runs.started).toEqual([["edtech", 5]]);
  expect(runs.decisions).toEqual([false]);
  const badges = screen.getAllByText(/^(GO|NO-GO)$/).map((b) => b.getAttribute("data-verdict"));
  expect(badges).toEqual(["GO", "NO-GO"]);
  expect(screen.getByText("feasibility gate failed")).toBeTruthy();
});

test("a run stopped by the budget is reported, not shown as results", async () => {
  const runs = new FakeRuns();
  runs.statuses = [status("stopped_budget")];
  render(<DiscoverPage runs={runs} stream={async () => undefined} pollMs={5} />);
  fireEvent.click(screen.getByText("Discover"));
  await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(/stopped budget/));
  expect(screen.queryByLabelText("Ranked ideas")).toBeNull();
});
