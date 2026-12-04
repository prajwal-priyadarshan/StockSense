import { formatDateIst } from "../../lib/format";
import type { AgentEvidence, AgentReport } from "../../types/api";
import { agentTitle, stanceWords } from "./labels";

/** One analyst's view: its stance in words, what it saw, and each piece of evidence behind it. */
export function AgentCard({ report, onEvidence }: { report: AgentReport; onEvidence: (item: AgentEvidence) => void }) {
  const stance = stanceWords(report);
  return (
    <article className={`card agent-card agent-card--${report.agent}`}>
      <header className="agent-card-head">
        <h3>{agentTitle(report.agent)}</h3>
        <span className={`pill ${stance.cls}`}>{stance.text}</span>
      </header>
      <p className="muted">{report.summary}</p>
      {report.scored === false && <p className="faint">Context, not yet scored</p>}
      {report.evidence.length > 0 && (
        <ul className="plain-list agent-evidence">
          {report.evidence.map((item, i) => (
            // One claim can repeat on several days; the list is read-only and never reordered.
            <li key={`${item.evidence_key}-${item.day}-${i}`}>
              <button type="button" className="link-button" onClick={() => onEvidence(item)}>
                {item.description}
              </button>
              <span className="faint">
                {" "}
                {formatDateIst(`${item.day}T15:30:00+05:30`).slice(0, 6)}, {item.strength}
              </span>
            </li>
          ))}
        </ul>
      )}
      <p className="faint note">As of {formatDateIst(`${report.as_of}T15:30:00+05:30`)}</p>
    </article>
  );
}
