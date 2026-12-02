import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { Evidence, IdeasApi, RunStatus, Started, ValidateStarted, Verdict } from "./api";
import { VerdictCard } from "./components/VerdictCard";
import { GO } from "./fixtures";
import { ValidatePage } from "./pages/ValidatePage";

test("the card renders every part of the verdict", async () => {
  const lookup = async (id: string): Promise<Evidence> => ({
    evidence_id: id, card_id: id.split("#")[0], quote: "I need this", source: "hn",
    url: "https://news.ycombinator.com/item?id=1",
  });  // prettier-ignore
  render(<VerdictCard verdict={GO} lookup={lookup} />);
  const card = screen.getByLabelText("Verdict");
  expect(within(card).getByText("GO")).toBeTruthy();
  expect(within(card).getByText("Borderline")).toBeTruthy();
  expect(card.textContent).toMatch(/72\.4 \/ 100/);
  expect(card.textContent).toMatch(/Confidence: 81%/);
  const gates = screen.getByLabelText("Gates").querySelectorAll("li");
  expect([...gates].map((g) => g.getAttribute("data-status"))).toEqual(["pass", "pass", "pass", "pass"]);
  const rows = screen.getByLabelText("Scores").querySelectorAll("tbody tr");
  expect(rows).toHaveLength(6);
  expect(rows[0].textContent).toMatch(/Demand \/ pain.*4\.2.*25%.*80%.*students ask for it/);
  expect(rows[1].textContent).toMatch(/\(weakest\)/);
  expect(rows[5].textContent).toMatch(/abstained/);
  expect(card.textContent).toMatch(/flipped in 3 of 20/);
  expect(card.textContent).toMatch(/engine m11@v1 · rubrics r1 · weights w1/);

  fireEvent.click(within(rows[0] as HTMLElement).getByText("card_aaaaaaaaaaaa#c0"));
  const link = await screen.findByRole("link");
  expect(link.getAttribute("href")).toBe("https://news.ycombinator.com/item?id=1");
  expect(link.getAttribute("rel")).toBe("noopener noreferrer");
});

test("a failed gate shows no score and which gate failed", () => {
  const failed: Verdict = {
    ...GO,
    verdict: "NO-GO",
    stability: "STABLE",
    score: null,
    gates: { evidence: "pass", feasibility: "fail", risk: "not_run", duplicate: "not_run" },
    reasons: ["feasibility gate failed: 300 h needed, 120 h available"],
  };
  render(<VerdictCard verdict={failed} />);
  expect(screen.getByLabelText("Verdict").textContent).toMatch(/none \(a gate failed\)/);
  expect(screen.getByText("feasibility: FAILED")).toBeTruthy();
  expect(screen.getByText("risk: not run")).toBeTruthy();
});

test("insufficient evidence says what was missing (U10)", () => {
  const thin: Verdict = {
    ...GO,
    verdict: "INSUFFICIENT_EVIDENCE",
    score: null,
    missing: ["no evidence of demand from students", "no competitor data"],
  };
  render(<VerdictCard verdict={thin} />);
  expect(screen.getByText("NOT ENOUGH EVIDENCE")).toBeTruthy();
  const missing = screen.getByLabelText("Missing evidence");
  expect(missing.textContent).toMatch(/no evidence of demand from students/);
  expect(missing.textContent).toMatch(/no competitor data/);
});

function status(state: RunStatus["state"], extra: Partial<RunStatus> = {}): RunStatus {
  return { run_id: "run_1", kind: "validate", state, spend_usd: 0, question: null,
           approval: null, result: null, error: null, ...extra };  // prettier-ignore
}

class FakeIdeas implements IdeasApi {
  token = "tok";
  answers: string[] = [];
  validated: [string, string][] = [];

  async validate(title: string, text: string): Promise<ValidateStarted> {
    this.validated.push([title, text]);
    return { run_id: "run_1", state: "queued", idea_id: "idea_1" };
  }
  async getRun(): Promise<RunStatus> {
    if (this.answers.length === 0)
      return status("waiting_answer", { question: "Who pays: students or universities?" });
    return status("done", { result: GO as unknown as Record<string, unknown> });
  }
  async answer(_id: string, text: string): Promise<void> {
    this.answers.push(text);
  }
  async approve(): Promise<void> {}
  async discover(): Promise<Started> {
    throw new Error("not used");
  }
  async evidence(): Promise<Evidence | null> {
    return null;
  }
}

test("validate asks the clarifying question, sends the answer and shows the card", async () => {
  const ideas = new FakeIdeas();
  render(<ValidatePage ideas={ideas} stream={async () => undefined} pollMs={5} />);
  fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Study planner" } });
  fireEvent.change(screen.getByLabelText(/Description/), { target: { value: "Plans revision." } });
  fireEvent.click(screen.getByText("Validate"));

  await screen.findByText("Who pays: students or universities?");
  fireEvent.change(screen.getByLabelText("Your answer"), { target: { value: "students" } });
  fireEvent.click(screen.getByText("Send answer"));

  await waitFor(() => expect(screen.getByLabelText("Verdict")).toBeTruthy());
  expect(ideas.validated).toEqual([["Study planner", "Plans revision."]]);
  expect(ideas.answers).toEqual(["students"]);
});

test("validate needs a title and a description", () => {
  render(<ValidatePage ideas={new FakeIdeas()} stream={async () => undefined} />);
  fireEvent.click(screen.getByText("Validate"));
  expect(screen.getByRole("alert").textContent).toMatch(/title and a description/);
});
