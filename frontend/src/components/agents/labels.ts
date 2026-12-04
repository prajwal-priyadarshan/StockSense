import type { AgentReport, AgentStance } from "../../types/api";

const TITLES: Record<string, string> = {
  technical: "Technical Analyst",
  quant: "Quant Analyst",
  regime: "Regime Analyst",
  news: "News & Filings Analyst",
  fundamental: "Fundamental Analyst",
  flow: "Flow Analyst",
};

export function agentTitle(name: string): string {
  return TITLES[name] ?? `${name.charAt(0).toUpperCase()}${name.slice(1)} Analyst`;
}

export function agentShortName(name: string): string {
  return agentTitle(name).replace(/ Analyst$/, "");
}

/** The stance in words, with the class that colours it. Colour never carries the meaning alone. */
export function stanceWords(report: Pick<AgentReport | AgentStance, "status" | "stance">): {
  text: string;
  cls: string;
} {
  if (report.status !== "ok") return { text: "No view", cls: "faint" };
  if (report.stance === "positive") return { text: "Leans up", cls: "up" };
  if (report.stance === "negative") return { text: "Leans down", cls: "down" };
  return { text: "No lean", cls: "muted" };
}
