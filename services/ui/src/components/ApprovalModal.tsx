import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import type { PendingApproval } from "../api";
import { modalSheetVariants } from "../motion";

interface Props {
  approval: PendingApproval;
  onDecide: (approve: boolean) => Promise<void>;
}

/** U4: native modal dialog for expensive steps, with focus trap, Escape handling, and error feedback. */
export function ApprovalModal({ approval, onDecide }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const supportsShowModal =
    typeof HTMLDialogElement !== "undefined" && typeof HTMLDialogElement.prototype.showModal === "function";

  useEffect(() => {
    const el = ref.current;
    if (!el || !supportsShowModal) return;
    if (!el.open) el.showModal();
    return () => {
      if (el.open) el.close();
    };
  }, [supportsShowModal]);

  async function decide(approve: boolean) {
    setBusy(true);
    setError(null);
    try {
      await onDecide(approve);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not submit your decision.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={ref}
      open={!supportsShowModal || undefined}
      role="dialog"
      aria-modal="true"
      aria-labelledby="approval-title"
      className="gonogo-dialog"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) void decide(false);
      }}
    >
      <motion.div
        variants={modalSheetVariants}
        initial="initial"
        animate="animate"
        exit="exit"
        className="surface-card grid gap-5 p-7 shadow-[var(--shadow-float)]"
      >
        <div className="grid gap-1.5">
          <p className="eyebrow">Approval required</p>
          <h3 id="approval-title" className="text-lg font-semibold">
            Approve an extra step?
          </h3>
        </div>

        <p className="text-sm leading-relaxed text-[var(--text-secondary)]">{approval.action}</p>

        <div className="surface-inset flex items-center justify-between px-4 py-3 text-sm">
          <span className="text-[var(--text-secondary)]">Estimated cost</span>
          <strong className="font-mono text-base font-semibold tabular-nums text-[var(--text-primary)]">
            ${approval.estimated_cost_usd.toFixed(2)}
          </strong>
        </div>

        {error && <p role="alert">{error}</p>}

        <div className="grid grid-cols-2 gap-3 pt-1">
          <motion.button
            type="button"
            disabled={busy}
            aria-busy={busy}
            whileTap={{ scale: 0.985 }}
            className="btn-primary"
            onClick={() => void decide(true)}
          >
            {busy ? "Sending..." : "Approve"}
          </motion.button>
          <button
            type="button"
            disabled={busy}
            className="btn-secondary"
            onClick={() => void decide(false)}
          >
            Decline
          </button>
        </div>
      </motion.div>
    </dialog>
  );
}
