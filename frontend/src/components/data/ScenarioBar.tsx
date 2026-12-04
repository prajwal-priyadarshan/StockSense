import type { ScenarioProbs } from "../../types/api";
import { formatPercent } from "../../lib/format";

/**
 * Three stacked segments summing to 100% (UI-SPEC §7 `ScenarioBar`). No visible legend per the
 * spec, but every segment carries its exact number for assistive tech via `aria-label`/`title` -
 * folded in from the accessibility guidance note: a screen reader or hover must get exact
 * numbers, not just infer from bar width/colour. A text fallback (`42 / 38 / 20`) is always
 * rendered alongside for screen readers, per §11.
 */
export function ScenarioBar({ probs }: { probs: ScenarioProbs | null | undefined }) {
  if (!probs) {
    return <span className="faint">{"—"}</span>;
  }
  const segments: { key: "rerate" | "range" | "derate"; label: string; cls: string }[] = [
    { key: "rerate", label: "Re-rate", cls: "up" },
    { key: "range", label: "Range", cls: "muted" },
    { key: "derate", label: "De-rate", cls: "down" },
  ];
  const title = segments.map((s) => `${s.label} ${formatPercent(probs[s.key])}`).join(", ");
  const fallback = segments.map((s) => formatPercent(probs[s.key])).join(" / ");

  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: "var(--s-2)" }}>
      <span
        role="img"
        aria-label={title}
        title={title}
        style={{
          display: "inline-flex",
          width: 72,
          height: 8,
          background: "var(--bg-inset)",
          borderRadius: "var(--radius-pill)",
          overflow: "hidden",
        }}
      >
        {segments.map((s) => (
          <span
            key={s.key}
            className={`fade-on-change ${s.cls}`}
            style={{ width: `${Math.max(0, Math.min(100, probs[s.key] * 100))}%`, background: "currentColor", opacity: s.key === "range" ? 0.35 : 0.9 }}
          />
        ))}
      </span>
      <span className="numeric faint" style={{ fontSize: "var(--fs-xs)" }}>
        {fallback}
      </span>
    </span>
  );
}
