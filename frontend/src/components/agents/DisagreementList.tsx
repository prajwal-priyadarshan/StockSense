import { Link } from "react-router-dom";
import { useDisagreements } from "../../queries/useAgents";
import { agentTitle } from "./labels";
import { ErrorState } from "../state/ErrorState";
import { LoadingBlock } from "../state/LoadingBlock";
import type { Disagreement } from "../../types/api";

const SHOWN = 6;

const names = (agents: string[]) => agents.map(agentTitle).join(", ");

/** Stocks on which the agents lean opposite ways: the ones worth reading before trusting. */
export function DisagreementList() {
  const { data, isLoading, isError, refetch } = useDisagreements();
  const rows: Disagreement[] = Array.isArray(data) ? data : [];
  return (
    <section className="block" aria-label="Agents disagree">
      <h2 className="section-title">Agents disagree</h2>
      {isLoading ? (
        <LoadingBlock height={96} label="Loading disagreements" />
      ) : isError ? (
        <ErrorState detail="The list of disagreements could not be loaded." onRetry={() => refetch()} />
      ) : rows.length === 0 ? (
        <p className="muted">No stock has agents leaning opposite ways today.</p>
      ) : (
        <ul className="card plain-list">
          {rows.slice(0, SHOWN).map((d) => (
            <li key={d.symbol}>
              <Link to={`/stocks/${d.symbol}`}>{d.symbol}</Link>{" "}
              <span className="muted">
                up: {names(d.positive)}; down: {names(d.negative)}
              </span>
            </li>
          ))}
        </ul>
      )}
      {rows.length > SHOWN && <p className="faint note">{rows.length - SHOWN} more.</p>}
    </section>
  );
}
