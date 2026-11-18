/** Every trading surface says which world it is in (UI-SPEC §6.8, REMAINING-WORK I-12): PAPER
 * (simulated, nothing reaches a broker) or LIVE (real orders). LIVE is loud on purpose. */
export function ModeBadge({ mode }: { mode: string | undefined }) {
  const live = mode === "live";
  return (
    <span
      role="status"
      aria-label={live ? "Live trading" : "Paper trading"}
      style={{
        padding: "0 var(--s-2)",
        borderRadius: "var(--radius)",
        border: "var(--border-w) solid currentColor",
        fontWeight: 700,
        color: live ? "var(--down)" : "var(--text-muted)",
      }}
    >
      {live ? "LIVE" : "PAPER"}
    </span>
  );
}
