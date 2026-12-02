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
      <h3 id="approval-title">Approve an extra step?</h3>
      <p>{approval.action}</p>
      <p>
        Estimated cost: <strong>${approval.estimated_cost_usd.toFixed(2)}</strong>
      </p>
      <button disabled={busy} onClick={() => decide(true)}>
        Approve
      </button>
      <button disabled={busy} onClick={() => decide(false)}>
        Decline
      </button>
    </div>
  );
}
