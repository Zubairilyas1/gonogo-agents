import { motion } from "motion/react";
import { type FormEvent, useState } from "react";
import type { WhatIfChange, WhatIfIn } from "../api";
import { staggerItemVariants, staggerListVariants } from "../motion";
import { useToast } from "./Toast";

interface Props {
  options: WhatIfChange[];
  onApply: (change: WhatIfIn) => Promise<void>;
}

/** U7: what would make it GO; applying one re-validates the idea as a new version. */
export function WhatIfList({ options, onApply }: Props) {
  const [own, setOwn] = useState("");
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();

  const busy = activeKey !== null;

  async function apply(change: WhatIfIn, key: string) {
    setActiveKey(key);
    setError(null);
    try {
      await onApply(change);
      if ("change" in change) setOwn("");
      toast("Re-validating idea as a new version...", "info");
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Could not apply the change.";
      setError(msg);
      toast(msg, "error");
    } finally {
      setActiveKey(null);
    }
  }

  function submitOwn(event: FormEvent) {
    event.preventDefault();
    if (!own.trim()) {
      setError("Describe the change you want to test first.");
      return;
    }
    void apply({ change: own.trim() }, "custom");
  }

  return (
    <section
      aria-label="What would make it GO"
      className="surface-inset grid gap-4 p-5"
    >
      <div className="grid gap-1">
        <p className="eyebrow">Path to GO</p>
        <h3>What would make it GO</h3>
      </div>

      {options.length === 0 && (
        <p className="text-sm text-[var(--text-secondary)]">
          No suggested change; you can try your own adjustment below.
        </p>
      )}

      {options.length > 0 && (
        <motion.ul
          variants={staggerListVariants}
          initial="initial"
          animate="animate"
          className="m-0 grid list-none gap-2.5 p-0"
        >
          {options.map((o, i) => {
            const key = `opt-${i}`;
            const isApplying = activeKey === key;
            return (
              <motion.li
                key={o.change}
                variants={staggerItemVariants}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-3"
              >
                <div className="grid gap-1">
                  <span className="text-sm font-medium text-[var(--text-primary)]">{o.change}</span>
                  <small className="font-mono text-xs text-[var(--text-secondary)]">
                    → {o.new_verdict} at {o.new_score.toFixed(1)}
                    {o.dimension
                      ? ` (${o.dimension}${o.delta !== null ? ` ${o.delta > 0 ? "+" : ""}${o.delta}` : ""})`
                      : ""}
                  </small>
                </div>
                <button
                  type="button"
                  disabled={busy}
                  aria-busy={isApplying}
                  className="btn-secondary !px-3 !py-1.5 !text-xs"
                  onClick={() => void apply({ option: i }, key)}
                >
                  {isApplying ? "Applying..." : "Apply as new version"}
                </button>
              </motion.li>
            );
          })}
        </motion.ul>
      )}

      <form
        onSubmit={submitOwn}
        aria-label="Your own change"
        className="border-t border-[var(--border-subtle)] pt-4 sm:grid-cols-[1fr_auto] sm:items-end"
      >
        <label>
          Or describe your own change
          <input
            value={own}
            maxLength={500}
            placeholder="e.g. Narrow target users to university CS labs and drop mobile app"
            onChange={(e) => {
              setError(null);
              setOwn(e.target.value);
            }}
          />
        </label>
        <button
          type="submit"
          disabled={busy}
          aria-busy={activeKey === "custom"}
          className="btn-primary px-5"
        >
          {activeKey === "custom" ? "Applying..." : "Apply"}
        </button>
      </form>

      {error && <p role="alert">{error}</p>}
    </section>
  );
}
