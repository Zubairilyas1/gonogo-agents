import { AnimatePresence, motion } from "motion/react";
import { type FormEvent, useEffect, useState } from "react";
import type { HistoryApi, IdeasApi, Verdict } from "../api";
import { ApprovalModal } from "../components/ApprovalModal";
import { LiveProgress } from "../components/LiveProgress";
import { RunEnded } from "../components/RunEnded";
import { VerdictCard } from "../components/VerdictCard";
import { QUIET_SPRING } from "../motion";
import { type Stream, useRun } from "../useRun";

const MAX_TEXT = 4000;
/** Shorter than this the agents cannot score anything ("dd" was being sent). */
const MIN_TEXT = 12;
const MAX_TITLE = 200;

interface Props {
  /** With challenge and whatIf the card offers U7 and U8 (each starts a new run). */
  ideas: IdeasApi & Partial<Pick<HistoryApi, "challenge" | "whatIf">>;
  stream?: Stream;
  pollMs?: number;
  /** sessionStorage key: when set, a page reload resumes the run in progress (and its
   * verdict), and the typed title and description survive the reload. */
  persistKey?: string;
}

function readSession(key: string | undefined): Record<string, string> {
  if (!key) return {};
  try {
    return JSON.parse(sessionStorage.getItem(key) ?? "{}") as Record<string, string>;
  } catch {
    return {};
  }
}

function writeSession(key: string | undefined, value: Record<string, string>) {
  if (!key) return;
  try {
    sessionStorage.setItem(key, JSON.stringify(value));
  } catch {
    // storage unavailable: resuming is a convenience only
  }
}

function VerdictSkeleton() {
  return (
    <div aria-label="Preparing verdict" className="bezel-shell">
      <div className="bezel-inner grid gap-6 p-7">
        <div className="flex items-center justify-between">
          <div className="flex gap-2">
            <div className="skeleton h-6 w-20 rounded-full" />
            <div className="skeleton h-6 w-20 rounded-full" />
          </div>
          <div className="skeleton h-9 w-20" />
        </div>
        <div className="skeleton h-2.5 w-full rounded-full" />
        <div className="grid gap-2.5">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="skeleton h-10 w-full" />
          ))}
        </div>
      </div>
    </div>
  );
}

/** Validate an idea (U5 clarifying questions), then show its verdict dossier (U6, U10). */
export function ValidatePage({ ideas, stream, pollMs, persistKey }: Props) {
  const [saved] = useState(() => readSession(persistKey));
  const [title, setTitle] = useState(saved.title ?? "");
  const [text, setText] = useState(saved.text ?? "");
  const [reply, setReply] = useState("");
  const [replyBusy, setReplyBusy] = useState(false);
  const [replyError, setReplyError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const run = useRun(ideas, stream, pollMs);

  // Resume the run that was in progress before a reload.
  useEffect(() => {
    if (saved.runId) run.start(saved.runId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    writeSession(persistKey, { title, text, ...(run.runId ? { runId: run.runId } : {}) });
  }, [persistKey, title, text, run.runId]);

  async function startValidation() {
    setFormError(null);
    if (!title.trim() || !text.trim()) {
      setFormError("Give the idea a title and a description.");
      return;
    }
    if (text.trim().length < MIN_TEXT) {
      setFormError(
        `Describe the idea in at least ${MIN_TEXT} characters: who it is for, the problem, and what you would build.`,
      );
      return;
    }
    try {
      run.start((await ideas.validate(title.trim(), text.trim())).run_id);
    } catch (e) {
      setFormError(e instanceof Error ? e.message : "Could not start.");
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    await startValidation();
  }

  async function sendAnswer(event: FormEvent) {
    event.preventDefault();
    setReplyError(null);
    if (!reply.trim()) {
      setReplyError("Please enter a short answer so the agents can continue.");
      return;
    }
    setReplyBusy(true);
    try {
      await run.answer(reply.trim());
      setReply("");
    } catch (e) {
      setReplyError(e instanceof Error ? e.message : "Could not send your answer.");
    } finally {
      setReplyBusy(false);
    }
  }

  const verdict = run.status?.state === "done" ? (run.status.result as Verdict | null) : null;
  const error = formError ?? run.error;
  const nearLimit = text.length > MAX_TEXT * 0.9;
  const ready = title.trim().length > 0 && text.trim().length >= MIN_TEXT;

  return (
    <section aria-label="Validate" className="grid gap-7">
      {/* Sculpted Double-Bezel Idea Composer */}
      <div className="bezel-shell">
        <form onSubmit={submit} aria-label="Validate an idea" className="bezel-inner grid gap-5 p-6 sm:p-8">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] pb-4">
            <h2>Validate your idea</h2>
            <span
              className="badge"
              data-verdict={ready ? "GO" : undefined}
            >
              {ready ? "Ready to score" : "Draft"}
            </span>
          </div>

          <div className="grid gap-1.5">
            <div className="flex items-center justify-between">
              <label htmlFor="validate-title" className="!block">
                Title
              </label>
              <span className="font-mono text-[0.72rem] text-[var(--text-tertiary)] tabular-nums">
                {title.length}/{MAX_TITLE}
              </span>
            </div>
            <input
              id="validate-title"
              value={title}
              maxLength={MAX_TITLE}
              placeholder="e.g. Automated PR feedback assistant for CS labs"
              className="!h-11 !rounded-xl shadow-[inset_0_1px_2px_rgb(0_0_0/0.14)]"
              onChange={(e) => {
                setFormError(null);
                setTitle(e.target.value);
              }}
            />
          </div>

          <label>
            <span className="flex items-center justify-between">
              <span>
                Description ({text.length}/{MAX_TEXT})
              </span>
              {nearLimit && (
                <span className="text-xs text-[var(--pivot-text)]">Approaching character limit</span>
              )}
            </span>
            <textarea
              value={text}
              maxLength={MAX_TEXT}
              rows={6}
              className="!rounded-xl shadow-[inset_0_1px_2px_rgb(0_0_0/0.14)]"
              placeholder="Who is it for, what problem does it solve, how does it work, and what scope fits your timeline?"
              onChange={(e) => {
                setFormError(null);
                setText(e.target.value);
              }}
            />
          </label>

          <div className="flex items-center gap-3 border-t border-[var(--border-subtle)] pt-5">
            <motion.button
              type="submit"
              disabled={run.running}
              aria-busy={run.running}
              whileTap={{ scale: 0.985 }}
              className="btn-primary !h-11 !rounded-xl px-6"
            >
              {run.running ? "Validating..." : "Validate"}
            </motion.button>
          </div>
        </form>
      </div>

      {error && <p role="alert">{error}</p>}

      {run.runId && <LiveProgress progress={run.progress} />}

      <AnimatePresence>
        {run.status?.question && (
          <motion.div
            key="clarifying-question"
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={QUIET_SPRING}
            className="bezel-shell"
          >
            <form
              onSubmit={sendAnswer}
              aria-label="Clarifying question"
              className="bezel-inner grid gap-4 !border-[var(--accent)] p-6"
            >
              <div className="grid gap-1">
                <p className="eyebrow">Input needed</p>
                <h3>A question before we go on</h3>
              </div>
              <p className="text-sm leading-relaxed text-[var(--text-primary)]">{run.status.question}</p>
              <label>
                Your answer
                <textarea
                  value={reply}
                  maxLength={1000}
                  rows={3}
                  className="!min-h-[4.5rem] !rounded-xl shadow-[inset_0_1px_2px_rgb(0_0_0/0.14)]"
                  placeholder="Write a clear, specific answer..."
                  onChange={(e) => {
                    setReplyError(null);
                    setReply(e.target.value);
                  }}
                />
              </label>
              {replyError && <p role="alert">{replyError}</p>}
              <div className="flex items-center gap-3">
                <motion.button
                  type="submit"
                  disabled={replyBusy}
                  aria-busy={replyBusy}
                  whileTap={{ scale: 0.985 }}
                  className="btn-primary !rounded-xl"
                >
                  {replyBusy ? "Sending..." : "Send answer"}
                </motion.button>
              </div>
            </form>
          </motion.div>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {run.status?.approval && (
          <ApprovalModal approval={run.status.approval} onDecide={run.decide} />
        )}
      </AnimatePresence>

      {run.ended && <RunEnded status={run.ended} onRetry={startValidation} />}

      {run.running && !verdict && !run.ended && !run.status?.question && <VerdictSkeleton />}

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
              run.start(started.run_id);
            })
          }
        />
      )}
    </section>
  );
}
