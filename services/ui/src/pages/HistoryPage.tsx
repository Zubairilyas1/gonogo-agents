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
    <section aria-label="History">
      <h2>Your ideas</h2>
      {error && <p role="alert">{error}</p>}
      {ideas.length === 0 && !error && <p>No ideas yet: validate or discover one.</p>}
      <ul aria-label="Ideas">
        {ideas.map((idea) => (
          <li key={idea.id}>
            <button type="button" onClick={() => show(idea.id)}>
              {idea.title}
            </button>{" "}
            {idea.verdict ? (
              <span data-verdict={idea.verdict.verdict}>
                {idea.verdict.verdict}
                {idea.verdict.score !== null && ` ${idea.verdict.score.toFixed(0)}/100`}
              </span>
            ) : (
              <span>no verdict yet</span>
            )}{" "}
            <small>
              v{idea.latest_version ?? "-"} · {idea.source}
            </small>
          </li>
        ))}
      </ul>

      {open && (
        <section aria-label="Versions">
          <h3>Versions of {title}</h3>
          <ol>
            {versions.map((v) => {
              const side = { ideaId: open, version: v.version, title };
              const checked = picked.some((p) => key(p) === key(side));
              return (
                <li key={v.version}>
                  <label>
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={!v.verdict}
                      onChange={() => toggle(side)}
                    />
                    v{v.version}: {v.verdict ? v.verdict.verdict : "no verdict"}
                  </label>
                  <p>{v.text}</p>
                </li>
              );
            })}
          </ol>
        </section>
      )}

      <p>
        Compare:{" "}
        {picked.length === 0
          ? "tick two versions (of one idea or of two ideas)"
          : picked.map((p) => `${p.title} v${p.version}`).join(" vs ")}
      </p>
      <button type="button" disabled={picked.length !== 2} onClick={compare}>
        Compare
      </button>

      {comparison && (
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
      )}
    </section>
  );
}
