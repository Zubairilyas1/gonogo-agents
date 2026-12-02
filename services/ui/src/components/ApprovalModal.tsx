import { useState } from "react";
import type { PendingApproval } from "../api";

interface Props {
  approval: PendingApproval;
  onDecide: (approve: boolean) => Promise<void>;
}

/** U4: an expensive step waits for the student's yes or no, with its estimated cost. */
export function ApprovalModal({ approval, onDecide }: Props) {
  const [busy, setBusy] = useState(false);

  async function decide(approve: boolean) {
    setBusy(true);
    try {
      await onDecide(approve);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div role="dialog" aria-modal="true" aria-labelledby="approval-title">
      <div className="glass panel grid w-[min(92vw,420px)] gap-4 !p-7">
        <p className="eyebrow">Needs your approval</p>
        <h3 id="approval-title">Approve an extra step?</h3>
        <p className="text-[var(--color-muted)]">{approval.action}</p>
        <p className="flex items-center justify-between rounded-xl border border-[var(--color-line)] bg-white/[0.03] px-4 py-3 text-sm">
          Estimated cost: <strong className="text-lg tabular-nums">${approval.estimated_cost_usd.toFixed(2)}</strong>
        </p>
        <div className="grid grid-cols-2 gap-3">
          <button disabled={busy} onClick={() => decide(true)}>
            Approve
          </button>
          <button disabled={busy} className="btn-ghost" onClick={() => decide(false)}>
            Decline
          </button>
        </div>
      </div>
    </div>
  );
}
