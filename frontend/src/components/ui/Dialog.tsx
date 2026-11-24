import { useEffect, useId, useRef, type ReactNode } from "react";

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

interface ModalProps {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  /** `dialog` is centred; `drawer` slides in from the right (evidence detail, UI-SPEC §6.4). */
  variant?: "dialog" | "drawer";
}

/**
 * A labelled modal (UI-SPEC §11): the title names it for screen readers, focus moves inside when
 * it opens and is trapped there, Escape closes it, and focus returns to what opened it. Used by
 * both `Dialog` and `Drawer`.
 */
export function Modal({ open, title, onClose, children, variant = "dialog" }: ModalProps) {
  const ref = useRef<HTMLDivElement>(null);
  const titleId = useId();

  useEffect(() => {
    if (!open) return;
    const opener = document.activeElement as HTMLElement | null;
    const node = ref.current;
    const focusables = () => Array.from(node?.querySelectorAll<HTMLElement>(FOCUSABLE) ?? []);
    (focusables()[0] ?? node)?.focus();

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.stopPropagation();
        onClose();
        return;
      }
      if (event.key !== "Tab") return;
      const items = focusables();
      if (items.length === 0) {
        event.preventDefault();
        return;
      }
      const first = items[0];
      const last = items[items.length - 1];
      const active = document.activeElement;
      if (event.shiftKey && active === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      opener?.focus?.();
    };
  }, [open, onClose]);

  if (!open) return null;
  const isDrawer = variant === "drawer";
  return (
    <div
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(0,0,0,0.62)",
        backdropFilter: "blur(4px)",
        display: "flex",
        justifyContent: isDrawer ? "flex-end" : "center",
        alignItems: isDrawer ? "stretch" : "center",
        zIndex: 50,
      }}
    >
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        style={{
          background: "var(--bg-solid)",
          color: "var(--text)",
          border: "var(--border-w) solid var(--border-strong)",
          borderRadius: isDrawer ? 0 : "var(--radius-lg)",
          padding: "var(--s-5)",
          boxShadow: "var(--shadow-glow)",
          width: isDrawer ? "min(480px, 100%)" : "min(520px, calc(100% - 32px))",
          maxHeight: "100%",
          overflow: "auto",
        }}
      >
        <h2 id={titleId} style={{ marginTop: 0, fontSize: "var(--fs-lg)" }}>
          {title}
        </h2>
        {children}
      </div>
    </div>
  );
}

export function Dialog(props: Omit<ModalProps, "variant">) {
  return <Modal {...props} variant="dialog" />;
}

/** The evidence drawer (UI-SPEC §6.4): quoted span, source link, falsifier, cluster. */
export function Drawer(props: Omit<ModalProps, "variant">) {
  return <Modal {...props} variant="drawer" />;
}
