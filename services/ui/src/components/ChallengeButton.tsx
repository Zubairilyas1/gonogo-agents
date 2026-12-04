import { AnimatePresence, motion } from "motion/react";
import { type FormEvent, useState } from "react";
import type { DimensionScore } from "../api";
import { drawerVariants } from "../motion";
import { useToast } from "./Toast";

interface Props {
  score: DimensionScore;
  onChallenge: (claim: string) => Promise<void>;
}

/** U8: dispute one claim on the card; the Skeptic and critic look at it again. */
export function ChallengeButton({ score, onChallenge }: Props) {
  const [open, setOpen] = useState(false);
  const [claim, setClaim] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const toast = useToast();

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (!claim.trim()) {
      setError("Describe what is wrong with this score.");
      return;
    }
    setBusy(true);
    try {
      await onChallenge(claim.trim());
      setOpen(false);
      setClaim("");
      const ok = "Challenge sent: the agents will look at it again.";
      setMessage(ok);
      toast(ok, "info");
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Could not send the challenge.";
      setError(msg);
      toast(msg, "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-2">
      {!open ? (
        <div className="grid justify-items-start gap-1">
          <button
            type="button"
            aria-expanded={open}
            className="btn-secondary !px-2.5 !py-1 !text-xs"
            onClick={() => {
              setError(null);
              setOpen(true);
            }}
          >
            Challenge
          </button>
          {message && (
            <small role="status" className="text-xs">
              {message}
            </small>
          )}
        </div>
      ) : (
        <AnimatePresence>
          <motion.form
            key="challenge-form"
            variants={drawerVariants}
            initial="initial"
            animate="animate"
            exit="exit"
            onSubmit={submit}
            aria-label={`Challenge ${score.dimension}`}
            className="surface-inset min-w-[230px] gap-2.5 p-3"
          >
            <label className="!text-xs">
              What is wrong with this score?
              <textarea
                value={claim}
                maxLength={500}
                rows={2}
                className="!min-h-[3.5rem] !text-xs"
                placeholder={score.reason || "e.g. there are already three apps that do this"}
                onChange={(e) => {
                  setError(null);
                  setClaim(e.target.value);
                }}
              />
            </label>
            {error && <p role="alert" className="!py-1.5 !text-xs">{error}</p>}
            <div className="flex items-center gap-2">
              <button
                type="submit"
                disabled={busy}
                aria-busy={busy}
                className="btn-primary !px-3 !py-1.5 !text-xs"
              >
                {busy ? "Sending..." : "Send challenge"}
              </button>
              <button
                type="button"
                disabled={busy}
                className="btn-ghost !px-2.5 !py-1.5 !text-xs"
                onClick={() => {
                  setError(null);
                  setOpen(false);
                }}
              >
                Cancel
              </button>
            </div>
          </motion.form>
        </AnimatePresence>
      )}
    </div>
  );
}
