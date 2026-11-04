/** UI-SPEC §8 "Empty": one sentence saying what is missing and the single action that fixes it. */
export function EmptyState({ message, action }: { message: string; action?: { label: string; onClick: () => void } }) {
  return (
    <div style={{ padding: "var(--s-5)", color: "var(--text-muted)" }}>
      <p style={{ margin: "0 0 var(--s-3)" }}>{message}</p>
      {action && (
        <button type="button" onClick={action.onClick}>
          {action.label}
        </button>
      )}
    </div>
  );
}
