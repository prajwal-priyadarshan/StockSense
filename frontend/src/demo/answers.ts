/**
 * Illustration mode's stand-in for the chat and the narrator: canned sentences filled in from the
 * invented figures. No model is called.
 */
import type { AnalysisReport, StartedAnalysis } from "../types/api";
import { agentTitle } from "../components/agents/labels";
import { AGENT_NAMES, challengesFor, reportsFor } from "./agents";
import { COMPANIES, companyFor, hasEdge, probabilities, type Company } from "./market";

const pct = (v: number) => `${Math.round(v * 100)}%`;
const LEAN: Record<string, string> = { positive: "leans up", negative: "leans down", neutral: "has no lean" };

function beliefFact(c: Company, horizon: number): string {
  const p = probabilities(c, horizon);
  const edge = hasEdge(c, horizon) ? "" : ", which is no edge";
  return `${c.symbol} over ${horizon} sessions: re-rate ${pct(p.rerate)}, range ${pct(p.range)}, de-rate ${pct(p.derate)}${edge}`;
}

function agentFacts(c: Company, only?: string): string[] {
  return reportsFor(c)
    .filter((r) => !only || r.agent === only)
    .map((r) =>
      r.status === "ok"
        ? `The ${agentTitle(r.agent)} ${LEAN[r.stance]} on ${c.symbol}. ${r.summary.replace(/\.$/, "")}`
        : `The ${agentTitle(r.agent)} has no view of ${c.symbol}`,
    );
}

export interface Answer {
  intent: string;
  symbol: string | null;
  horizon: number;
  text: string;
  facts: string[];
  analysis: StartedAnalysis | null;
}

const cite = (facts: string[]) => facts.map((f, i) => `- ${f} [F${i + 1}]`).join("\n");

export function answerFor(question: string): Answer {
  const upper = question.toUpperCase();
  const lower = question.toLowerCase();
  const mentioned = COMPANIES.filter((c) => new RegExp(`\\b${c.symbol}\\b`).test(upper));
  const asked = /\b(\d+)\s*(?:d\b|day|session)/.exec(lower);
  const horizon = asked && [1, 5, 20].includes(Number(asked[1])) ? Number(asked[1]) : 5;
  const reply = (intent: string, lead: string, facts: string[], analysis: StartedAnalysis | null = null): Answer => ({
    intent,
    symbol: mentioned[0]?.symbol ?? null,
    horizon,
    text: facts.length ? `${lead}\n\n${cite(facts)}` : lead,
    facts,
    analysis,
  });

  if (/calibrat|track record|accura|reliab/.test(lower)) {
    return reply("calibration", "In the sample track record:", [
      "Stated 80% ranges held the price close to 80% of the time",
      "The belief scored slightly better than the plain model at 1 and 5 sessions, and slightly worse at 20",
    ]);
  }
  if (mentioned.length >= 2) {
    const [a, b] = mentioned;
    return reply("compare", `${a.symbol} against ${b.symbol}:`, [beliefFact(a, horizon), beliefFact(b, horizon)]);
  }
  const one = mentioned[0];
  if (one) {
    if (/analy[sz]e/.test(lower)) {
      return reply("analysis", `A sample deep analysis of ${one.symbol} has started.`, [], {
        workflow_id: `demo-run-${one.symbol}-${horizon}`,
        symbol: one.symbol,
        horizon,
      });
    }
    const agent = AGENT_NAMES.find((name) => lower.includes(name));
    if (agent) return reply("agent", `What was found for ${one.symbol}:`, agentFacts(one, agent));
    return reply("belief", `The sample view of ${one.symbol}:`, [beliefFact(one, horizon), ...agentFacts(one).slice(0, 3)]);
  }
  if (/re-?rat|de-?rat|screen|lean|which stocks/.test(lower)) {
    const down = /de-?rat|down/.test(lower);
    const ranked = [...COMPANIES].sort((a, b) => (down ? a.lean - b.lean : b.lean - a.lean)).slice(0, 3);
    return reply("screener", `The sample stocks leaning furthest towards ${down ? "de-rating" : "re-rating"}:`, ranked.map((c) => beliefFact(c, horizon)));
  }
  return reply(
    "help",
    `This is an illustration with made-up figures for twelve Nifty 50 names. Try asking about ${COMPANIES[0].symbol} or ${COMPANIES[1].symbol}, compare the two, ask which stocks lean towards re-rating, or ask how well calibrated the model is.`,
    [],
  );
}

export function analysisStages(): string[] {
  return [
    "pin_snapshot",
    "run_analysts",
    ...AGENT_NAMES.map((a) => `agent:${a}:ok`),
    "skeptic_review",
    "read_belief",
    "narrate",
    "save",
    "done",
  ];
}

export function analysisReport(workflowId: string): AnalysisReport | null {
  const [, , symbol = "", horizonText] = workflowId.split("-");
  const c = companyFor(symbol);
  if (!c) return null;
  const horizon = Number(horizonText) || 5;
  const agents = reportsFor(c);
  const positive = agents.filter((r) => r.status === "ok" && r.stance === "positive").length;
  const negative = agents.filter((r) => r.status === "ok" && r.stance === "negative").length;
  const challenges = challengesFor(c);
  const facts = [beliefFact(c, horizon), ...agentFacts(c)];
  const verdict = !hasEdge(c, horizon)
    ? "the sample belief shows no edge"
    : `the sample belief leans towards ${c.lean >= 0 ? "re-rating" : "de-rating"}`;
  return {
    workflow_id: workflowId,
    narrative: `Over ${horizon} sessions ${verdict} for ${c.symbol}. ${positive} agents lean up and ${negative} lean down. ${challenges.length ? "The Skeptic's points below are the reasons to hold the view loosely." : "The Skeptic raised nothing."}`,
    answer_source: "illustration",
    stages: analysisStages(),
    reasons: ["illustration mode writes this from a fixed pattern, without a model"],
    facts,
    agents,
    challenges,
    partial: agents.some((r) => r.status !== "ok"),
  };
}
