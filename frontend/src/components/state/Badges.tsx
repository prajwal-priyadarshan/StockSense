import type { ReactNode } from "react";

const base = {
  display: "inline-block",
  padding: "1px var(--s-3)",
  borderRadius: "var(--radius-pill)",
  border: "var(--border-w) solid currentColor",
  fontSize: "var(--fs-xs)",
  letterSpacing: "0.04em",
} as const;

/** UI-SPEC §8: data older than its freshness window says so, in words, not only in colour. */
export function StaleBadge({ age }: { age: string }) {
  return <span style={{ ...base, color: "var(--warn)" }}>stale, {age} old</span>;
}

/** "No edge is a first-class state" (UI-SPEC §1.4): the reasons are shown verbatim, in the normal
 * text colour, never greyed out. */
export function NoEdgeBadge({ reasons }: { reasons: string[] }) {
  return (
    <span>
      <span style={{ ...base, color: "var(--text)" }}>no edge</span>
      {reasons.length > 0 && (
        <ul style={{ margin: "var(--s-1) 0 0", paddingLeft: "var(--s-4)" }}>
          {reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      )}
    </span>
  );
}

function Banner({ tone, children }: { tone: "warn" | "down"; children: ReactNode }) {
  return (
    <div
      role="status"
      style={{
        padding: "var(--s-3) var(--s-5)",
        background: "var(--bg-subtle)",
        border: `var(--border-w) solid var(--${tone})`,
        borderRadius: "var(--radius-pill)",
        color: `var(--${tone})`,
      }}
    >
      {children}
    </div>
  );
}

/** Shown when a plan limit is reached: what ran out and when it resets. */
export function QuotaBanner({ what, resetsAt }: { what: string; resetsAt?: string }) {
  return <Banner tone="warn">You have reached the {what} limit{resetsAt ? `. It resets at ${resetsAt}.` : "."}</Banner>;
}

/** Shown while the live feed is down; prices on screen are the last known. */
export function DisconnectedBanner() {
  return <Banner tone="down">Live prices are paused. Showing the last values received; reconnecting.</Banner>;
}

/** A suspended workspace sees why and that its data is safe (copy: UI-SPEC §13). */
export function SuspendedPage({ reason }: { reason: string }) {
  return (
    <div role="alert" style={{ padding: "var(--s-6)", maxWidth: 520 }}>
      <h1>This workspace is suspended</h1>
      <p>{reason}</p>
      <p className="muted">Your data is safe. Contact support to restore access.</p>
    </div>
  );
}
