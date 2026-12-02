import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type {
  ChallengeIn,
  CompareOut,
  Evidence,
  HistoryApi,
  IdeasPage,
  RunStatus,
  Side,
  Started,
  ValidateStarted,
  Verdict,
  VersionOut,
  WhatIfIn,
} from "./api";
import { VerdictCard } from "./components/VerdictCard";
import { HistoryPage } from "./pages/HistoryPage";
import { ValidatePage } from "./pages/ValidatePage";
import { GO } from "./fixtures";

const PIVOT: Verdict = {
  ...GO,
  verdict: "PIVOT",
  stability: "STABLE",
  score: 61,
  what_would_make_go: [
    { change: "Narrow to first-year students", dimension: "competition", delta: 1, new_score: 71,
      new_verdict: "GO" },
  ],  // prettier-ignore
};

const SUMMARY = { stability: "STABLE", confidence: 0.8, profile_version: 1, rubrics_version: "r1",
                  created_at: "2026-12-01T00:00:00Z" };  // prettier-ignore

class FakeHistory implements HistoryApi {
  token = "tok";
  challenges: [string, ChallengeIn][] = [];
  whatIfs: [string, WhatIfIn][] = [];
  compared: [Side, Side][] = [];
  runs = 0;

  async listIdeas(): Promise<IdeasPage> {
    return {
      items: [
        { id: "idea_1", title: "Study planner", source: "validate", created_at: "",
          latest_version: 2, verdict: { ...SUMMARY, verdict: "GO", score: 71 } },
        { id: "idea_2", title: "Lab notebook", source: "discover", created_at: "",
          latest_version: 1, verdict: null },
      ],
      total: 2, limit: 50, offset: 0,
    };  // prettier-ignore
  }
  async versions(): Promise<VersionOut[]> {
    return [
      { version: 1, text: "Plans revision.", profile_version: 1, created_at: "",
        verdict: { ...SUMMARY, verdict: "PIVOT", score: 61 } },
      { version: 2, text: "Plans revision for first-years.", profile_version: 1, created_at: "",
        verdict: { ...SUMMARY, verdict: "GO", score: 71 } },
    ];  // prettier-ignore
  }
  async compare(a: Side, b: Side): Promise<CompareOut> {
    this.compared.push([a, b]);
    const side = { idea_id: "idea_1", title: "Study planner", stability: "STABLE" };
    return {
      a: { ...side, version: 1, verdict: "PIVOT", score: 61 },
      b: { ...side, version: 2, verdict: "GO", score: 71 },
      dimensions: [
        { dimension: "competition", a: 2.5, b: 3.5, delta: 1 },
        { dimension: "learning", a: null, b: 4, delta: null },
      ],
    };
  }
  async challenge(ideaId: string, body: ChallengeIn): Promise<Started> {
    this.challenges.push([ideaId, body]);
    return { run_id: "run_challenge", state: "queued" };
  }
  async whatIf(ideaId: string, body: WhatIfIn): Promise<Started> {
    this.whatIfs.push([ideaId, body]);
    return { run_id: "run_v2", state: "queued" };
  }
  async validate(): Promise<ValidateStarted> {
    return { run_id: "run_1", state: "queued", idea_id: "idea_1" };
  }
  async getRun(runId: string): Promise<RunStatus> {
    this.runs += 1;
    const result = runId === "run_v2" ? { ...GO, version: 2 } : PIVOT;
    return { run_id: runId, kind: "validate", state: "done", spend_usd: 0, question: null,
             approval: null, result: result as unknown as Record<string, unknown>, error: null };  // prettier-ignore
  }
  async approve(): Promise<void> {}
  async answer(): Promise<void> {}
  async discover(): Promise<Started> {
    throw new Error("not used");
  }
  async evidence(): Promise<Evidence | null> {
    return null;
  }
}

test("challenge sends the claim for that dimension with its evidence (U8)", async () => {
  const sent: [string, string, string[]][] = [];
  render(
    <VerdictCard
      verdict={GO}
      onChallenge={async (dimension, claim, ids) => {
        sent.push([dimension, claim, ids]);
      }}
    />,
  );
  const row = screen.getByLabelText("Scores").querySelector('[data-dimension="competition"]');
  fireEvent.click(within(row as HTMLElement).getByText("Challenge"));
  fireEvent.change(screen.getByLabelText("What is wrong with this score?"), {
    target: { value: "three apps already do this" },
  });
  fireEvent.click(screen.getByText("Send challenge"));
  await screen.findByText(/Challenge sent/);
  expect(sent).toEqual([["competition", "three apps already do this", ["card_bbbbbbbbbbbb#c1"]]]);
  // an abstained dimension has nothing to challenge
  const learning = screen.getByLabelText("Scores").querySelector('[data-dimension="learning"]');
  expect(within(learning as HTMLElement).queryByText("Challenge")).toBeNull();
});

test("a GO card has no what-if list; a PIVOT card lists the changes", () => {
  const apply = async () => undefined;
  const { unmount } = render(<VerdictCard verdict={GO} onWhatIf={apply} />);
  expect(screen.queryByLabelText("What would make it GO")).toBeNull();
  unmount();
  render(<VerdictCard verdict={PIVOT} onWhatIf={apply} />);
  const list = screen.getByLabelText("What would make it GO");
  expect(list.textContent).toMatch(/Narrow to first-year students.*GO at 71\.0.*competition \+1/);
});

test("applying a what-if re-validates as version 2 and shows its verdict (U7)", async () => {
  const history = new FakeHistory();
  render(<ValidatePage ideas={history} stream={async () => undefined} pollMs={5} />);
  fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Study planner" } });
  fireEvent.change(screen.getByLabelText(/Description/), { target: { value: "Plans revision." } });
  fireEvent.click(screen.getByText("Validate"));

  fireEvent.click(await screen.findByText("Apply as new version"));
  await waitFor(() => expect(screen.getByLabelText("Verdict").textContent).toMatch(/v2/));
  expect(history.whatIfs).toEqual([["idea_1", { from_version: 1, option: 0 }]]);
  expect(screen.getByLabelText("Verdict").textContent).toMatch(/GO/);
});

test("history lists ideas and versions and compares two on six dimensions (U9)", async () => {
  const history = new FakeHistory();
  render(<HistoryPage history={history} />);
  const ideas = await screen.findByLabelText("Ideas");
  expect(ideas.textContent).toMatch(/Study planner GO 71\/100/);
  expect(ideas.textContent).toMatch(/Lab notebook no verdict yet/);

  fireEvent.click(screen.getByText("Study planner"));
  const v1 = await screen.findByLabelText(/v1: PIVOT/);
  const compareButton = screen.getByText("Compare", { selector: "button" });
  fireEvent.click(v1);
  expect((compareButton as HTMLButtonElement).disabled).toBe(true); // needs two
  fireEvent.click(screen.getByLabelText(/v2: GO/));
  fireEvent.click(compareButton);

  const table = await screen.findByLabelText("Comparison");
  expect(history.compared).toEqual([
    [
      { ideaId: "idea_1", version: 1, title: "Study planner" },
      { ideaId: "idea_1", version: 2, title: "Study planner" },
    ],
  ]);
  const rows = table.querySelectorAll("tbody tr");
  expect(rows[0].textContent).toBe("Competition2.53.5+1.0");
  expect(rows[1].textContent).toBe("Learning valueabstained4.0");
});
