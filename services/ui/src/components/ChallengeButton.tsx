import { type FormEvent, useState } from "react";
import type { DimensionScore } from "../api";

interface Props {
  score: DimensionScore;
  onChallenge: (claim: string) => Promise<void>;
}

/** U8: dispute one claim on the card; the Skeptic and critic look at it again. */
export function ChallengeButton({ score, onChallenge }: Props) {
  const [open, setOpen] = useState(false);
  const [claim, setClaim] = useState("");
  const [message, setMessage] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!claim.trim()) return;
    try {
      await onChallenge(claim.trim());
      setOpen(false);
      setClaim("");
      setMessage("Challenge sent: the agents will look at it again.");
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not send the challenge.");
    }
  }

  if (!open)
    return (
      <>
        <button type="button" className="btn-ghost !px-3 !py-1.5 !text-xs" onClick={() => setOpen(true)}>
          Challenge
        </button>
        {message && <small role="status">{message}</small>}
      </>
    );
  return (
    <form onSubmit={submit} aria-label={`Challenge ${score.dimension}`} className="min-w-[240px]">
      <label>
        What is wrong with this score?
        <textarea
          value={claim}
          maxLength={500}
          rows={2}
          placeholder={score.reason || "e.g. there are already three apps that do this"}
          onChange={(e) => setClaim(e.target.value)}
        />
      </label>
      <button type="submit">Send challenge</button>
      <button type="button" className="btn-ghost" onClick={() => setOpen(false)}>
        Cancel
      </button>
    </form>
  );
}
