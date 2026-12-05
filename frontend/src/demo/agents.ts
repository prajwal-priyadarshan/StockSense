/** Invented analyst views for illustration mode. No source quoted here exists. */
import type { AgentEvidence, AgentReport, AgentStance, Disagreement, Evidence, SkepticChallenge } from "../types/api";
import { COMPANIES, dailyCloses, latestSession, pastSessions, seeded, type Company } from "./market";

export const AGENT_NAMES = ["technical", "quant", "regime", "news", "fundamental", "flow"] as const;
export type AgentName = (typeof AGENT_NAMES)[number];

/** How much each agent follows the stock's lean. A negative figure makes it argue the other way. */
const FOLLOWS: Record<AgentName, number> = { technical: 1, quant: 0.9, regime: 0, news: 1, fundamental: 0.7, flow: 0.8 };
const CONTRARIAN: Record<string, AgentName> = { DEMOTECH: "fundamental", DEMOCHEM: "flow", DEMOAUTO: "news" };

export function stanceOf(c: Company, agent: AgentName): "positive" | "neutral" | "negative" {
  const score = c.lean * FOLLOWS[agent] * (CONTRARIAN[c.symbol] === agent ? -1.4 : 1);
  if (score >= 0.25) return "positive";
  if (score <= -0.25) return "negative";
  return "neutral";
}

/** One agent per stock without data, to show how a missing view looks. */
function statusOf(c: Company, agent: AgentName): "ok" | "no_data" {
  return agent === "news" && Math.abs(c.lean) < 0.1 ? "no_data" : "ok";
}

interface Claim {
  key: string;
  description: string;
  source: string;
  kind: "bars" | "document";
  value: string;
  halfLife: number;
}

const CLAIMS: Record<AgentName, { up: Claim; down: Claim; flat: string }> = {
  technical: {
    up: { key: "technical.breakout", description: "Closed above its 20-session high on heavier volume", source: "technical", kind: "bars", value: "Sample bars: close above the prior 20-session high, volume 1.8 times its average.", halfLife: 5 },
    down: { key: "technical.breakdown", description: "Closed below its 20-session low on heavier volume", source: "technical", kind: "bars", value: "Sample bars: close below the prior 20-session low, volume 1.6 times its average.", halfLife: 5 },
    flat: "Price sits inside its recent range with ordinary volume.",
  },
  quant: {
    up: { key: "quant.relative_strength", description: "Stronger than most of the sample universe over 20 sessions", source: "quant", kind: "bars", value: "Sample ranking: top fifth of the universe on 20-session return.", halfLife: 10 },
    down: { key: "quant.relative_weakness", description: "Weaker than most of the sample universe over 20 sessions", source: "quant", kind: "bars", value: "Sample ranking: bottom fifth of the universe on 20-session return.", halfLife: 10 },
    flat: "Mid-table on return and volatility against the sample universe.",
  },
  regime: {
    up: { key: "regime.calm", description: "Calm market", source: "regime", kind: "bars", value: "Sample market volatility.", halfLife: 3 },
    down: { key: "regime.volatile", description: "Volatile market", source: "regime", kind: "bars", value: "Sample market volatility.", halfLife: 3 },
    flat: "The sample market is calm, so it takes no side on a single stock.",
  },
  news: {
    up: { key: "news.order_win", description: "Sample filing reports a large new order", source: "news", kind: "document", value: "Illustrative text: the company says it has received a new multi-year order.", halfLife: 8 },
    down: { key: "news.guidance_cut", description: "Sample filing lowers the year's outlook", source: "news", kind: "document", value: "Illustrative text: the company says it expects slower growth this year.", halfLife: 8 },
    flat: "Only routine sample filings in the last few sessions.",
  },
  fundamental: {
    up: { key: "fundamental.margin_up", description: "Operating margin wider than the same quarter a year earlier", source: "fundamental", kind: "document", value: "Illustrative results: operating margin 21.4% against 18.9%.", halfLife: 40 },
    down: { key: "fundamental.margin_down", description: "Operating margin narrower than the same quarter a year earlier", source: "fundamental", kind: "document", value: "Illustrative results: operating margin 12.1% against 15.8%.", halfLife: 40 },
    flat: "The latest sample results are close to the same quarter a year earlier.",
  },
  flow: {
    up: { key: "flow.delivery_up", description: "Delivery share well above its usual level on rising prices", source: "flow", kind: "bars", value: "Sample delivery data: 62% against a usual 44%.", halfLife: 5 },
    down: { key: "flow.delivery_down", description: "Delivery share well above its usual level on falling prices", source: "flow", kind: "bars", value: "Sample delivery data: 58% against a usual 41%.", halfLife: 5 },
    flat: "Delivery and large trades are near their usual levels.",
  },
};

const SCORED: Record<AgentName, boolean> = { technical: true, quant: true, regime: false, news: true, fundamental: false, flow: false };

function evidenceFor(c: Company, agent: AgentName): AgentEvidence[] {
  const stance = stanceOf(c, agent);
  if (stance === "neutral" || statusOf(c, agent) !== "ok") return [];
  const claim = stance === "positive" ? CLAIMS[agent].up : CLAIMS[agent].down;
  const random = seeded(`${c.symbol}:${agent}`);
  const age = Math.floor(random() * 4);
  const days = pastSessions(age + 1);
  return [
    {
      evidence_key: claim.key,
      description: claim.description,
      direction: stance === "positive" ? 1 : -1,
      strength: Math.abs(c.lean) > 0.6 ? "strong" : "weak",
      half_life_sessions: claim.halfLife,
      day: days[0],
      age_sessions: age,
      sources: [{ kind: claim.kind, ref_id: `sample-${c.symbol}-${agent}`, value: claim.value }],
    },
  ];
}

export function reportsFor(c: Company): AgentReport[] {
  const asOf = latestSession();
  return AGENT_NAMES.map((agent) => {
    const status = statusOf(c, agent);
    const evidence = evidenceFor(c, agent);
    const summary =
      status !== "ok"
        ? "No recent sample documents to read."
        : evidence.length > 0
          ? `${evidence[0].description}.`
          : CLAIMS[agent].flat;
    return {
      agent,
      status,
      stance: status === "ok" ? stanceOf(c, agent) : "neutral",
      summary,
      as_of: asOf,
      scored: SCORED[agent],
      evidence,
      metrics: {},
      data_through: asOf,
    };
  });
}

export function allStances(): AgentStance[] {
  return COMPANIES.flatMap((c) =>
    reportsFor(c).map((r) => ({ symbol: c.symbol, agent: r.agent, as_of: r.as_of, status: r.status, stance: r.stance })),
  );
}

export function disagreements(): Disagreement[] {
  return COMPANIES.flatMap((c) => {
    const views = reportsFor(c).filter((r) => r.status === "ok");
    const positive = views.filter((r) => r.stance === "positive").map((r) => r.agent);
    const negative = views.filter((r) => r.stance === "negative").map((r) => r.agent);
    return positive.length && negative.length ? [{ symbol: c.symbol, as_of: latestSession(), positive, negative }] : [];
  });
}

export function evidenceRows(c: Company): Evidence[] {
  const closes = dailyCloses(c);
  return reportsFor(c).flatMap((r) =>
    r.evidence.map((e, i) => ({
      evidence_key: `${e.evidence_key}:${e.strength}`,
      label: e.description,
      source: r.agent,
      cluster_id: `sample-${r.agent}-${i}`,
      valid_date: e.day,
      half_life_sessions: e.half_life_sessions,
      known_time: `${e.day}T10:15:00Z`,
      n_obs: Math.round(120 + seeded(`${c.symbol}:${r.agent}:n`)() * (closes.length * 20)),
    })),
  );
}

export function challengesFor(c: Company): SkepticChallenge[] {
  const out: SkepticChallenge[] = [];
  if (Math.abs(c.lean) >= 0.4) {
    out.push({ check: "correlated_evidence", severity: "medium", rationale: "The price and ranking signals draw on the same bars, so they count for less together." });
  }
  const views = new Set(reportsFor(c).filter((r) => r.status === "ok").map((r) => r.stance));
  if (views.has("positive") && views.has("negative")) {
    out.push({ check: "disagreement", severity: "high", rationale: "At least one agent reads this stock the other way. Weigh the view with that in mind." });
  }
  return out;
}
