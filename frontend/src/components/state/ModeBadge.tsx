/** Every trading surface says which world it is in (UI-SPEC §6.8, REMAINING-WORK I-12): PAPER
 * (simulated, nothing reaches a broker) or LIVE (real orders). LIVE is loud on purpose. */
export function ModeBadge({ mode }: { mode: string | undefined }) {
  const live = mode === "live";
  return (
    <span
      role="status"
      aria-label={live ? "Live trading" : "Paper trading"}
      style={{
        padding: "2px var(--s-4)",
        borderRadius: "var(--radius-pill)",
        border: "var(--border-w) solid currentColor",
        fontSize: "var(--fs-xs)",
        fontWeight: 700,
        letterSpacing: "0.1em",
        color: live ? "var(--down)" : "var(--accent)",
        boxShadow: live ? "0 0 18px -4px var(--down)" : "none",
      }}
    >
      {live ? "LIVE" : "PAPER"}
    </span>
  );
}
