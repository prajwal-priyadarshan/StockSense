import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { AgentPanel } from "../components/agents/AgentPanel";
import { SkepticPanel } from "../components/agents/SkepticPanel";
import { agentTitle } from "../components/agents/labels";
import { useAnalysisRun } from "../queries/useAnalysis";

const STAGE_WORDS: Record<string, string> = {
  pin_snapshot: "Fixing the data snapshot",
  run_analysts: "Analysts at work",
  skeptic_review: "Skeptic review",
  read_belief: "Reading the belief",
  narrate: "Writing the report",
  save: "Saving",
  done: "Done",
  critique: "A model read the report for problems",
};

const AGENT_OUTCOME: Record<string, string> = { ok: "done", no_data: "no data", failed: "failed" };

function stageWords(stage: string): string {
  const [kind, agent, outcome] = stage.split(":");
  if (kind === "agent") return `${agentTitle(agent)}: ${AGENT_OUTCOME[outcome] ?? outcome}`;
  return STAGE_WORDS[stage] ?? stage;
}

/** Deep analysis of one stock: live progress for each agent while it runs, then the report. */
export function AnalysisPage() {
  const { symbol = "" } = useParams<{ symbol: string }>();
  const [horizon, setHorizon] = useState(5);
  const { start, follow, stages, report, error, running } = useAnalysisRun(symbol);
  // A run started from the chat arrives as ?run=<id> and is followed without starting another.
  const [params] = useSearchParams();
  const run = params.get("run");
  useEffect(() => {
    if (run) void follow(run);
  }, [run, follow]);

  return (
    <div>
      <header className="stock-head">
        <Link to={`/stocks/${symbol}`} className="muted back">
          {"\u2190"} {symbol}
        </Link>
        <h1 className="page-title">Analysis: {symbol}</h1>
      </header>

      <div className="toolbar">
        <div role="group" aria-label="Horizon" className="segmented">
          {[1, 5, 20].map((h) => (
            <button key={h} type="button" aria-pressed={h === horizon} onClick={() => setHorizon(h)}>
              {`${h}d`}
            </button>
          ))}
        </div>
        <button type="button" className="btn-cta" disabled={running} onClick={() => start(horizon)}>
          {running ? "Running\u2026" : `Analyse ${symbol}`}
        </button>
      </div>

      {stages.length > 0 && (
        <ol className="muted stages" aria-live="polite">
          {stages.map((s, i) => (
            <li key={`${s}-${i}`}>{stageWords(s)}</li>
          ))}
        </ol>
      )}
      {error && (
        <p role="alert" className="down">
          {error}
        </p>
      )}

      {report && (
        <>
          {report.partial && (
            <p role="status" aria-label="Partial report" className="card down">
              Partial report: at least one agent gave no view.
            </p>
          )}
          <section className="block">
            <h2 className="section-title">Report</h2>
            <p className="card">{report.narrative}</p>
            {report.answer_source !== "llm" && report.reasons && report.reasons.length > 0 && (
              <p className="faint note">Plain summary shown: {report.reasons.join("; ")}</p>
            )}
            {report.facts && report.facts.length > 0 && (
              <ol className="muted facts">
                {report.facts.map((f, i) => (
                  <li key={i}>
                    <span className="faint">F{i + 1} </span>
                    {f}
                  </li>
                ))}
              </ol>
            )}
          </section>
          <section className="block">
            <h2 className="section-title">What each agent saw</h2>
            <AgentPanel reports={report.agents} />
          </section>
          <section className="block">
            <h2 className="section-title">Skeptic</h2>
            <SkepticPanel challenges={report.challenges} />
          </section>
        </>
      )}
      <p className="faint note">Research and decision support. Not investment advice.</p>
    </div>
  );
}
