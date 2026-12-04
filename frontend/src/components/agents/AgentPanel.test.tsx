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

const news: AgentReport = {
  agent: "news",
  status: "ok",
  stance: "positive",
  scored: false,
  summary: "1 company event still in effect.",
  as_of: "2026-12-04",
  metrics: {},
  evidence: [
    {
      evidence_key: "event.order_win.positive:strong",
      description: "Order win: Infosys won a large order",
      direction: 1,
      strength: "strong",
      half_life_sessions: 5,
      day: "2026-12-04",
      age_sessions: 0,
      sources: [
        { kind: "document", ref_id: "3f9a0c", value: "won a large order from a European bank", url: "https://example.com/a.pdf" },
      ],
    },
  ],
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

  it("marks an agent whose evidence is not scored yet as context", () => {
    render(<AgentPanel reports={[technical, news]} />);
    expect(screen.getByRole("heading", { name: "News & Filings Analyst" })).toBeInTheDocument();
    expect(screen.getAllByText("Context, not yet scored")).toHaveLength(1);
  });

  it("shows the words quoted from a document, with a link to it", () => {
    render(<AgentPanel reports={[news]} />);
    fireEvent.click(screen.getByRole("button", { name: /order win/i }));
    const drawer = screen.getByRole("dialog");
    expect(drawer.querySelector("blockquote")).toHaveTextContent("won a large order from a European bank");
    expect(screen.getByRole("link", { name: "Open the source" })).toHaveAttribute("href", "https://example.com/a.pdf");
    expect(drawer).not.toHaveTextContent("3f9a0c");
  });

  it("does not link anything that is not a web address", () => {
    const bad = { ...news, evidence: [{ ...news.evidence[0], sources: [{ ...news.evidence[0].sources[0], url: "javascript:alert(1)" }] }] };
    render(<AgentPanel reports={[bad]} />);
    fireEvent.click(screen.getByRole("button", { name: /order win/i }));
    expect(screen.queryByRole("link", { name: "Open the source" })).not.toBeInTheDocument();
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
