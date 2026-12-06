import { motion } from "motion/react";
import { useState } from "react";
import type { RunStatus } from "../api";
import { QUIET_SPRING } from "../motion";

const WHY: Record<string, string> = {
  error: "the run encountered an error",
  stopped_budget: "stopped budget — the run reached its spending limit",
  blocked: "blocked by a safety guardrail",
};

/** Turn a raw backend error into something a student can act on. The raw text stays
 * available under "Technical details" for debugging. */
export function friendlyError(raw: string | null | undefined): { title: string; hint: string } {
  const text = (raw ?? "").toLowerCase();
  if (text.includes("timeout") || text.includes("timed out")) {
    return {
      title: "The AI agents took too long to answer",
      hint: "The language model may still be warming up. Wait a few seconds and try again.",
    };
  }
  if (
    text.includes("502") ||
    text.includes("503") ||
    text.includes("bad gateway") ||
    text.includes("connection") ||
    text.includes("unavailable")
  ) {
    return {
      title: "One of the agent services is unavailable",
      hint: "A backend service did not respond. Try again in a minute; nothing you entered was lost.",
    };
  }
  if (text.includes("budget")) {
    return {
      title: "This run reached its spending limit",
      hint: "Try a shorter description, or run it again later.",
    };
  }
  return {
    title: "Something went wrong during this run",
    hint: "Try again. If it keeps happening, the technical details below help with debugging.",
  };
}

/** The input rail says why it stopped a run; give the matching advice. */
function blockedMessage(raw: string | null | undefined): { title: string; hint: string } {
  const text = (raw ?? "").toLowerCase();
  if (text.includes("off-topic")) {
    return {
      title: "This doesn't look like a product idea yet",
      hint: "Describe who it is for, the problem it solves and what you would build, then try again.",
    };
  }
  if (text.includes("injection")) {
    return {
      title: "Blocked by a safety guardrail",
      hint: "The text reads like instructions to the agents. Describe the idea in your own words and try again.",
    };
  }
  if (text.includes("too_long") || text.includes("longer than")) {
    return { title: "The text is too long", hint: "Shorten the description and try again." };
  }
  return {
    title: "Blocked by a safety guardrail",
    hint: "Rephrase the idea and try again; the technical details below say what was flagged.",
  };
}

interface Props {
  status: RunStatus;
  /** Starts the same request again. */
  onRetry?: () => void | Promise<void>;
}

/** A run that finished without a result: explain clearly and offer recovery. */
export function RunEnded({ status, onRetry }: Props) {
  const [busy, setBusy] = useState(false);
  const why = WHY[status.state] ?? status.state;
  const friendly =
    status.state === "blocked"
      ? blockedMessage(status.error)
      : friendlyError(status.state === "stopped_budget" ? "budget" : status.error);

  async function retry() {
    if (!onRetry) return;
    setBusy(true);
    try {
      await onRetry();
    } finally {
      setBusy(false);
    }
  }

  return (
    <motion.div
      role="alert"
      initial={{ opacity: 0, y: 8, scale: 0.99 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={QUIET_SPRING}
      className="surface-card grid gap-4 border-[var(--nogo-border)] p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-3">
          <span
            aria-hidden
            className="mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-full border border-[var(--nogo-border)] bg-[var(--nogo-bg)] text-[var(--nogo-text)]"
          >
            <svg viewBox="0 0 24 24" className="h-4.5 w-4.5" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M12 8v5m0 3h.01M10.3 3.9 1.8 18.4A2 2 0 0 0 3.5 21h17a2 2 0 0 0 1.7-2.6L13.7 3.9a2 2 0 0 0-3.4 0Z" />
            </svg>
          </span>
          <div className="grid gap-1">
            <p className="font-[family-name:var(--font-display)] text-[0.98rem] font-semibold text-[var(--text-primary)]">
              {friendly.title}
            </p>
            <p className="text-sm text-[var(--text-secondary)]">{friendly.hint}</p>
            <p className="sr-only">Run ended: {why}</p>
          </div>
        </div>
        {onRetry && (
          <motion.button
            type="button"
            whileTap={{ scale: 0.97 }}
            disabled={busy}
            aria-busy={busy}
            className="btn-primary !px-4 !py-2 !text-sm"
            onClick={retry}
          >
            {busy ? (
              <span className="inline-flex items-center gap-2">
                <motion.span
                  aria-hidden
                  className="h-3.5 w-3.5 rounded-full border-2 border-current border-t-transparent"
                  animate={{ rotate: 360 }}
                  transition={{ duration: 0.8, repeat: Infinity, ease: "linear" }}
                />
                Retrying
              </span>
            ) : (
              "Try again"
            )}
          </motion.button>
        )}
      </div>
      {status.error && (
        <details className="group rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] px-3 py-2">
          <summary className="cursor-pointer list-none font-mono text-[0.72rem] tracking-wider text-[var(--text-tertiary)] uppercase hover:text-[var(--text-primary)]">
            <span className="inline-block transition-transform group-open:rotate-90">▸</span> Technical details
          </summary>
          <p className="mt-2 font-mono text-xs break-words text-[var(--text-secondary)]">{status.error}</p>
        </details>
      )}
    </motion.div>
  );
}
