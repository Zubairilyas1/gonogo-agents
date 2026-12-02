import type { RankedIdea, VerdictLabel } from "../api";

const BADGE: Record<VerdictLabel, string> = {
  GO: "GO",
  PIVOT: "PIVOT",
  "NO-GO": "NO-GO",
  INSUFFICIENT_EVIDENCE: "NOT ENOUGH EVIDENCE",
};

/** U2: discovered ideas, best first, each with its verdict badge and a one-line reason. */
export function RankedIdeas({ ideas }: { ideas: RankedIdea[] }) {
  if (ideas.length === 0) return <p>No ideas came out of this run.</p>;
  return (
    <ol aria-label="Ranked ideas">
      {ideas.map((idea) => (
        <li key={idea.idea_id}>
          <span className={`badge badge-${idea.verdict.toLowerCase()}`} data-verdict={idea.verdict}>
            {BADGE[idea.verdict]}
          </span>{" "}
          <strong>{idea.title}</strong>
          {idea.score !== null && <span> ({idea.score.toFixed(0)} / 100)</span>}
          <p>{idea.reason}</p>
        </li>
      ))}
    </ol>
  );
}
