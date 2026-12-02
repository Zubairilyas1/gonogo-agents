import { type FormEvent, useState } from "react";
import type { WhatIfChange, WhatIfIn } from "../api";

interface Props {
  options: WhatIfChange[];
  onApply: (change: WhatIfIn) => Promise<void>;
}

/** U7: what would make it GO; applying one re-validates the idea as a new version. */
export function WhatIfList({ options, onApply }: Props) {
  const [own, setOwn] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function apply(change: WhatIfIn) {
    setBusy(true);
    setError(null);
    try {
      await onApply(change);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not apply the change.");
    } finally {
      setBusy(false);
    }
  }

  function submitOwn(event: FormEvent) {
    event.preventDefault();
    if (own.trim()) void apply({ change: own.trim() });
  }

  return (
    <section
      aria-label="What would make it GO"
      className="grid gap-4 rounded-2xl border border-emerald-400/20 bg-emerald-400/[0.03] p-5"
    >
      <h3>What would make it GO</h3>
      {options.length === 0 && <p>No suggested change; you can try your own.</p>}
      <ul className="grid list-none gap-2 !pl-0">
        {options.map((o, i) => (
          <li
            key={o.change}
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--color-line)] bg-white/[0.02] p-3"
          >
            {o.change}{" "}
            <small>
              → {o.new_verdict} at {o.new_score.toFixed(1)}
              {o.dimension ? ` (${o.dimension}${o.delta !== null ? ` ${o.delta > 0 ? "+" : ""}${o.delta}` : ""})` : ""}
            </small>{" "}
            <button
              type="button"
              disabled={busy}
              className="!px-3 !py-1.5 !text-xs"
              onClick={() => apply({ option: i })}
            >
              Apply as new version
            </button>
          </li>
        ))}
      </ul>
      <form onSubmit={submitOwn} aria-label="Your own change" className="sm:grid-cols-[1fr_auto] sm:items-end">
        <label>
          Or describe your own change
          <input value={own} maxLength={500} onChange={(e) => setOwn(e.target.value)} />
        </label>
        <button type="submit" disabled={busy}>
          Apply
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
