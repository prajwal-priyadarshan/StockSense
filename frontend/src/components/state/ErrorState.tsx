/** UI-SPEC §8 "Error": the problem detail from the API, and a retry button. Never a toast for
 * something that blocks the page. */
export function ErrorState({ detail, onRetry }: { detail: string; onRetry: () => void }) {
  return (
    <div
      role="alert"
      style={{
        padding: "var(--s-5)",
        border: "var(--border-w) solid var(--down)",
        borderRadius: "var(--radius-lg)",
        background: "var(--bg-subtle)",
      }}
    >
      <p style={{ margin: "0 0 var(--s-3)", color: "var(--down)" }}>{detail}</p>
      <button type="button" onClick={onRetry}>
        Retry
      </button>
    </div>
  );
}
