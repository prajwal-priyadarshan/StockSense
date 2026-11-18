import { useState } from "react";

interface Props {
  decision: "approve" | "reject";
  symbol: string;
  summary: string;
  mode: string | undefined;
  pending: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

/**
 * The final step before a proposal is decided. On paper it is a plain confirm. In LIVE mode, where
 * approving sends a real order, approving also needs the symbol typed exactly (REMAINING-WORK
 * I-12), so a mis-click on the wrong row cannot place an order. Rejecting never needs it.
 */
export function ApprovalConfirm({ decision, symbol, summary, mode, pending, onConfirm, onCancel }: Props) {
  const [typed, setTyped] = useState("");
  const needsSymbol = mode === "live" && decision === "approve";
  const ready = !needsSymbol || typed.trim().toUpperCase() === symbol.toUpperCase();
  return (
    <div
      role="group"
      aria-label={`Confirm ${decision}`}
      style={{ marginTop: "var(--s-2)", padding: "var(--s-2)", border: "var(--border-w) dashed var(--border-strong)" }}
    >
      <p>
        Confirm: {decision} {summary}?
      </p>
      {needsSymbol && (
        <label style={{ display: "block", marginBottom: "var(--s-2)" }}>
          Type {symbol} to place this LIVE order{" "}
          <input value={typed} onChange={(e) => setTyped(e.target.value)} aria-label={`Type ${symbol} to confirm`} />
        </label>
      )}
      <button type="button" onClick={onConfirm} disabled={pending || !ready}>
        Confirm
      </button>{" "}
      <button type="button" onClick={onCancel}>
        Cancel
      </button>
    </div>
  );
}
