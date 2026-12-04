import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

interface ToastItem {
  id: number;
  text: string;
}
interface ToastApi {
  /** A short confirmation of something that already happened. Never for an error that blocks the
   * page: those are `ErrorState` (UI-SPEC §8). */
  show: (text: string) => void;
}

const ToastContext = createContext<ToastApi | null>(null);
let nextId = 1;

export function ToastProvider({ children, ms = 4000 }: { children: ReactNode; ms?: number }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const show = useCallback(
    (text: string) => {
      const id = nextId++;
      setItems((current) => [...current, { id, text }]);
      setTimeout(() => setItems((current) => current.filter((t) => t.id !== id)), ms);
    },
    [ms],
  );
  const api = useMemo(() => ({ show }), [show]);
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        role="status"
        aria-live="polite"
        style={{ position: "fixed", right: 16, bottom: 16, display: "grid", gap: 8, zIndex: 60 }}
      >
        {items.map((t) => (
          <div
            key={t.id}
            style={{
              background: "var(--bg-solid)",
              border: "var(--border-w) solid var(--border-strong)",
              borderRadius: "var(--radius-pill)",
              padding: "var(--s-3) var(--s-5)",
              boxShadow: "var(--shadow-glow)",
            }}
          >
            {t.text}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastApi {
  const api = useContext(ToastContext);
  if (!api) throw new Error("useToast needs a ToastProvider");
  return api;
}
