/** UI-SPEC §8 "Loading, first time": a static placeholder block at the final size. No shimmer. */
export function LoadingBlock({ height = 240, label = "Loading" }: { height?: number; label?: string }) {
  return (
    <div
      role="status"
      aria-label={label}
      style={{
        height,
        background: "var(--bg-inset)",
        borderRadius: "var(--radius-lg)",
        border: "var(--border-w) solid var(--border)",
      }}
    />
  );
}
