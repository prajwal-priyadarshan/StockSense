import { formatReturnRange } from "../../lib/format";

/** A horizontal interval with a centre marker; the numeric range is always shown as text beside
 * it (UI-SPEC §7 `RangeBar`), so nothing is lost if the bar itself cannot render. */
export function RangeBar({ low, high }: { low: number | null | undefined; high: number | null | undefined }) {
  const text = formatReturnRange(low, high);
  if (low === null || low === undefined || high === null || high === undefined) {
    return <span className="numeric faint">{text}</span>;
  }
  const span = Math.max(1e-6, high - low);
  const zeroPct = Math.max(0, Math.min(100, ((0 - low) / span) * 100));
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: "var(--s-2)" }}>
      <span
        aria-hidden="true"
        style={{
          position: "relative",
          display: "inline-block",
          width: 72,
          height: 6,
          background: "var(--bg-inset)",
          border: "var(--border-w) solid var(--border)",
          borderRadius: "var(--radius)",
        }}
      >
        <span
          style={{
            position: "absolute",
            left: `${zeroPct}%`,
            top: -2,
            width: 1,
            height: 10,
            background: "var(--border-strong)",
          }}
        />
      </span>
      <span className="numeric">{text}</span>
    </span>
  );
}
