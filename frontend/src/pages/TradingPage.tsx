import { useState } from "react";
import { useDecideProposal, useKillSwitch, useOrders, useProposals, useSetKillSwitch } from "../queries/useTrading";
import { LoadingBlock } from "../components/state/LoadingBlock";
import { ErrorState } from "../components/state/ErrorState";
import { EmptyState } from "../components/state/EmptyState";
import { ModeBadge } from "../components/state/ModeBadge";
import { ApprovalConfirm } from "../components/ui/ApprovalConfirm";
import { useSystemStatus } from "../queries/useSystemStatus";
import { ApiError } from "../lib/apiClient";
import { copy } from "../copy";
import { formatMoney, formatQuantity, formatTimestampIst } from "../lib/format";

/**
 * UI-SPEC §6.8 Proposals and Orders. Trading is paper-only end to end in this build
 * (`trading.py`'s own docstring: "Nothing here can send a live order"). The page still shows PAPER or
 * LIVE and, in LIVE, makes an approval require the symbol typed, so the safeguard exists before the
 * first live order does.
 */
export function TradingPage() {
  const proposals = useProposals();
  const orders = useOrders();
  const killSwitch = useKillSwitch();
  const decide = useDecideProposal();
  const status = useSystemStatus();
  const mode = status.data?.trading_mode;
  const setKillSwitch = useSetKillSwitch();

  const [confirming, setConfirming] = useState<{ proposalId: string; decision: "approve" | "reject" } | null>(null);
  const [killDialogOpen, setKillDialogOpen] = useState(false);
  const [killReason, setKillReason] = useState("");
  const [killPassword, setKillPassword] = useState("");

  async function confirmDecision() {
    if (!confirming) return;
    await decide.mutateAsync(confirming);
    setConfirming(null);
  }

  async function confirmKillSwitch() {
    const active = !killSwitch.data?.active;
    await setKillSwitch.mutateAsync({ active, reason: killReason, password: killPassword });
    setKillDialogOpen(false);
    setKillReason("");
    setKillPassword("");
  }

  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", gap: "var(--s-4)", marginBottom: "var(--s-5)" }}>
        <h1 style={{ fontSize: "var(--fs-xl)", margin: 0 }}>Trading</h1>
        <ModeBadge mode={mode} />
        <button
          type="button"
          onClick={() => setKillDialogOpen(true)}
          style={{
            marginLeft: "auto",
            border: "var(--border-w) solid var(--border-strong)",
            borderRadius: "var(--radius)",
            padding: "var(--s-1) var(--s-3)",
            background: killSwitch.data?.active ? "var(--down)" : "transparent",
            color: killSwitch.data?.active ? "#fff" : "inherit",
            cursor: "pointer",
          }}
        >
          Kill switch: {killSwitch.data ? (killSwitch.data.active ? "armed" : "off") : "—"}
        </button>
      </div>
      {killSwitch.data?.active && killSwitch.data.by && (
        <p className="muted">
          Last toggled by {killSwitch.data.by} at {formatTimestampIst(killSwitch.data.at)}: {killSwitch.data.reason}
        </p>
      )}

      {killDialogOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Confirm kill switch"
          style={{
            border: "var(--border-w) solid var(--border-strong)",
            borderRadius: "var(--radius)",
            padding: "var(--s-4)",
            marginBottom: "var(--s-5)",
            background: "var(--bg-subtle)",
          }}
        >
          <p>{killSwitch.data?.active ? "Disarm" : "Arm"} the kill switch? Arming cancels every open order.</p>
          <label style={{ display: "block", marginBottom: "var(--s-2)" }}>
            <span className="muted">Reason</span>
            <input value={killReason} onChange={(e) => setKillReason(e.target.value)} style={{ display: "block", width: "100%" }} />
          </label>
          <label style={{ display: "block", marginBottom: "var(--s-3)" }}>
            <span className="muted">Password (re-authentication)</span>
            <input
              type="password"
              value={killPassword}
              onChange={(e) => setKillPassword(e.target.value)}
              style={{ display: "block", width: "100%" }}
            />
          </label>
          {setKillSwitch.isError && (
            <p role="alert" className="down">
              {setKillSwitch.error instanceof ApiError ? setKillSwitch.error.detail : copy.unexpectedError("n/a")}
            </p>
          )}
          <div style={{ display: "flex", gap: "var(--s-2)" }}>
            <button type="button" onClick={confirmKillSwitch} disabled={setKillSwitch.isPending || !killReason || !killPassword}>
              Confirm
            </button>
            <button type="button" onClick={() => setKillDialogOpen(false)}>
              Cancel
            </button>
          </div>
        </div>
      )}

      <section style={{ marginBottom: "var(--s-6)" }}>
        <h2 style={{ fontSize: "var(--fs-lg)" }}>Proposals</h2>
        {proposals.isLoading && <LoadingBlock height={240} label="Loading proposals" />}
        {proposals.isError && (
          <ErrorState
            detail={proposals.error instanceof ApiError ? proposals.error.detail : copy.unexpectedError("n/a")}
            onRetry={() => proposals.refetch()}
          />
        )}
        {proposals.data && proposals.data.length === 0 && <EmptyState message="No proposals awaiting approval." />}
        {proposals.data?.map((p) => (
          <div
            key={p.proposal_id}
            style={{
              border: "var(--border-w) solid var(--border)",
              borderRadius: "var(--radius)",
              padding: "var(--s-3)",
              marginBottom: "var(--s-3)",
            }}
          >
            <p style={{ margin: 0 }}>
              <strong>{p.side.toUpperCase()}</strong> {formatQuantity(p.quantity)} {p.symbol} @ {formatMoney(p.limit_price)} (
              {p.state})
            </p>
            <p className="muted" style={{ margin: "var(--s-1) 0" }}>
              notional {formatMoney(p.notional)} &middot; expires {formatTimestampIst(p.expires_at)}
            </p>
            {p.proposal_sanity.length > 0 && (
              <ul className="muted">
                {p.proposal_sanity.map((c, i) => (
                  <li key={i}>
                    {c.check}: {c.action} (factor {c.factor})
                  </li>
                ))}
              </ul>
            )}
            {p.state === "awaiting_approval" && (
              <div style={{ display: "flex", gap: "var(--s-2)" }}>
                <button type="button" onClick={() => setConfirming({ proposalId: p.proposal_id, decision: "approve" })}>
                  Approve
                </button>
                <button type="button" onClick={() => setConfirming({ proposalId: p.proposal_id, decision: "reject" })}>
                  Reject
                </button>
              </div>
            )}
            {confirming?.proposalId === p.proposal_id && (
              <ApprovalConfirm
                decision={confirming.decision}
                symbol={p.symbol}
                summary={`${formatQuantity(p.quantity)} ${p.symbol} @ ${formatMoney(p.limit_price)}`}
                mode={mode}
                pending={decide.isPending}
                onConfirm={confirmDecision}
                onCancel={() => setConfirming(null)}
              />
            )}
          </div>
        ))}
      </section>

      <section>
        <h2 style={{ fontSize: "var(--fs-lg)" }}>Orders</h2>
        {orders.isLoading && <LoadingBlock height={240} label="Loading orders" />}
        {orders.isError && (
          <ErrorState
            detail={orders.error instanceof ApiError ? orders.error.detail : copy.unexpectedError("n/a")}
            onRetry={() => orders.refetch()}
          />
        )}
        {orders.data && orders.data.length === 0 && <EmptyState message="No orders yet." />}
        {orders.data && orders.data.length > 0 && (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Order</th>
                  <th scope="col">Symbol</th>
                  <th scope="col">Side</th>
                  <th scope="col" className="numeric">
                    Qty
                  </th>
                  <th scope="col">State</th>
                  <th scope="col" className="numeric">
                    Filled
                  </th>
                  <th scope="col" className="numeric">
                    Avg price
                  </th>
                </tr>
              </thead>
              <tbody>
                {orders.data.map((o) => (
                  <tr key={o.client_order_id}>
                    <td>{o.client_order_id}</td>
                    <td>{o.symbol}</td>
                    <td>{o.side}</td>
                    <td className="numeric">{formatQuantity(o.quantity)}</td>
                    <td>{o.state}</td>
                    <td className="numeric">{formatQuantity(o.filled_quantity)}</td>
                    <td className="numeric">{o.average_price !== null ? formatMoney(o.average_price) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
