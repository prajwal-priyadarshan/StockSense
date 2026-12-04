import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink } from "react-router-dom";
import { Logo } from "../brand/Logo";
import { RegimeChip } from "../data/RegimeChip";
import { DataAge } from "../state/DataAge";
import { useSystemStatus } from "../../queries/useSystemStatus";
import { useChatQuota } from "../../queries/useChatQuota";
import { useAuth } from "../../lib/AuthContext";
import { formatTimestampIst } from "../../lib/format";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Dashboard" },
  { to: "/chat", label: "Chat" },
  { to: "/alerts", label: "Alerts" },
  { to: "/calibration", label: "Track record" },
];

function FeedDot({ status }: { status: string | undefined }) {
  // UI-SPEC §8 "Disconnected": the dot turns --warn, not --down - --down means "price down", a
  // different meaning, and reusing it here would make colour carry two meanings at once (§11).
  const connected = status === "connected";
  const label = status ?? "unknown";
  return (
    <span className="feed">
      <span aria-hidden="true" className={`feed-dot ${connected ? "feed-dot--up" : "feed-dot--warn"}`} />
      <span>{label}</span>
    </span>
  );
}

/**
 * UI-SPEC §5: a top bar with the workspace, a pill of the pages, the market status + IST time, the
 * feed status dot. The pages sit in the pill instead of a side column; the chat quota (there is
 * no read/unread endpoint for alerts) moves to the foot of the page. StockSense analyses only: it
 * places no orders, so there is no trading mode to show.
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
    <div className="shell">
      <header className="topbar">
        <Link to="/dashboard" className="brand" aria-label="StockSense dashboard">
          <Logo />
          <span>StockSense</span>
          <span className="muted workspace">workspace</span>
        </Link>
        <nav aria-label="Primary" className="nav-pill">
          {NAV_ITEMS.map((item) => (
            <NavLink key={item.to} to={item.to}>
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="topbar-status">
          <span className="numeric muted">
            NIFTY {status?.market_session ?? "—"} {formatTimestampIst(now.toISOString())}
          </span>
          <FeedDot status={status?.feed_status} />
          <RegimeChip value={status?.regime} />
          <DataAge data={status?.data} />
          <button type="button" onClick={logout} className="signout">
            Sign out
          </button>
        </div>
      </header>
      <main className="shell-main">{children}</main>
      <footer className="shell-foot">
        <span>
          {quota ? `chat turns left today: ${quota.remaining} of ${quota.limit}` : "chat turns left today: —"}
        </span>
        <span>Research and decision support. Not investment advice.</span>
      </footer>
    </div>
  );
}
