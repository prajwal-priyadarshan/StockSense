import { useState } from "react";
import { useAlerts, useCreateRule } from "../queries/useAlerts";
import { LoadingBlock } from "../components/state/LoadingBlock";
import { ErrorState } from "../components/state/ErrorState";
import { EmptyState } from "../components/state/EmptyState";
import { ApiError } from "../lib/apiClient";
import { copy } from "../copy";
import { formatTimestampIst } from "../lib/format";

type Tab = "notifications" | "rules";

const METRICS = ["belief.rerate.", "belief.range.", "belief.derate."];
const HORIZONS = [1, 5, 20];
const OPERATORS = [">", ">=", "<", "<="];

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

  const expression = `${metric}${horizon} ${op} ${threshold}`;
  const metricLabel = metric.replace("belief.", "").replace(".", "");
  const sentence = `Alert me when ${metricLabel} probability for any symbol is ${op} ${threshold} over ${horizon} sessions, at most once per ${cooldownHours}h.`;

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
      <h1 style={{ fontSize: "var(--fs-xl)" }}>Alerts</h1>

      <div role="tablist" aria-label="Alerts sections" style={{ display: "flex", gap: "var(--s-3)", marginBottom: "var(--s-4)" }}>
        {(["notifications", "rules"] as Tab[]).map((t) => (
          <button
            key={t}
            role="tab"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
            style={{
              background: "none",
              border: "none",
              borderBottom: tab === t ? "2px solid var(--accent)" : "2px solid transparent",
              padding: "var(--s-2) 0",
              cursor: "pointer",
              color: tab === t ? "var(--text)" : "var(--text-muted)",
            }}
          >
            {t === "notifications" ? "Notifications" : "Rules"}
          </button>
        ))}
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
                      <td className="numeric">{a.value.toFixed(3)}</td>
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
            style={{ display: "flex", flexDirection: "column", gap: "var(--s-3)", maxWidth: 480 }}
          >
            <label>
              <span className="muted">Rule id</span>
              <input
                required
                pattern="^[a-z0-9][a-z0-9_-]*$"
                value={ruleId}
                onChange={(e) => setRuleId(e.target.value)}
                style={{ display: "block", width: "100%" }}
              />
            </label>
            <label>
              <span className="muted">Scope / condition</span>
              <select value={metric} onChange={(e) => setMetric(e.target.value)} style={{ display: "block", width: "100%" }}>
                {METRICS.map((m) => (
                  <option key={m} value={m}>
                    {m.replace("belief.", "").replace(".", "")}
                  </option>
                ))}
              </select>
            </label>
            <label>
              <span className="muted">Horizon (sessions)</span>
              <select
                value={horizon}
                onChange={(e) => setHorizon(Number(e.target.value))}
                style={{ display: "block", width: "100%" }}
              >
                {HORIZONS.map((h) => (
                  <option key={h} value={h}>
                    {h}
                  </option>
                ))}
              </select>
            </label>
            <label>
              <span className="muted">Operator</span>
              <select value={op} onChange={(e) => setOp(e.target.value)} style={{ display: "block", width: "100%" }}>
                {OPERATORS.map((o) => (
                  <option key={o} value={o}>
                    {o}
                  </option>
                ))}
              </select>
            </label>
            <label>
              <span className="muted">Threshold (0-1)</span>
              <input
                type="number"
                step="0.01"
                min="0"
                max="1"
                value={threshold}
                onChange={(e) => setThreshold(e.target.value)}
                style={{ display: "block", width: "100%" }}
              />
            </label>
            <label>
              <span className="muted">Severity</span>
              <select
                value={severity}
                onChange={(e) => setSeverity(e.target.value as typeof severity)}
                style={{ display: "block", width: "100%" }}
              >
                <option value="info">info</option>
                <option value="warning">warning</option>
                <option value="critical">critical</option>
              </select>
            </label>
            <label>
              <span className="muted">Cooldown (hours)</span>
              <input
                type="number"
                min="0"
                step="1"
                value={cooldownHours}
                onChange={(e) => setCooldownHours(e.target.value)}
                style={{ display: "block", width: "100%" }}
              />
            </label>

            <p className="muted">{sentence}</p>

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
            <div style={{ marginTop: "var(--s-5)" }}>
              <h2 style={{ fontSize: "var(--fs-lg)" }}>Created this session</h2>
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
