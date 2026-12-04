/** UI-SPEC §8 "Empty": one sentence saying what is missing and the single action that fixes it. */
export function EmptyState({ message, action }: { message: string; action?: { label: string; onClick: () => void } }) {
  return (
    <div
      className="card"
      style={{ padding: "var(--s-6)", color: "var(--text-muted)", textAlign: "center", borderStyle: "dashed" }}
    >
      <p style={{ margin: "0 auto var(--s-3)", maxWidth: "62ch" }}>{message}</p>
      {action && (
        <button type="button" onClick={action.onClick}>
          {action.label}
        </button>
      )}
    </div>
  );
}
