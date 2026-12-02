import { useEffect, useState } from "react";
import type { CompareOut, HistoryApi, IdeaSummary, Side, VersionOut } from "../api";

const DIMENSION_LABEL: Record<string, string> = {
  demand_pain: "Demand / pain",
  competition: "Competition",
  differentiation: "Differentiation",
  feasibility: "Feasibility",
  risk: "Risk",
  learning: "Learning value",
};

const fmt = (x: number | null) => (x === null ? "abstained" : x.toFixed(1));
const key = (s: Side) => `${s.ideaId}@${s.version}`;

/** U9: every idea and version with its verdict; pick two to compare on six dimensions. */
export function HistoryPage({ history }: { history: HistoryApi }) {
  const [ideas, setIdeas] = useState<IdeaSummary[]>([]);
  const [open, setOpen] = useState<string | null>(null);
  const [versions, setVersions] = useState<VersionOut[]>([]);
  const [picked, setPicked] = useState<(Side & { title: string })[]>([]);
  const [comparison, setComparison] = useState<CompareOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    history.listIdeas().then(
      (page) => setIdeas(page.items),
      (e: Error) => setError(e.message),
    );
  }, [history]);

  async function show(ideaId: string) {
    setOpen(ideaId);
    try {
      setVersions(await history.versions(ideaId));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load versions.");
    }
  }

  /** Keep the two most recent picks; picking one again removes it. */
  function toggle(side: Side & { title: string }) {
    setComparison(null);
    setPicked((now) =>
      now.some((p) => key(p) === key(side))
        ? now.filter((p) => key(p) !== key(side))
        : [...now, side].slice(-2),
    );
  }

  async function compare() {
    setError(null);
    try {
      setComparison(await history.compare(picked[0], picked[1]));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not compare.");
    }
  }

  const title = ideas.find((i) => i.id === open)?.title ?? "";
  return (
    <section aria-label="History" className="grid gap-6">
      <h2>Your ideas</h2>
      {error && <p role="alert">{error}</p>}
      {ideas.length === 0 && !error && (
        <p className="glass panel text-[var(--color-muted)]">No ideas yet: validate or discover one.</p>
      )}
      <ul aria-label="Ideas" className="glass grid list-none !gap-0 overflow-hidden !pl-0">
        {ideas.map((idea) => (
          <li
            key={idea.id}
            className="flex flex-wrap items-center gap-3 border-b border-[var(--color-line)] px-5 py-4 last:border-b-0"
          >
            <button
              type="button"
              className="btn-ghost !border-transparent !bg-transparent !px-0 text-left !text-[0.95rem] hover:!text-[var(--color-accent-2)]"
              onClick={() => show(idea.id)}
            >
              {idea.title}
            </button>{" "}
            {idea.verdict ? (
              <span className="badge" data-verdict={idea.verdict.verdict}>
                {idea.verdict.verdict}
                {idea.verdict.score !== null && ` ${idea.verdict.score.toFixed(0)}/100`}
              </span>
            ) : (
              <span className="badge">no verdict yet</span>
            )}{" "}
            <small className="ml-auto text-[var(--color-faint)]">
              v{idea.latest_version ?? "-"} · {idea.source}
            </small>
          </li>
        ))}
      </ul>

      {open && (
        <section aria-label="Versions" className="glass panel grid gap-4">
          <h3>Versions of {title}</h3>
          <ol className="grid list-none gap-3 !pl-0">
            {versions.map((v) => {
              const side = { ideaId: open, version: v.version, title };
              const checked = picked.some((p) => key(p) === key(side));
              return (
                <li
                  key={v.version}
                  className="grid gap-2 rounded-xl border border-[var(--color-line)] bg-white/[0.02] p-4"
                >
                  <label className="!flex items-center gap-3 !text-sm !text-[var(--color-text)]">
                    <input
                      className="!w-4 accent-[var(--color-accent)]"
                      type="checkbox"
                      checked={checked}
                      disabled={!v.verdict}
                      onChange={() => toggle(side)}
                    />
                    v{v.version}: {v.verdict ? v.verdict.verdict : "no verdict"}
                  </label>
                  <p className="text-sm text-[var(--color-muted)]">{v.text}</p>
                </li>
              );
            })}
          </ol>
        </section>
      )}

      <div className="flex flex-wrap items-center justify-between gap-4">
      <p className="text-sm text-[var(--color-muted)]">
        Compare:{" "}
        {picked.length === 0
          ? "tick two versions (of one idea or of two ideas)"
          : picked.map((p) => `${p.title} v${p.version}`).join(" vs ")}
      </p>
      <button type="button" disabled={picked.length !== 2} onClick={compare}>
        Compare
      </button>
      </div>

      {comparison && (
        <div className="glass panel overflow-x-auto">
        <table aria-label="Comparison">
          <thead>
            <tr>
              <th>Dimension</th>
              <th>
                {comparison.a.title} v{comparison.a.version} ({comparison.a.verdict})
              </th>
              <th>
                {comparison.b.title} v{comparison.b.version} ({comparison.b.verdict})
              </th>
              <th>Change</th>
            </tr>
          </thead>
          <tbody>
            {comparison.dimensions.map((d) => (
              <tr key={d.dimension} data-dimension={d.dimension}>
                <td>{DIMENSION_LABEL[d.dimension] ?? d.dimension}</td>
                <td>{fmt(d.a)}</td>
                <td>{fmt(d.b)}</td>
                <td>{d.delta === null ? "" : `${d.delta > 0 ? "+" : ""}${d.delta.toFixed(1)}`}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
    </section>
  );
}
