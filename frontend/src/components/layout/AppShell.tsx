import { useEffect, useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { useSystemStatus } from "../../queries/useSystemStatus";
import { useChatQuota } from "../../queries/useChatQuota";
import { useAuth } from "../../lib/AuthContext";
import { formatTimestampIst } from "../../lib/format";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Dashboard" },
  { to: "/chat", label: "Chat" },
  { to: "/alerts", label: "Alerts" },
  { to: "/calibration", label: "Calibration" },
  { to: "/trading", label: "Trading" },
  { to: "/settings", label: "Settings" },
];

function FeedDot({ status }: { status: string | undefined }) {
  // UI-SPEC §8 "Disconnected": the dot turns --warn, not --down - --down means "price down", a
  // different meaning, and reusing it here would make colour carry two meanings at once (§11).
  const color = status === "connected" ? "var(--up)" : "var(--warn)";
  const label = status ?? "unknown";
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: "var(--s-1)" }}>
      <span
        aria-hidden="true"
        style={{ width: 8, height: 8, borderRadius: "50%", background: color, display: "inline-block" }}
      />
      <span>{label}</span>
    </span>
  );
}

/**
 * UI-SPEC §5: top bar (44px) shows workspace, market status + IST time, feed status dot, and
 * trading mode. Side nav is 180px with the alerts item carrying an unread count (left as a plain
 * link for now - no endpoint currently distinguishes read/unread; see report).
 *
 * "Workspace" and "PAPER" are static labels, not invented data: the gateway is single-user with
 * no workspace concept (TRD §7.1), and `trading.py`'s own docstring states nothing in this build
 * can send a live order, so PAPER is simply true, not a toggle the UI reads from anywhere.
 */
export function AppShell({ children }: { children: ReactNode }) {
  const { data: status } = useSystemStatus();
  const { logout } = useAuth();
  const quota = useChatQuota();
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <header
        style={{
          height: 44,
          flex: "0 0 44px",
          display: "flex",
          alignItems: "center",
          gap: "var(--s-4)",
          padding: "0 var(--s-4)",
          borderBottom: "var(--border-w) solid var(--border)",
          fontSize: "var(--fs-sm)",
        }}
      >
        <strong>StockSense</strong>
        <span className="muted">workspace</span>
        <span style={{ marginLeft: "auto" }} />
        <span className="numeric muted">
          NIFTY {status?.market_session ?? "—"} {formatTimestampIst(now.toISOString())}
        </span>
        <FeedDot status={status?.feed_status} />
        <span
          style={{
            border: "var(--border-w) solid var(--border-strong)",
            borderRadius: "var(--radius)",
            padding: "0 var(--s-2)",
            fontSize: "var(--fs-xs)",
          }}
        >
          PAPER
        </span>
        <button type="button" onClick={logout} className="muted" style={{ background: "none", border: "none", cursor: "pointer" }}>
          Sign out
        </button>
      </header>
      <div style={{ display: "flex", flex: 1, minHeight: 0 }}>
        <nav
          aria-label="Primary"
          style={{
            width: 180,
            flex: "0 0 180px",
            borderRight: "var(--border-w) solid var(--border)",
            padding: "var(--s-3)",
            display: "flex",
            flexDirection: "column",
            gap: "var(--s-1)",
          }}
        >
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              style={({ isActive }) => ({
                padding: "var(--s-2)",
                borderRadius: "var(--radius)",
                color: isActive ? "var(--text)" : "var(--text-muted)",
                background: isActive ? "var(--bg-subtle)" : "transparent",
                textDecoration: "none",
              })}
            >
              {item.label}
            </NavLink>
          ))}
          <div style={{ marginTop: "auto", paddingTop: "var(--s-3)", borderTop: "var(--border-w) solid var(--border)" }}>
            <span className="faint" style={{ fontSize: "var(--fs-xs)" }}>
              {quota ? `chat turns left today: ${quota.remaining} of ${quota.limit}` : "chat turns left today: —"}
            </span>
          </div>
        </nav>
        <main
          style={{
            flex: 1,
            minWidth: 0,
            overflow: "auto",
            padding: "var(--s-4)",
            maxWidth: "var(--max-content)",
            width: "100%",
          }}
        >
          {children}
        </main>
      </div>
    </div>
  );
}
