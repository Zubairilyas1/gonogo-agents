import type { RankedIdea, VerdictLabel } from "../api";

const BADGE: Record<VerdictLabel, string> = {
  GO: "GO",
  PIVOT: "PIVOT",
  "NO-GO": "NO-GO",
  INSUFFICIENT_EVIDENCE: "NOT ENOUGH EVIDENCE",
};

/** U2: discovered ideas, best first, each with its verdict badge and a one-line reason. */
export function RankedIdeas({ ideas }: { ideas: RankedIdea[] }) {
  if (ideas.length === 0) return <p className="muted">No ideas came out of this run.</p>;
  return (
    <ol aria-label="Ranked ideas" className="grid list-none gap-3 !pl-0 sm:grid-cols-2">
      {ideas.map((idea) => (
        <li
          key={idea.idea_id}
          className="glass grid gap-3 !rounded-2xl p-5 transition hover:border-[var(--color-line-strong)]"
        >
          <span className={`badge badge-${idea.verdict.toLowerCase()}`} data-verdict={idea.verdict}>
            {BADGE[idea.verdict]}
          </span>
          <div className="flex items-baseline justify-between gap-3">
            <strong className="text-[1.05rem]">{idea.title}</strong>
            {idea.score !== null && (
              <span className="text-sm text-[var(--color-muted)] tabular-nums">
                {" "}
                ({idea.score.toFixed(0)} / 100)
              </span>
            )}
          </div>
          <p className="text-sm text-[var(--color-muted)]">{idea.reason}</p>
        </li>
      ))}
    </ol>
  );
}
