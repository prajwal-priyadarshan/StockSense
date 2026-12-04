import { useState } from "react";
import { Drawer } from "../ui/Dialog";
import { EmptyState } from "../state/EmptyState";
import type { AgentEvidence, AgentReport } from "../../types/api";
import { AgentCard } from "./AgentCard";

/** Every analyst's view side by side, with a drawer showing what a piece of evidence rests on. */
export function AgentPanel({ reports }: { reports: AgentReport[] }) {
  const [open, setOpen] = useState<AgentEvidence | null>(null);
  if (reports.length === 0) {
    return <EmptyState message="No agent has reported on this stock yet. The daily run fills this in." />;
  }
  return (
    <>
      <div className="agent-grid">
        {reports.map((r) => (
          <AgentCard key={r.agent} report={r} onEvidence={setOpen} />
        ))}
      </div>
      <Drawer open={open !== null} title={open?.description ?? ""} onClose={() => setOpen(null)}>
        {open && (
          <>
            <p className="muted">
              {open.strength} signal, seen {open.age_sessions} sessions ago. It loses half its weight every{" "}
              {open.half_life_sessions} sessions.
            </p>
            <h3 className="section-title">What it rests on</h3>
            <ul className="plain-list">
              {open.sources.map((s) => (
                <li key={s.ref_id}>
                  {s.kind === "document" ? (
                    <blockquote className="quote">{s.value}</blockquote>
                  ) : (
                    <>
                      <p>{s.value}</p>
                      <p className="faint">
                        {s.kind}: {s.ref_id}
                      </p>
                    </>
                  )}
                  {/* Feeds are outside our control, so only web addresses become links. */}
                  {s.url && /^https?:\/\//i.test(s.url) && (
                    <a href={s.url} target="_blank" rel="noreferrer">
                      Open the source
                    </a>
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
      </Drawer>
    </>
  );
}
