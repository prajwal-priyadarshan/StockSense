import type { AgentStance } from "../../types/api";
import { MISSING } from "../../lib/format";
import { agentShortName, stanceWords } from "./labels";

/** One dot per analyst, coloured by stance. The same is said in words to a screen reader and on
 * hover, so colour is never the only carrier. */
export function AgentDots({ stances }: { stances: AgentStance[] | undefined }) {
  if (!stances || stances.length === 0) return <span className="faint">{MISSING}</span>;
  const words = stances.map((s) => `${agentShortName(s.agent)}: ${stanceWords(s).text.toLowerCase()}`).join("; ");
  return (
    <span role="img" aria-label={words} title={words} className="agent-dots">
      {stances.map((s) => (
        <span key={s.agent} aria-hidden="true" className={`agent-dot ${stanceWords(s).cls}`} />
      ))}
    </span>
  );
}
