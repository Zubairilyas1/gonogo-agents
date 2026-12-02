import { type FormEvent, useState } from "react";
import type { HistoryApi, IdeasApi, Verdict } from "../api";
import { ApprovalModal } from "../components/ApprovalModal";
import { LiveProgress } from "../components/LiveProgress";
import { RunEnded } from "../components/RunEnded";
import { VerdictCard } from "../components/VerdictCard";
import { type Stream, useRun } from "../useRun";

const MAX_TEXT = 4000;

interface Props {
  /** With challenge and whatIf the card offers U7 and U8 (each starts a new run). */
  ideas: IdeasApi & Partial<Pick<HistoryApi, "challenge" | "whatIf">>;
  stream?: Stream;
  pollMs?: number;
}

/** Validate an idea (U5 clarifying questions), then show its verdict card (U6, U10). */
export function ValidatePage({ ideas, stream, pollMs }: Props) {
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [reply, setReply] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const run = useRun(ideas, stream, pollMs);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    if (!title.trim() || !text.trim()) {
      setFormError("Give the idea a title and a description.");
      return;
    }
    try {
      run.start((await ideas.validate(title.trim(), text.trim())).run_id);
    } catch (e) {
      setFormError(e instanceof Error ? e.message : "Could not start.");
    }
  }

  async function sendAnswer(event: FormEvent) {
    event.preventDefault();
    if (!reply.trim()) return;
    await run.answer(reply.trim());
    setReply("");
  }

  const verdict = run.status?.state === "done" ? (run.status.result as Verdict | null) : null;
  const error = formError ?? run.error;

  return (
    <section aria-label="Validate" className="grid gap-6">
      <form onSubmit={submit} aria-label="Validate an idea" className="glass panel !p-7">
        <h2>Validate your idea</h2>
        <label>
          Title
          <input
            value={title}
            maxLength={200}
            placeholder="e.g. Study group matcher"
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
        <label>
          Description ({text.length}/{MAX_TEXT})
          <textarea
            value={text}
            maxLength={MAX_TEXT}
            rows={6}
            placeholder="Who is it for, what problem does it solve, how does it work?"
            onChange={(e) => setText(e.target.value)}
          />
        </label>
        <button type="submit" disabled={run.running} className="justify-self-start px-6">
          {run.running ? "Validating..." : "Validate"}
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      {run.runId && <LiveProgress progress={run.progress} />}
      {run.status?.question && (
        <form onSubmit={sendAnswer} aria-label="Clarifying question" className="glass panel">
          <h3>A question before we go on</h3>
          <p>{run.status.question}</p>
          <label>
            Your answer
            <input value={reply} maxLength={1000} onChange={(e) => setReply(e.target.value)} />
          </label>
          <button type="submit">Send answer</button>
        </form>
      )}
      {run.status?.approval && <ApprovalModal approval={run.status.approval} onDecide={run.decide} />}
      {run.ended && <RunEnded status={run.ended} />}
      {verdict && (
        <VerdictCard
          verdict={verdict}
          lookup={(id) => ideas.evidence(id)}
          onChallenge={
            ideas.challenge &&
            (async (dimension, claim, evidenceIds) => {
              const started = await ideas.challenge!(verdict.idea_id, {
                version: verdict.version,
                dimension,
                claim,
                evidence_ids: evidenceIds,
              });
              run.start(started.run_id);
            })
          }
          onWhatIf={
            ideas.whatIf &&
            (async (change) => {
              const started = await ideas.whatIf!(verdict.idea_id, {
                from_version: verdict.version,
                ...change,
              });
              run.start(started.run_id); // its verdict is the new version's
            })
          }
        />
      )}
    </section>
  );
}
