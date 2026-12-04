import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AgentPanel } from "./AgentPanel";
import { AgentDots } from "./AgentDots";
import type { AgentReport } from "../../types/api";

const technical: AgentReport = {
  agent: "technical",
  status: "ok",
  stance: "positive",
  summary: "1 price signal still in effect.",
  as_of: "2026-12-03",
  metrics: {},
  evidence: [
    {
      evidence_key: "technical.gap_up:weak",
      description: "Opened well above the previous close",
      direction: 1,
      strength: "weak",
      half_life_sessions: 1,
      day: "2026-12-03",
      age_sessions: 0,
      sources: [{ kind: "bar", ref_id: "INFY|2026-12-03", value: "open 1610.00, close 1621.50" }],
    },
  ],
};

const missing: AgentReport = {
  agent: "regime",
  status: "no_data",
  stance: "neutral",
  summary: "too little market history to read a regime",
  as_of: "2026-12-03",
  metrics: {},
  evidence: [],
};

describe("AgentPanel", () => {
  it("shows a card per agent with its stance in words and what it saw", () => {
    render(<AgentPanel reports={[technical, missing]} />);
    expect(screen.getByRole("heading", { name: "Technical Analyst" })).toBeInTheDocument();
    expect(screen.getByText("Leans up")).toBeInTheDocument();
    expect(screen.getByText("No view")).toBeInTheDocument();
    expect(screen.getByText("too little market history to read a regime")).toBeInTheDocument();
    expect(screen.queryByText("technical.gap_up:weak")).not.toBeInTheDocument();
  });

  it("opens a drawer naming the source behind a piece of evidence", () => {
    render(<AgentPanel reports={[technical]} />);
    fireEvent.click(screen.getByRole("button", { name: /opened well above the previous close/i }));
    const drawer = screen.getByRole("dialog");
    expect(drawer).toHaveTextContent("open 1610.00, close 1621.50");
    expect(drawer).toHaveTextContent("INFY|2026-12-03");
  });

  it("says when no agent has reported yet", () => {
    render(<AgentPanel reports={[]} />);
    expect(screen.getByText(/no agent has reported on this stock yet/i)).toBeInTheDocument();
  });
});

describe("AgentDots", () => {
  it("names every agent's stance for a screen reader, not only by colour", () => {
    render(
      <AgentDots
        stances={[
          { symbol: "INFY", agent: "technical", as_of: "2026-12-03", status: "ok", stance: "negative" },
          { symbol: "INFY", agent: "quant", as_of: "2026-12-03", status: "no_data", stance: "neutral" },
        ]}
      />,
    );
    expect(screen.getByRole("img")).toHaveAccessibleName("Technical: leans down; Quant: no view");
  });
});
