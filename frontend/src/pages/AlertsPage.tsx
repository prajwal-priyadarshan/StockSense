import { useState } from "react";
import { useAlerts, useCreateRule } from "../queries/useAlerts";
import { LoadingBlock } from "../components/state/LoadingBlock";
import { ErrorState } from "../components/state/ErrorState";
import { EmptyState } from "../components/state/EmptyState";
import { ApiError } from "../lib/apiClient";
import { copy } from "../copy";
import { formatTimestampIst } from "../lib/format";
import { agentTitle } from "../components/agents/labels";

type Tab = "notifications" | "rules";

const METRICS = ["belief.rerate.", "belief.range.", "belief.derate."];
const AGENT_CHANGE = "agent";
const AGENTS = ["technical", "quant", "regime", "news", "fundamental", "flow"];
const HORIZONS = [1, 5, 20];
const OPERATORS = [">", ">=", "<", "<="];

/** For an alert about an agent's view, what changed, in words. */
function changeWords(causes: unknown): string | null {
  if (!Array.isArray(causes) || !String(causes[0]).startsWith("agent:")) return null;
  return String(causes[1]);
}

/**
 * UI-SPEC §6.6 Alerts, adapted to what the gateway actually exposes
 * (`services/gateway/src/stocksense_gateway/routers/alerts.py`):
 *  - Notifications: `GET /v1/alerts`. There is no endpoint to acknowledge an alert, so the
 *    "mark all read" action from the spec is not implemented - adding a button that doesn't
 *    persist anywhere would be dishonest UI. The `acknowledged` field is shown read-only instead.
 *  - Rules: `POST /v1/alert-rules` exists but there is no `GET` to list saved rules (checked
 *    `AlertsRepository` and the router - only `save_rule` and `enabled_rules`, the latter not
 *    wired to any route). Rules created in this session are kept in local state and shown with a
 *    note that they are not a persisted list; the form still composes the exact DSL string the
 *    API requires (`Rule.parse`'s `metric op threshold`, e.g. `belief.derate.5 > 0.40`) from
 *    plain selects, matching the spec's intent even though the wire format is a string, not
 *    structured fields.
 */
export function AlertsPage() {
  const [tab, setTab] = useState<Tab>("notifications");
  const alerts = useAlerts();
  const createRule = useCreateRule();

  const [ruleId, setRuleId] = useState("");
  const [metric, setMetric] = useState(METRICS[2]);
  const [horizon, setHorizon] = useState(HORIZONS[1]);
  const [op, setOp] = useState(OPERATORS[0]);
  const [threshold, setThreshold] = useState("0.40");
  const [severity, setSeverity] = useState<"info" | "warning" | "critical">("warning");
  const [cooldownHours, setCooldownHours] = useState("1");
  const [created, setCreated] = useState<{ rule_id: string; expression: string }[]>([]);

  const [agent, setAgent] = useState(AGENTS[0]);
  const onStance = metric === AGENT_CHANGE;
  const expression = onStance ? `agent.${agent}.stance changed` : `${metric}${horizon} ${op} ${threshold}`;
  const metricLabel = metric.replace("belief.", "").replace(".", "");
  const sentence = onStance
    ? `Alert me each time the ${agentTitle(agent)} changes its view of any symbol.`
    : `Alert me when ${metricLabel} probability for any symbol is ${op} ${threshold} over ${horizon} sessions, at most once per ${cooldownHours}h.`;

  async function handleCreate() {
    const result = await createRule.mutateAsync({
      rule_id: ruleId,
      expression,
      severity,
      cooldown_hours: Number(cooldownHours),
    });
    setCreated((c) => [...c, result]);
    setRuleId("");
  }

  return (
    <div>
      <div className="page-head">
        <h1 className="page-title">Alerts</h1>
        <div role="tablist" aria-label="Alerts sections" className="segmented">
          {(["notifications", "rules"] as Tab[]).map((t) => (
            <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}>
              {t === "notifications" ? "Notifications" : "Rules"}
            </button>
          ))}
        </div>
      </div>

      {tab === "notifications" && (
        <>
          {alerts.isLoading && <LoadingBlock height={300} label="Loading alerts" />}
          {alerts.isError && (
            <ErrorState
              detail={alerts.error instanceof ApiError ? alerts.error.detail : copy.unexpectedError("n/a")}
              onRetry={() => alerts.refetch()}
            />
          )}
          {alerts.data && alerts.data.length === 0 && <EmptyState message="No alerts fired yet." />}
          {alerts.data && alerts.data.length > 0 && (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Time</th>
                    <th scope="col">Severity</th>
                    <th scope="col">Subject</th>
                    <th scope="col">Rule</th>
                    <th scope="col" className="numeric">
                      Value
                    </th>
                    <th scope="col">Acknowledged</th>
                  </tr>
                </thead>
                <tbody>
                  {alerts.data.map((a) => (
                    <tr
                      key={a.alert_id}
                      style={!a.acknowledged ? { borderLeft: "2px solid var(--accent)" } : undefined}
                    >
                      <td className="numeric">{formatTimestampIst(a.fired_at)}</td>
                      <td>{a.severity}</td>
                      <td>{a.subject}</td>
                      <td>{a.rule_id}</td>
                      <td className="numeric">{changeWords(a.causes) ?? a.value.toFixed(3)}</td>
                      <td>{a.acknowledged ? "yes" : "no"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      {tab === "rules" && (
        <div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleCreate();
            }}
            className="card rule-form"
          >
            <label className="field">
              <span className="muted">Rule id</span>
              <input
                required
                pattern="^[a-z0-9][a-z0-9_-]*$"
                value={ruleId}
                onChange={(e) => setRuleId(e.target.value)}
               
              />
            </label>
            <label className="field">
              <span className="muted">Scope / condition</span>
              <select value={metric} onChange={(e) => setMetric(e.target.value)}>
                {METRICS.map((m) => (
                  <option key={m} value={m}>
                    {m.replace("belief.", "").replace(".", "")}
                  </option>
                ))}
                <option value={AGENT_CHANGE}>an agent changed its view</option>
              </select>
            </label>
            {onStance && (
              <label className="field">
                <span className="muted">Agent</span>
                <select value={agent} onChange={(e) => setAgent(e.target.value)}>
                  {AGENTS.map((a) => (
                    <option key={a} value={a}>
                      {agentTitle(a)}
                    </option>
                  ))}
                </select>
              </label>
            )}
            {!onStance && (
              <>
            <label className="field">
              <span className="muted">Horizon (sessions)</span>
              <select
                value={horizon}
                onChange={(e) => setHorizon(Number(e.target.value))}
               
              >
                {HORIZONS.map((h) => (
                  <option key={h} value={h}>
                    {h}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="muted">Operator</span>
              <select value={op} onChange={(e) => setOp(e.target.value)}>
                {OPERATORS.map((o) => (
                  <option key={o} value={o}>
                    {o}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span className="muted">Threshold (0-1)</span>
              <input
                type="number"
                step="0.01"
                min="0"
                max="1"
                value={threshold}
                onChange={(e) => setThreshold(e.target.value)}
               
              />
            </label>
              </>
            )}
            <label className="field">
              <span className="muted">Severity</span>
              <select
                value={severity}
                onChange={(e) => setSeverity(e.target.value as typeof severity)}
               
              >
                <option value="info">info</option>
                <option value="warning">warning</option>
                <option value="critical">critical</option>
              </select>
            </label>
            <label className="field">
              <span className="muted">Cooldown (hours)</span>
              <input
                type="number"
                min="0"
                step="1"
                value={cooldownHours}
                onChange={(e) => setCooldownHours(e.target.value)}
               
              />
            </label>

            <p className="rule-sentence">{sentence}</p>

            {createRule.isError && (
              <p role="alert" className="down">
                {createRule.error instanceof ApiError ? createRule.error.detail : copy.unexpectedError("n/a")}
              </p>
            )}

            <button type="submit" disabled={createRule.isPending}>
              {createRule.isPending ? "Saving…" : "Save rule"}
            </button>
          </form>

          {created.length > 0 && (
            <div className="card" style={{ marginTop: "var(--s-5)" }}>
              <h2 className="section-title">Created this session</h2>
              <p className="muted">
                The API has no endpoint to list saved rules, so this is only what you created just
                now, not the full persisted set.
              </p>
              <ul>
                {created.map((r) => (
                  <li key={r.rule_id} className="numeric">
                    {r.rule_id}: {r.expression}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
